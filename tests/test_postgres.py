"""Run against the disposable PostgreSQL service in CI or an explicit test DSN."""

import os
from uuid import uuid4

import pytest
from sqlalchemy import Boolean, Column, Integer, String

from fastapi_viewsets.orm.sqlalchemy_adapter import SQLAlchemyAdapter

URL = os.getenv("VIEWSETS_TEST_POSTGRES")


@pytest.mark.skipif(not URL, reason="Set VIEWSETS_TEST_POSTGRES to a test DSN")
@pytest.mark.asyncio
async def test_postgres_returning_and_async_reads():
    adapter = SQLAlchemyAdapter(URL, async_database_url=URL.replace("+psycopg:", "+asyncpg:"))

    class Item(adapter.Base):
        __tablename__ = "fv_test_" + uuid4().hex
        id = Column(Integer, primary_key=True)
        name = Column(String, nullable=False)
        active = Column(Boolean, nullable=True)

    Item.__table__.create(adapter.engine)
    try:
        saved = adapter.create_element(Item, adapter.get_session, {"name": "new"})
        pk = str(saved.id)
        assert (
            adapter.update_element(Item, adapter.get_session, pk, {"name": "sync"}).name == "sync"
        )
        row = await adapter.get_element_by_id_async(Item, adapter.get_async_session, pk)
        assert row.name == "sync"
        updated = await adapter.update_element_async(
            Item, adapter.get_async_session, pk, {"name": "async"}
        )
        assert updated.name == "async"
        assert await adapter.delete_element_async(Item, adapter.get_async_session, pk)

        for active in (False, False, True, True, None):
            adapter.create_element(Item, adapter.get_session, {"name": "item", "active": active})
        enabled = adapter.get_list_queryset(
            Item, adapter.get_session, filters={"active": ("gt", False)}, ordering=["id"]
        )
        assert [item.active for item in enabled] == [True, True]
        rows = await adapter.get_list_queryset_async(
            Item,
            adapter.get_async_session,
            filters={"active": ("lte", True)},
            ordering=["-active", "id"],
            cursor_values=[True, enabled[0].id],
        )
        assert [item.active for item in rows] == [True, False, False]
    finally:
        Item.__table__.drop(adapter.engine)
        await adapter.dispose()
