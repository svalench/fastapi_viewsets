"""Common router configuration and request preparation for both execution modes."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Generic, Optional, Type, TypeVar, cast

from fastapi import HTTPException
from pydantic import BaseModel

from fastapi_viewsets._register import _RegisterMixin
from fastapi_viewsets.constants import ALLOWED_METHODS
from fastapi_viewsets.db_conf import get_orm_adapter
from fastapi_viewsets.filtering import (
    field_adapters,
    get_list_config,
    parse_filters,
    parse_ordering_param,
)
from fastapi_viewsets.nested import NestedConfig
from fastapi_viewsets.orm.base import BaseORMAdapter
from fastapi_viewsets.pagination import cursor_order, decode_cursor, page_model, page_result
from fastapi_viewsets.serializer_utils import get_prefetch_related, get_select_related
from fastapi_viewsets.soft_delete import SoftDeleteConfig

M = TypeVar("M")
S = TypeVar("S", bound=BaseModel)


class View(_RegisterMixin, Generic[M, S]):
    """Configuration shared by sync and async routers. Request data stays local."""

    ALLOWED_METHODS = ALLOWED_METHODS
    is_async = False
    model: Type[M]
    response_model: Optional[Type[S]] = None
    list_model: Optional[Type[BaseModel]] = None
    soft_delete: Optional[SoftDeleteConfig] = None
    nested: Optional[NestedConfig] = None

    def __init__(
        self,
        *args,
        allowed_methods: Optional[list[str]] = None,
        endpoint: Optional[str] = None,
        model: Optional[Type[M]] = None,
        db_session: Optional[Callable[[], Any]] = None,
        response_model: Optional[Type[S]] = None,
        create_model: Optional[Type[BaseModel]] = None,
        update_model: Optional[Type[BaseModel]] = None,
        patch_model: Optional[Type[BaseModel]] = None,
        list_model: Optional[Type[BaseModel]] = None,
        orm_adapter: Optional[BaseORMAdapter] = None,
        soft_delete: Optional[SoftDeleteConfig] = None,
        nested: Optional[NestedConfig] = None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        cls = type(self)
        self.endpoint = endpoint if endpoint is not None else cls.endpoint
        self.allowed_methods = (
            allowed_methods if allowed_methods is not None else cls.allowed_methods
        )
        self.model = cast(Type[M], model or getattr(cls, "model", None))
        self.response_model = response_model or cls.response_model
        self.create_model = create_model or cls.create_model or self.response_model
        self.update_model = update_model or cls.update_model or self.response_model
        self.patch_model = patch_model or cls.patch_model
        self.list_model = list_model or cls.list_model or self.response_model
        self.orm_adapter = orm_adapter or getattr(cls, "orm_adapter", None) or get_orm_adapter()
        self.db_session = db_session or getattr(cls, "db_session", None)
        if self.db_session is None:
            self.db_session = getattr(
                self.orm_adapter, "get_async_session" if self.is_async else "get_session", None
            )
        self.soft_delete = soft_delete if soft_delete is not None else cls.soft_delete
        if self.soft_delete is not None:
            if not isinstance(self.soft_delete, SoftDeleteConfig):
                raise TypeError("soft_delete must be a SoftDeleteConfig or None")
            if self.model is None:
                raise ValueError("soft deletion requires a model")
            self.orm_adapter.validate_soft_delete(self.model, self.soft_delete)
        self._configure_nested(nested or cls.nested)
        self._registered_actions = set()
        self._registered_methods = set()
        self._configure_permissions()
        self._configure_list()
        self._relations = {}
        for op in ("POST", "PUT", "PATCH", "GET", "DELETE"):
            schema = self.get_response_model(op)
            self._relations[op] = get_select_related(schema), get_prefetch_related(schema)

    def get_response_model(self, action: str):
        """Return the response schema at registration time."""
        return self.list_model if action == "LIST" else self.response_model

    def _configure_list(self):
        schema = self.get_response_model("LIST")
        config = get_list_config(schema if hasattr(schema, "ListConfig") else self.response_model)
        overrides = {}
        for attr in (
            "search_fields",
            "ordering_fields",
            "ordering",
            "pagination",
            "page_size",
            "max_page_size",
            "filter_fields",
        ):
            if hasattr(type(self), attr):
                overrides["filters" if attr == "filter_fields" else attr] = getattr(
                    type(self), attr
                )
        self._config = config = replace(config, **overrides)
        if (
            config.pagination not in ("offset", "cursor")
            or not 1 <= config.page_size <= config.max_page_size
        ):
            raise ValueError("Invalid pagination mode or page size")
        self._cursor = config.pagination == "cursor"
        self._list_relations = get_select_related(schema), get_prefetch_related(schema)
        names = set(config.filters)
        if self._cursor:
            names.update(k.lstrip("-") for k in cursor_order(config.ordering))
            names.update(config.ordering_fields)
            self._page_schema = page_model(schema)
        self._types = field_adapters(schema, names)
        keys = cursor_order(config.ordering) + list(config.ordering_fields)
        if self._cursor and any(k.lstrip("-") not in self._types for k in keys):
            raise ValueError("Cursor ordering fields and id must be in the list schema")

    def _list_options(self, request, limit, offset, search, ordering):
        self._check_permissions(request, "LIST")
        config = self._config
        limit = limit if isinstance(limit, int) else config.page_size
        offset = offset if isinstance(offset, int) else 0
        if not int(self._cursor) <= limit <= config.max_page_size or offset < 0:
            raise HTTPException(422, "Invalid page size or offset")
        params = request.query_params if request is not None else {}
        order = parse_ordering_param(ordering, config.ordering_fields, config.ordering)
        opts = self._orm_options(request)
        if self._cursor:
            if offset or "offset" in params:
                raise HTTPException(422, "Use cursor instead of offset")
            order = cursor_order(order)
            opts["cursor_values"] = decode_cursor(params.get("cursor"), order, self._types)
        return dict(
            limit=limit + int(self._cursor),
            offset=offset,
            ordering=order or [],
            filters=parse_filters(params, config.filters, self._types),
            search=search,
            search_fields=config.search_fields,
            select_related=self._list_relations[0],
            prefetch_related=self._list_relations[1],
            **opts,
        )

    def _finish_list(self, rows, options):
        if self._cursor:
            return page_result(rows, options["limit"] - 1, options["ordering"])
        return rows

    def before_create(self, data, request):
        return data

    def after_create(self, instance, request):
        pass

    def before_update(self, instance, data, request):
        return data

    def after_update(self, instance, request):
        pass

    def before_delete(self, instance, request):
        pass

    def after_delete(self, instance, request):
        pass

    def _needs_row(self, action):
        methods = ("before_delete", "after_delete") if action == "DELETE" else ("before_update",)
        return bool(self._permissions) or any(
            getattr(type(self), m) is not getattr(View, m) for m in methods
        )

    def _write_options(self, request, action, callback=None):
        opts = self._create_options(request) if action == "POST" else self._orm_options(request)
        if getattr(self.orm_adapter, "supports_write_context", False) is True:
            if callback is not None:
                opts["before_write"] = callback
            if (action != "DELETE" or callback is not None) and any(self._relations[action]):
                opts["relations"] = self._relations[action]
        return opts
