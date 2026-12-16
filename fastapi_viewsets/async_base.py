"""Asynchronous CRUD viewset for SQLAlchemy 2.x and Tortoise ORM."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, TypeVar, Union

from fastapi import Body, Depends, Query, Request
from pydantic import BaseModel

from fastapi_viewsets._compat import model_to_dict
from fastapi_viewsets.async_utils import (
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


async def _resolve(value):
    from inspect import isawaitable

    return await value if isawaitable(value) else value


async def _noop_dependency() -> None:
    """Optional-auth placeholder used as a FastAPI dependency."""
    return None


# Backward-compatible alias.
butle = _noop_dependency


class AsyncBaseViewset(View[ModelType, ResponseModelType]):
    """Asynchronous CRUD viewset.

    Mirrors :class:`fastapi_viewsets.BaseViewset` but exposes ``async``
    handlers backed by an async-capable ORM adapter (SQLAlchemy
    AsyncSession or Tortoise ORM).
    """

    is_async = True

    # ------------------------------------------------------------------
    # CRUD handlers
    # ------------------------------------------------------------------

    async def list(
        self,
        limit: int = Query(10, ge=0, le=10000),
        offset: int = Query(0, ge=0),
        search: Optional[str] = None,
        ordering: Optional[str] = None,
        request: Request = None,  # type: ignore[assignment]  # FastAPI injects Request
        token: str = Depends(_noop_dependency),
    ) -> Union[List[ModelType], Dict[str, Any]]:
        """List items with pagination, search, ordering and filters (async).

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
        rows = await self.get_queryset(request, **options)
        return self._finish_list(rows, options)

    async def get_queryset(self, request, **options):
        """Execute a scoped list query, preserving the prepared page and filters."""
        return await get_list_queryset(
            self.model, db_session=self.db_session, orm_adapter=self.orm_adapter, **options
        )

    async def get_object(self, id, request=None):
        """Retrieve an object within this request's scope."""
        return await get_element_by_id(
            self.model,
            db_session=self.db_session,
            id=id,
            orm_adapter=self.orm_adapter,
            select_related=self._relations["GET"][0],
            prefetch_related=self._relations["GET"][1],
            **self._orm_options(request),
        )

    async def get_element(
        self,
        id: Union[int, str],
        request: Request = None,  # type: ignore[assignment]  # FastAPI injects Request
        token: str = Depends(_noop_dependency),
    ) -> ModelType:
        """Retrieve a single item by ID (async)."""
        if id is None or (isinstance(id, str) and id.strip() == ""):
            from fastapi import HTTPException
            from starlette import status

            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Element id cannot be empty",
            )
        self._check_permissions(request, "GET")
        element = await self.get_object(id, request)
        self._check_object_permissions(request, "GET", element)
        return element

    async def create_element(
        self,
        item: ResponseModelType = Body(...),
        request: Request = None,  # type: ignore[assignment]  # FastAPI injects Request
        token: str = Depends(_noop_dependency),
    ) -> ModelType:
        """Create a new item (async)."""
        self._check_permissions(request, "POST")
        data = await _resolve(self.before_create(model_to_dict(item), request))
        result = await create_element(
            self.model,
            db_session=self.db_session,
            data=data,
            orm_adapter=self.orm_adapter,
            **self._write_options(request, "POST"),
        )
        await _resolve(self.after_create(result, request))
        return result

    async def update_element(
        self,
        id: Union[int, str],
        item: ResponseModelType = Body(...),
        request: Request = None,  # type: ignore[assignment]  # FastAPI injects Request
        token: str = Depends(_noop_dependency),
        partial: bool = False,
    ) -> ModelType:
        """Update an existing item (async).

        ``partial=True`` (used by ``PATCH``) only writes fields the
        client explicitly set.
        """
        action = self._action_from_partial(partial)
        self._check_permissions(request, action)
        data = model_to_dict(item, exclude_unset=partial)

        async def check(row):
            self._check_object_permissions(request, action, row)
            return await _resolve(self.before_update(row, data, request))

        callback = check if self._needs_row(action) else None
        options = self._write_options(request, action, callback)
        if callback and "before_write" not in options:
            data = await check(await self.get_object(id, request))
        result = await update_element(
            self.model,
            self.db_session,
            id,
            data,
            partial=partial,
            orm_adapter=self.orm_adapter,
            **options,
        )
        await _resolve(self.after_update(result, request))
        return result

    async def delete_element(
        self,
        id: Union[int, str],
        request: Request = None,  # type: ignore[assignment]  # FastAPI injects Request
        token: str = Depends(_noop_dependency),
    ) -> Dict[str, Union[bool, str]]:
        """Delete an item by ID (async)."""
        self._check_permissions(request, "DELETE")
        existing = None

        async def check(row):
            nonlocal existing
            self._check_object_permissions(request, "DELETE", row)
            existing = row
            await _resolve(self.before_delete(row, request))

        callback = check if self._needs_row("DELETE") else None
        options = self._write_options(request, "DELETE", callback)
        if callback and "before_write" not in options:
            await check(await self.get_object(id, request))
        result = await delete_element(
            self.model, self.db_session, id, orm_adapter=self.orm_adapter, **options
        )
        if result is True:
            await _resolve(self.after_delete(existing, request))
            return {"status": True, "text": "successfully deleted"}
        return {"status": False, "text": "deletion failed"}

    async def restore_element(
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
        result = await self.orm_adapter.restore_element_async(
            self.model, self.db_session, id, **self._orm_options(request)
        )
        return {
            "status": result,
            "text": "successfully restored" if result else "restoration failed",
        }

    async def resolve_parent(self, request: Request) -> Any:
        """Look up the parent; override to add application-specific permissions."""
        model, session, parent_id, options = self._parent_lookup_args(request)
        parent = await self.orm_adapter.get_element_by_id_async(
            model, session, parent_id, **options
        )
        if parent is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=404, detail="Parent not found")
        return parent
