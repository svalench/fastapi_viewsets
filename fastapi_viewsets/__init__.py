"""Public package interface for ``fastapi_viewsets``.

Exposes :class:`BaseViewset` (synchronous) and :class:`AsyncBaseViewset`
(asynchronous) — DRF-style viewsets that auto-generate CRUD endpoints
on top of FastAPI's ``APIRouter``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, TypeVar, Union

from fastapi import Body, Depends, Query, Request
from pydantic import BaseModel

from fastapi_viewsets._compat import model_to_dict
from fastapi_viewsets.constants import ALLOWED_METHODS
from fastapi_viewsets.db_conf import get_orm_adapter
from fastapi_viewsets.lifecycle import adapter_lifespan, transaction_sessions
from fastapi_viewsets.nested import NestedConfig
from fastapi_viewsets.orm.base import BaseORMAdapter
from fastapi_viewsets.permissions import (
    BasePermission,
    IsAdmin,
    IsAdminUser,
    IsAuthenticated,
    IsOwner,
    get_user,
    init_permissions,
)
from fastapi_viewsets.routing import ViewSetRouter, action
from fastapi_viewsets.soft_delete import SoftDeleteConfig
from fastapi_viewsets.utils import (
    create_element,
    delete_element,
    get_element_by_id,
    get_list_queryset,
    update_element,
)
from fastapi_viewsets.view import View

# Type variables for generic types
ModelType = TypeVar("ModelType")
ResponseModelType = TypeVar("ResponseModelType", bound=BaseModel)


def _noop_dependency() -> None:
    """Optional-auth placeholder used as a FastAPI dependency.

    Returns ``None`` and is overridden in :meth:`BaseViewset.register`
    when an OAuth2 dependency is provided.
    """
    return None


# Backward-compatible alias for the previous ``butle`` name.
butle = _noop_dependency


class BaseViewset(View[ModelType, ResponseModelType]):
    """Synchronous CRUD viewset.

    Provides ``LIST``, ``GET``, ``POST``, ``PUT``, ``PATCH`` and
    ``DELETE`` endpoints generated from an ORM model and a Pydantic
    response model. Routes are wired by :meth:`register`.
    """

    is_async = False

    # ------------------------------------------------------------------
    # CRUD handlers
    # ------------------------------------------------------------------

    def list(
        self,
        limit: int = Query(10, ge=0, le=10000),
        offset: int = Query(0, ge=0),
        search: Optional[str] = None,
        ordering: Optional[str] = None,
        request: Request = None,  # type: ignore[assignment]  # FastAPI injects Request
        token: str = Depends(_noop_dependency),
    ) -> Union[List[ModelType], Dict[str, Any]]:
        """List items with pagination, search, ordering and filters.

        Query parameters (behaviour is driven by the response schema's
        ``ListConfig`` — see :mod:`fastapi_viewsets.filtering`):

        * ``limit`` / ``offset`` — pagination.
        * ``search`` — case-insensitive substring match across
          ``ListConfig.search_fields``.
        * ``ordering`` — comma-separated fields, ``-`` prefix for
          descending, validated against ``ListConfig.ordering_fields``.
        * ``<field>`` / ``<field>__<op>`` — exact and comparison filters
          on ``ListConfig.filters`` fields.
        """
        options = self._list_options(request, limit, offset, search, ordering)
        rows = self.get_queryset(request, **options)
        return self._finish_list(rows, options)

    def get_queryset(self, request, **options):
        """Execute a scoped list query, preserving the prepared page and filters."""
        return get_list_queryset(
            self.model, db_session=self.db_session, orm_adapter=self.orm_adapter, **options
        )

    def get_object(self, id, request=None):
        """Retrieve an object within this request's scope."""
        return get_element_by_id(
            self.model,
            db_session=self.db_session,
            id=id,
            orm_adapter=self.orm_adapter,
            select_related=self._relations["GET"][0],
            prefetch_related=self._relations["GET"][1],
            **self._orm_options(request),
        )

    def get_element(
        self,
        id: Union[int, str],
        request: Request = None,  # type: ignore[assignment]  # FastAPI injects Request
        token: str = Depends(_noop_dependency),
    ) -> ModelType:
        """Retrieve a single item by ID."""
        if id is None or (isinstance(id, str) and id.strip() == ""):
            from fastapi import HTTPException
            from starlette import status

            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Element id cannot be empty",
            )
        self._check_permissions(request, "GET")
        element = self.get_object(id, request)
        self._check_object_permissions(request, "GET", element)
        return element

    def create_element(
        self,
        item: ResponseModelType = Body(...),
        request: Request = None,  # type: ignore[assignment]  # FastAPI injects Request
        token: str = Depends(_noop_dependency),
    ) -> ModelType:
        """Create a new item."""
        self._check_permissions(request, "POST")
        data = self.before_create(model_to_dict(item), request)
        result = create_element(
            self.model,
            db_session=self.db_session,
            data=data,
            orm_adapter=self.orm_adapter,
            **self._write_options(request, "POST"),
        )
        self.after_create(result, request)
        return result

    def update_element(
        self,
        id: Union[int, str],
        item: ResponseModelType = Body(...),
        request: Request = None,  # type: ignore[assignment]  # FastAPI injects Request
        token: str = Depends(_noop_dependency),
        partial: bool = False,
    ) -> ModelType:
        """Update an existing item.

        ``partial=True`` (used by ``PATCH``) only writes fields the
        client explicitly set, preserving correct PATCH semantics under
        Pydantic v2.
        """
        action = self._action_from_partial(partial)
        self._check_permissions(request, action)
        data = model_to_dict(item, exclude_unset=partial)

        def check(row):
            self._check_object_permissions(request, action, row)
            return self.before_update(row, data, request)

        callback = check if self._needs_row(action) else None
        options = self._write_options(request, action, callback)
        if callback and "before_write" not in options:
            data = check(self.get_object(id, request))
        result = update_element(
            self.model,
            self.db_session,
            id,
            data,
            partial=partial,
            orm_adapter=self.orm_adapter,
            **options,
        )
        self.after_update(result, request)
        return result

    def delete_element(
        self,
        id: Union[int, str],
        request: Request = None,  # type: ignore[assignment]  # FastAPI injects Request
        token: str = Depends(_noop_dependency),
    ) -> Dict[str, Union[bool, str]]:
        """Delete an item by ID."""
        self._check_permissions(request, "DELETE")
        existing = None

        def check(row):
            nonlocal existing
            self._check_object_permissions(request, "DELETE", row)
            existing = row
            self.before_delete(row, request)

        callback = check if self._needs_row("DELETE") else None
        options = self._write_options(request, "DELETE", callback)
        if callback and "before_write" not in options:
            check(self.get_object(id, request))
        result = delete_element(
            self.model, self.db_session, id, orm_adapter=self.orm_adapter, **options
        )
        if result is True:
            self.after_delete(existing, request)
            return {"status": True, "text": "successfully deleted"}
        return {"status": False, "text": "deletion failed"}

    def restore_element(
        self,
        id: Union[int, str],
        request: Request = None,  # type: ignore[assignment]  # FastAPI injects Request
        token: str = Depends(_noop_dependency),
    ) -> Dict[str, Union[bool, str]]:
        """Restore a soft-deleted item; active or missing IDs return 404."""
        if self.soft_delete is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="Soft deletion is not enabled")
        self._check_permissions(request, "RESTORE")
        result = self.orm_adapter.restore_element(
            self.model, self.db_session, id, **self._orm_options(request)
        )
        return {
            "status": result,
            "text": "successfully restored" if result else "restoration failed",
        }


# Re-export async viewset for convenience.
from fastapi_viewsets.async_base import AsyncBaseViewset  # noqa: E402

__all__ = [
    "adapter_lifespan",
    "transaction_sessions",
    "action",
    "ViewSetRouter",
    "ALLOWED_METHODS",
    "BaseORMAdapter",
    "get_orm_adapter",
    "BaseViewset",
    "AsyncBaseViewset",
    "SoftDeleteConfig",
    "NestedConfig",
    "BasePermission",
    "IsAuthenticated",
    "IsOwner",
    "IsAdmin",
    "IsAdminUser",
    "init_permissions",
    "get_user",
]
