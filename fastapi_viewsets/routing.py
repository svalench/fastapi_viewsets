"""Custom actions reuse the view's auth, nesting and object checks."""

from __future__ import annotations

import inspect
from typing import Callable, Optional

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool


def action(*, detail: bool, methods=("GET",), path: Optional[str] = None, **options) -> Callable:
    """Expose a bound method as a collection or detail operation."""
    if isinstance(methods, str) or not methods:
        raise ValueError("methods must be a non-empty sequence")
    verbs = tuple(dict.fromkeys(m.upper() for m in methods))
    if not set(verbs).issubset({"GET", "POST", "PUT", "PATCH", "DELETE"}):
        raise ValueError("Unsupported action verb")

    def decorate(func):
        slug = path if path is not None else func.__name__.replace("_", "-")
        if not slug or any(c in slug for c in "/{}?#") or slug in (".", ".."):
            raise ValueError("Action path must be a single static segment")
        func.__viewset_action__ = (detail, verbs, slug, options)
        return func

    return decorate


def _gate(view, name, detail):
    async def authorize(request: Request):
        view._check_permissions(request, name)
        if detail:
            loader = view.get_object
            args = (request.path_params["id"], request)
            if inspect.iscoroutinefunction(loader):
                obj = await loader(*args)
            else:
                obj = await run_in_threadpool(loader, *args)
            view._check_object_permissions(request, name, obj)
            request.state.viewset_object = obj

    return authorize


def register_actions(view, auth, oauth, protected):
    seen = set()
    for name in dir(type(view)):
        spec = getattr(inspect.getattr_static(type(view), name), "__viewset_action__", None)
        if spec is None:
            continue
        detail, verbs, slug, options = spec
        url = (view.endpoint or "") + ("/{id}/" if detail else "/") + slug
        if detail and slug == "restore" and view.soft_delete and "POST" in verbs:
            raise ValueError("Action conflicts with RESTORE")
        handler = getattr(view, name)
        if detail and "id" not in inspect.signature(handler).parameters:
            raise ValueError("Detail actions must accept id")
        dependencies = []
        if auth is not None:
            dependencies.append(Depends(auth))
        if oauth is not None and (name in protected or name.upper() in protected):
            dependencies.append(Depends(oauth))
        if view.nested:
            dependencies.append(Depends(view.parent_context))
        dependencies.append(Depends(_gate(view, name, detail)))
        kwargs = dict(options)
        dependencies.extend(kwargs.pop("dependencies", []))
        if view.nested:
            kwargs["openapi_extra"] = view._nested_openapi_extra(kwargs.get("openapi_extra"))
        for verb in verbs:
            if (verb, url) in seen:
                raise ValueError(f"Duplicate action {verb} {url}")
            seen.add((verb, url))
            if (verb, url) in view._registered_actions:
                continue
            view.add_api_route(url, handler, methods=[verb], dependencies=dependencies, **kwargs)
            view._registered_actions.add((verb, url))


class ViewSetRouter(APIRouter):
    """Register declarative classes or existing instances under a single router."""

    def register(
        self,
        viewset,
        *,
        methods=None,
        auth_dependency=None,
        oauth_protect=None,
        protected_methods=None,
        **options,
    ):
        if isinstance(viewset, type):
            viewset = viewset(**options)
        elif options:
            raise TypeError("Pass constructor options with a viewset class")
        viewset.register(
            methods=methods,
            auth_dependency=auth_dependency,
            oauth_protect=oauth_protect,
            protected_methods=protected_methods,
        )
        self.include_router(viewset)
        return viewset
