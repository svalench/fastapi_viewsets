"""Shared route registration logic for sync and async viewsets.

Both ``BaseViewset`` and ``AsyncBaseViewset`` need to wire CRUD methods
into FastAPI ``APIRouter`` routes in exactly the same way. The logic is
collected here as a mixin to avoid two divergent copies.
"""

import functools
import inspect
import types
from collections.abc import Iterable
from copy import deepcopy
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, create_model, field_validator

from fastapi_viewsets.constants import MAP_METHODS
from fastapi_viewsets.filtering import FILTER_OPS, ListConfig, filter_schema
from fastapi_viewsets.permissions import _PermissionsMixin
from fastapi_viewsets.routing import register_actions

# Routing order matters: routes without path parameters must be added
# before routes that use them, otherwise FastAPI may match LIST against
# the ``/{id}`` route.
_METHOD_ORDER = ("LIST", "POST", "GET", "PUT", "PATCH", "DELETE")

_RESTORE_SPEC = {"method": "restore_element", "http_method": "POST", "path": "/{id}/restore"}

# Cache of generated partial (all-optional) PATCH body models, keyed by
# the source schema, so repeated ``register()`` calls reuse one model.
_PARTIAL_MODEL_CACHE: dict[type, type] = {}


def _build_partial_model(model: type[BaseModel]) -> type[BaseModel]:
    """Build a variant with omittable fields for PATCH bodies.

    PATCH semantics require that clients may send any subset of fields,
    so required fields in the response schema must become optional in
    the request body. Unset fields are excluded later via
    ``model_dump(exclude_unset=True)``; explicitly sent ``null`` values
    are preserved so nullable columns can be cleared.
    """
    cached = _PARTIAL_MODEL_CACHE.get(model)
    if cached is not None:
        return cached

    if not hasattr(model, "model_fields"):  # pragma: no cover - pydantic v1 fallback
        return model

    fields: dict[str, Any] = {}
    for name, field_info in model.model_fields.items():
        # Only field presence changes. Copy the FieldInfo so constraints,
        # aliases and metadata survive without mutating the original schema.
        patch_field = deepcopy(field_info)
        patch_field.default = None
        patch_field.default_factory = None
        patch_field.validate_default = False
        fields[name] = (field_info.annotation, patch_field)

    # Field validators can validate supplied values independently. Full-model
    # validators cannot run against an incomplete PATCH (required peers may be
    # absent), so do not inherit the source model itself. Pydantic stores
    # inherited decorators here as well; reapply them through its public API.
    validators: dict[str, Any] = {}
    for name, decorator in model.__pydantic_decorators__.field_validators.items():
        info = decorator.info
        # Keep the original class binding, including ClassVar and super().
        validators[name] = field_validator(
            *info.fields, mode=info.mode, check_fields=info.check_fields
        )(staticmethod(decorator.func))
    partial = create_model(
        f"{model.__name__}Patch",
        __config__=model.model_config.copy(),
        __validators__=validators,
        **fields,
    )
    _PARTIAL_MODEL_CACHE[model] = partial
    return partial


def _clone_bound_method(bound: Any, annotation_overrides: dict[str, Any]) -> Any:
    """Return a per-instance copy of a bound method with patched annotations.

    ``register()`` is called once per viewset instance, but CRUD handlers
    are functions defined once on the class. Mutating
    ``handler.__annotations__`` directly would leak one viewset's body
    schema into every other viewset in the process, so the function is
    cloned first and the clone's annotations are patched instead.
    """
    func = getattr(bound, "__func__", None)
    if func is None:
        # Not a plain bound method (already a partial/closure): patch a
        # fresh annotation dict on the object itself, best-effort.
        try:
            merged = {**getattr(bound, "__annotations__", {}), **annotation_overrides}
            bound.__annotations__ = merged
        except (AttributeError, TypeError):
            pass
        return bound

    new_func = types.FunctionType(
        func.__code__,
        func.__globals__,
        func.__name__,
        func.__defaults__,
        func.__closure__,
    )
    new_func.__dict__.update(func.__dict__)
    new_func.__kwdefaults__ = func.__kwdefaults__
    new_func.__annotations__ = {**func.__annotations__, **annotation_overrides}
    new_func.__doc__ = func.__doc__
    new_func.__module__ = func.__module__
    new_func.__qualname__ = func.__qualname__
    return types.MethodType(new_func, bound.__self__)


class OperationStatus(BaseModel):
    status: bool
    text: str


class _RegisterMixin(_PermissionsMixin, APIRouter):
    """Mixin providing :meth:`register` for CRUD endpoint wiring.

    Subclasses are expected to expose ``self.endpoint``, ``self.tags``,
    ``self.response_model`` and the CRUD handlers
    (``list``, ``get_element``, ``create_element``, ``update_element``,
    ``delete_element``) used by :data:`MAP_METHODS`.
    """

    ALLOWED_METHODS: list[str]
    allowed_methods: Optional[list[str]] = None
    endpoint: Optional[str] = None
    create_model: Optional[type[BaseModel]] = None
    update_model: Optional[type[BaseModel]] = None
    patch_model: Optional[type[BaseModel]] = None
    _registered_methods: set[str]
    _registered_actions: set[tuple[str, str]]
    _config: ListConfig
    _cursor: bool
    _page_schema: type[BaseModel]
    _types: dict[str, Any]

    response_model: Optional[type[BaseModel]] = None
    list_model: Optional[type[BaseModel]] = None

    def get_response_model(self, action: str):
        """Return the response schema at registration time."""
        return self.list_model if action == "LIST" else self.response_model

    def register(
        self,
        methods: Optional[list[str]] = None,
        oauth_protect: Optional[OAuth2PasswordBearer] = None,
        protected_methods: Optional[list[str]] = None,
        auth_dependency: Optional[Callable[..., Any]] = None,
    ) -> None:
        """Register CRUD endpoints on this router.

        Args:
            methods: Logical methods to register. Defaults to all
                allowed methods. Allowed values:
                ``LIST``, ``GET``, ``POST``, ``PUT``, ``PATCH``,
                ``DELETE``. Soft-delete viewsets also accept ``RESTORE``;
                registering DELETE automatically includes RESTORE.
            oauth_protect: ``OAuth2PasswordBearer`` instance used as a
                FastAPI dependency on protected operations.
            protected_methods: Subset of ``methods`` that should require
                the bearer token. RESTORE inherits DELETE protection.
                Ignored if ``oauth_protect`` is None.
            auth_dependency: Optional FastAPI dependency that should run
                on every registered route and populate ``request.state.user``
                for authorization checks.
        """
        protected_methods = list(protected_methods or [])

        if methods is None:
            methods = list(
                self.allowed_methods if self.allowed_methods is not None else self.ALLOWED_METHODS
            )
        if not isinstance(methods, Iterable):
            raise ValueError('methods must be List of methods (e.g. ["GET"])')

        if isinstance(methods, str):
            raise ValueError("methods must be a list of logical actions")
        methods = list(dict.fromkeys(methods))
        if self.allowed_methods is not None:
            allowed = set(self.allowed_methods)
            if self.soft_delete and "DELETE" in allowed:
                allowed.add("RESTORE")
            if set(methods) - allowed:
                raise ValueError("methods exceeds allowed_methods")
        if set(methods) - set(MAP_METHODS) - {"RESTORE"}:
            raise ValueError(f"Unknown method: {set(methods) - set(MAP_METHODS)}")
        soft_delete = getattr(self, "soft_delete", None)
        if soft_delete is not None:
            if "DELETE" in methods and "RESTORE" not in methods:
                methods.append("RESTORE")
            # A protected DELETE must not expose an unprotected way to undo it.
            if "DELETE" in protected_methods and "RESTORE" not in protected_methods:
                protected_methods.append("RESTORE")
        elif "RESTORE" in methods:
            raise ValueError("RESTORE requires soft_delete configuration")

        # Sort so LIST is registered before GET/{id}.
        sorted_methods = sorted(
            methods,
            key=lambda m: _METHOD_ORDER.index(m) if m in _METHOD_ORDER else len(_METHOD_ORDER),
        )

        register_actions(self, auth_dependency, oauth_protect, protected_methods)
        for method in sorted_methods:
            if method in self._registered_methods:
                continue
            spec: Any = _RESTORE_SPEC if method == "RESTORE" else MAP_METHODS.get(method)
            if not spec:
                raise ValueError(
                    f"Unknown method: {method}. " f"Allowed methods: {list(MAP_METHODS.keys())}"
                )

            handler = self._build_handler(
                method, spec, oauth_protect if method in protected_methods else None
            )
            endpoint = (self.endpoint or "") + spec.get("path", "")
            response_model = self._build_response_model(spec)
            route_name = self._build_route_name(method)
            openapi_extra = self._build_openapi_extra(spec)
            dependencies = []
            if auth_dependency is not None:
                dependencies.append(Depends(auth_dependency))
            if getattr(self, "nested", None) is not None:
                # Authenticate before revealing whether a parent exists. The
                # handler's token dependency reuses FastAPI's dependency cache.
                if method in protected_methods and oauth_protect is not None:
                    dependencies.append(Depends(oauth_protect))
                dependencies.append(Depends(self.parent_context))
                openapi_extra = self._nested_openapi_extra(openapi_extra)

            self.add_api_route(
                endpoint,
                handler,
                response_model=response_model,
                responses={
                    400: {"description": "Invalid request"},
                    403: {"description": "Permission denied"},
                    404: {"description": "Object not found"},
                    409: {"description": "Database constraint conflict"},
                },
                methods=[spec["http_method"]],
                name=route_name,
                openapi_extra=openapi_extra,
                dependencies=dependencies,
            )
            self._registered_methods.add(method)

    # --- helpers ---------------------------------------------------

    def _build_handler(self, method, spec, oauth_protect):
        """Bind per-operation models and dependencies without mutating shared methods."""
        handler = getattr(self, spec["method"])

        # Hint FastAPI/Pydantic about the body schema if the handler
        # carries an ``item`` parameter. The handler is cloned first
        # so patching never mutates the shared class-level function
        # (which would leak this viewset's schema into other
        # viewsets). PATCH gets an all-optional partial model so
        # clients may send any subset of fields.
        if (self.create_model or self.update_model or self.patch_model) and "item" in getattr(
            handler, "__annotations__", {}
        ):
            body_model = self.create_model if method == "POST" else self.update_model
            if method == "PATCH":
                body_model = self.patch_model or (
                    _build_partial_model(body_model) if body_model else None
                )
            if body_model is None:
                raise ValueError(f"Provide a body schema for {method}")
            if getattr(self, "nested", None) is not None:
                body_model = self._nested_body_model(body_model)
            if getattr(self, "_resolved_owner_field", None):
                body_model = self._permission_body_model(body_model)
            handler = _clone_bound_method(handler, {"item": body_model})

        original_doc = handler.__doc__
        handler_globals = getattr(handler, "__globals__", {})

        # PUT vs PATCH share an underlying handler but differ in the
        # ``partial`` flag.
        if spec["method"] == "update_element":
            handler = functools.partial(handler, partial=method == "PATCH")
            handler.__doc__ = original_doc

        if oauth_protect is not None:
            handler = functools.partial(handler, token=Depends(oauth_protect))
            handler.__doc__ = original_doc

        if method == "LIST" and "limit" in inspect.signature(handler).parameters:
            handler = functools.partial(handler)
            handler.__doc__ = original_doc
            params = []
            for original in inspect.signature(handler).parameters.values():
                param = original
                if param.name == "offset" and self._cursor:
                    continue
                if param.name == "limit" and (
                    self._cursor
                    or self._config.page_size != ListConfig.page_size
                    or self._config.max_page_size != ListConfig.max_page_size
                ):
                    param = param.replace(
                        default=Query(
                            self._config.page_size,
                            ge=int(self._cursor),
                            le=self._config.max_page_size,
                        )
                    )
                params.append(param)
            vars(handler)["__signature__"] = inspect.signature(handler).replace(parameters=params)

        if isinstance(handler, functools.partial):
            if spec["method"] == "update_element":
                signature = inspect.signature(handler)
                vars(handler)["__signature__"] = signature.replace(
                    parameters=[p for p in signature.parameters.values() if p.name != "partial"]
                )
            # Older FastAPI resolves postponed annotations using the
            # callable's globals. A partial does not expose them itself.
            vars(handler)["__globals__"] = handler_globals

        return handler

    def _build_openapi_extra(self, spec) -> Optional[dict[str, Any]]:
        """Document dynamic LIST filter parameters in OpenAPI.

        Filters are parsed from ``request.query_params`` at runtime, so
        FastAPI cannot see them in the handler signature. Advertise the
        whitelisted ``ListConfig.filters`` fields (and their ``__op``
        variants) explicitly via ``openapi_extra``.
        """
        if not spec.get("is_list"):
            return None

        parameters = []
        if self._cursor:
            parameters.append(
                {
                    "name": "cursor",
                    "in": "query",
                    "required": False,
                    "schema": {"type": "string"},
                    "description": "Previous next_cursor",
                }
            )
        for name in self._config.filters:
            adapter = self._types.get(name)
            schema = filter_schema(adapter) if adapter else {"type": "string"}
            for op in ("eq", *FILTER_OPS):
                parameters.append(
                    {
                        "name": name if op == "eq" else f"{name}__{op}",
                        "in": "query",
                        "required": False,
                        "schema": schema if op != "in" else {"type": "string"},
                        "description": "Comma-separated values" if op == "in" else f"{name} ({op})",
                    }
                )
        return {"parameters": parameters} if parameters else None

    def _build_response_model(self, spec):
        if spec["http_method"] == "DELETE" or spec["method"] == "restore_element":
            return OperationStatus
        if spec.get("is_list"):
            if self._cursor:
                return self._page_schema
            schema = self.get_response_model("LIST")
            return types.GenericAlias(list, schema) if schema else None
        return self.get_response_model(spec["http_method"])

    def _build_route_name(self, method: str) -> str:
        """Build a stable route name for OpenAPI/url_path_for."""
        endpoint = self.endpoint or ""
        slug = endpoint.replace("/", "_").strip("_") or "root"
        return f"{method.lower()}_{slug}"
