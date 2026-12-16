"""Lifespan and transaction helpers for application-owned database resources."""

from __future__ import annotations

from contextlib import asynccontextmanager
from inspect import isawaitable
from typing import Any, Callable

from fastapi import FastAPI

from fastapi_viewsets.orm.base import BaseORMAdapter

try:
    from sqlalchemy.ext.asyncio import AsyncConnection, async_sessionmaker
    from sqlalchemy.orm import sessionmaker
except ImportError:
    _HAS_SQLALCHEMY = False
else:
    _HAS_SQLALCHEMY = True


def adapter_lifespan(adapter: BaseORMAdapter) -> Callable:
    """Open the configured adapter and release its resources on shutdown."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            initialize = getattr(adapter, "initialize", None)
            if initialize is not None:
                result = initialize()
                if isawaitable(result):
                    await result
            yield
        finally:
            close = getattr(adapter, "dispose", None) or getattr(adapter, "close", None)
            if close is not None:
                result = close()
                if isawaitable(result):
                    await result

    return lifespan


def transaction_sessions(connection: Any) -> Callable[[], Any]:
    """Bind short-lived sessions to an existing SQLAlchemy transaction.

    The caller owns the connection, commits on success and rolls back on error.
    Use a separate connection per request or task.
    """
    if not _HAS_SQLALCHEMY:
        raise ImportError("Install fastapi-viewsets[sqlalchemy] to use transaction_sessions")

    if not connection.in_transaction():
        raise ValueError("An active SQLAlchemy connection transaction is required")
    factory = async_sessionmaker if isinstance(connection, AsyncConnection) else sessionmaker
    return factory(bind=connection, join_transaction_mode="rollback_only", expire_on_commit=False)
