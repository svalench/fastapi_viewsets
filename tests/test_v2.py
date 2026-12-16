"""Public HTTP and ORM contracts for 2.0."""

from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Column, ForeignKey, Integer, String, event
from sqlalchemy.orm import relationship

from fastapi_viewsets import AsyncBaseViewset, BasePermission, BaseViewset, ViewSetRouter, action
from fastapi_viewsets.filtering import field_adapters, parse_filters
from fastapi_viewsets.orm.sqlalchemy_adapter import SQLAlchemyAdapter


class ProductIn(BaseModel):
    name: str
    price: int
    brand_id: Optional[int] = None


class Summary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    price: int


class BrandOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str


class ProductOut(Summary):
    brand: Optional[BrandOut]

    class RelatedConfig:
        select_related = ["brand"]


@pytest.fixture(params=[BaseViewset, AsyncBaseViewset], ids=["sync", "async"])
def store(request, tmp_path):
    adapter = SQLAlchemyAdapter(f"sqlite:///{tmp_path}/store.db")

    class Brand(adapter.Base):
        __tablename__ = "brands"
        id = Column(Integer, primary_key=True)
        title = Column(String, nullable=False)

    class Product(adapter.Base):
        __tablename__ = "products"
        id = Column(Integer, primary_key=True)
        name = Column(String, nullable=False)
        price = Column(Integer, nullable=False)
        brand_id = Column(Integer, ForeignKey(Brand.id))
        brand = relationship(Brand)

    adapter.Base.metadata.create_all(adapter.engine)
    with adapter.get_session() as session:
        session.add(Brand(title="ACME"))
        session.add_all(
            Product(name=n, price=p, brand_id=1)
            for n, p in [("low", 1), ("0012", 15), ("equal", 15), ("high", 40)]
        )
        session.commit()
    queries = []
    engine = adapter.async_engine.sync_engine if request.param.is_async else adapter.engine

    @event.listens_for(engine, "before_cursor_execute")
    def count(conn, cursor, statement, params, ctx, many):
        queries.append(statement.split()[0])

    class Items(request.param):
        model = Product
        orm_adapter = adapter
        endpoint = "/items"
        response_model = ProductOut
        create_model = update_model = ProductIn
        list_model = Summary
        filter_fields = ["name", "price"]
        ordering = ["id"]

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            await adapter.dispose()

    yield Items, FastAPI(lifespan=lifespan), queries


def mount(app, cls, **opts):
    router = ViewSetRouter()
    instance = router.register(cls, **opts)
    app.include_router(router)
    return instance


def test_output_eager_loading_and_write_budgets(store):
    Items, app, sql = store
    mount(app, Items)
    with TestClient(app) as c:
        data = {"name": "new", "price": 13, "brand_id": 1}
        created = c.post("/items", json=data)
        assert created.status_code == 200, created.text
        assert created.json()["brand"]["title"] == "ACME"
        assert len(sql) == 2
        for method, payload in (("PUT", data), ("PATCH", {"name": "changed"})):
            sql.clear()
            result = c.request(method, "/items/1", json=payload)
            assert result.status_code == 200, result.text
            assert len(sql) <= 3
            assert result.json() == c.get("/items/1").json()
            assert result.json()["brand"]["title"] == "ACME"
        sql.clear()
        assert c.delete("/items/1").json()["status"] is True
        assert sql == ["SELECT", "DELETE"]


def test_single_statement_update_and_empty_patch(store):
    Items, app, sql = store
    mount(app, Items, response_model=Summary)
    with TestClient(app) as client:
        response = client.patch("/items/1", json={"price": 7})
        assert response.json()["price"] == 7
        assert sql in (["UPDATE"], ["UPDATE", "SELECT"])
        assert client.patch("/items/1", json={}).json() == response.json()
        assert client.patch("/items/404", json={"name": "x"}).status_code == 404


def test_typed_ranges_and_openapi(store):
    Items, app, _ = store
    mount(app, Items, tags=["Products"])
    with TestClient(app) as c:
        for query in ("price__gte=10&price__lte=20", "price__lte=20&price__gte=10"):
            assert [r["id"] for r in c.get("/items?" + query).json()] == [2, 3]
        assert c.get("/items?name=0012").json() == [{"name": "0012", "id": 2, "price": 15}]
        assert c.get("/items?price=nope").status_code == 422
        spec = app.openapi()["paths"]
        listing = spec["/items"]["get"]
        assert listing["tags"] == ["Products"]
        assert (
            next(p for p in listing["parameters"] if p["name"] == "price__gte")["schema"]["type"]
            == "integer"
        )
        assert spec["/items"]["post"]["requestBody"]["content"]["application/json"]["schema"][
            "$ref"
        ].endswith("ProductIn")
        for method in ("patch", "put"):
            assert [p["name"] for p in spec["/items/{id}"][method]["parameters"]] == ["id"]
        assert spec["/items/{id}"]["delete"]["responses"]["200"]["content"]["application/json"][
            "schema"
        ]["$ref"].endswith("OperationStatus")


def test_registration_limits(store):
    Items, _, _ = store
    view = Items(allowed_methods=["LIST"])
    view.register()
    view.register()
    assert len(view.routes) == 1
    assert view.routes[0].path == "/items"
    with pytest.raises(ValueError):
        view.register(methods=["DELETE"])
    empty = Items(allowed_methods=[])
    empty.register()
    assert not empty.routes


def test_cursor_ties_and_validation(store):
    Items, app, _ = store

    class Cursor(Items):
        pagination = "cursor"
        page_size = 2
        max_page_size = 3
        ordering = ["-price"]
        ordering_fields = ["price"]

    mount(app, Cursor)
    with TestClient(app) as c:
        first = c.get("/items").json()
        assert [x["id"] for x in first["items"]] == [4, 2]
        token = first["next_cursor"]
        second = c.get("/items", params={"cursor": token}).json()
        assert [x["id"] for x in second["items"]] == [3, 1]
        assert second["next_cursor"] is None
        for params in (
            {"cursor": "bad"},
            {"offset": 1},
            {"limit": 4},
            {"limit": 0},
            {"cursor": token, "ordering": "price"},
        ):
            assert c.get("/items", params=params).status_code == 422
        params = app.openapi()["paths"]["/items"]["get"]["parameters"]
        assert "offset" not in {p["name"] for p in params}
        assert "cursor" in {p["name"] for p in params}


def test_actions_hooks_and_detail_checks(store):
    Items, app, _ = store
    calls = []

    class BlockOne(BasePermission):
        def has_object_permission(self, request, view, action, obj):
            return obj.id != 1

    class Update(BaseModel):
        price: int

    class Custom(Items):
        permission_classes = [BlockOne]
        patch_model = Update

        def before_create(self, data, request):
            return {**data, "name": data["name"].upper()}

        def after_create(self, instance, request):
            calls.append(instance.name)

        def before_update(self, instance, data, request):
            return {**data, "price": data["price"] + 1}

        def after_update(self, instance, request):
            calls.append(instance.price)

        def before_delete(self, instance, request):
            calls.append(instance.id)

        def after_delete(self, instance, request):
            calls.append(instance.name)

        @action(detail=False)
        def popular(self):
            return ["ok"]

        @action(detail=True, methods=["POST"])
        async def preview(self, id: int, request: Request):
            return request.state.viewset_object.name

    mount(app, Custom)
    with TestClient(app) as c:
        assert c.get("/items/popular").json() == ["ok"]
        assert c.post("/items/1/preview").status_code == 403
        assert c.post("/items/2/preview").json() == "0012"
        assert c.post("/items", json={"name": "abc", "price": 1}).status_code == 200
        assert c.patch("/items/1", json={"price": 5}).status_code == 403
        assert c.patch("/items/2", json={}).status_code == 422
        assert c.patch("/items/2", json={"price": 5}).json()["price"] == 6
        assert c.delete("/items/2").status_code == 200
        assert calls == ["ABC", 6, 2, "0012"]


def test_typed_values():
    class State(str, Enum):
        READY = "ready"

    class Fields(BaseModel):
        key: UUID
        amount: Decimal
        start: date
        state: State

    params = {
        "key": "58aa77bd-4cdf-4fd8-858f-be212e151f79",
        "amount": "5.20",
        "start": "2025-01-02",
        "state": "ready",
    }
    parsed = parse_filters(params, list(params), field_adapters(Fields, params))
    assert {k: v[1] for k, v in parsed.items()} == dict(Fields(**params))


def test_peewee_relations_and_cursor(tmp_path):
    pw = pytest.importorskip("peewee")
    from fastapi_viewsets.orm.peewee_adapter import PeeweeAdapter

    calls = []

    class Database(pw.SqliteDatabase):
        def execute_sql(self, sql, *args, **kwargs):
            calls.append(sql)
            return super().execute_sql(sql, *args, **kwargs)

    db = Database(str(tmp_path / "pw.db"))
    adapter = PeeweeAdapter("sqlite:///:memory:", database=db)

    class Brand(pw.Model):
        title = pw.CharField()

        class Meta:
            database = db

    class Product(pw.Model):
        brand = pw.ForeignKeyField(Brand, null=True, backref="products")
        name = pw.CharField()
        price = pw.IntegerField()

        class Meta:
            database = db

    db.create_tables([Brand, Product])
    brand = Brand.create(title="ACME")
    Product.insert_many([dict(brand=brand.id, name=str(x), price=x) for x in range(100)]).execute()
    empty = Product.create(name="missing", price=101)
    view = BaseViewset(endpoint="/p", orm_adapter=adapter, model=Product, response_model=ProductOut)
    view.register(methods=["LIST", "GET"])
    app = FastAPI()
    app.include_router(view)
    with TestClient(app) as client:
        calls.clear()
        assert len(client.get("/p?limit=101").json()) == 101
        assert len(calls) == 1
        assert client.get(f"/p/{empty.id}").json()["brand"] is None
    calls.clear()
    rows = adapter.get_list_queryset(Brand, adapter.get_session, prefetch_related=["products"])
    assert len(rows[0].products) == 100
    assert len(calls) == 2
    assert [
        r.price
        for r in adapter.get_list_queryset(
            Product,
            adapter.get_session,
            ordering=["price"],
            filters={"price": [("gte", 3), ("lte", 7)]},
            cursor_values=[5],
        )
    ] == [6, 7]
    adapter.close()


def test_external_transaction_rolls_back(tmp_path):
    from sqlalchemy import select

    from fastapi_viewsets import transaction_sessions

    adapter = SQLAlchemyAdapter(f"sqlite:///{tmp_path}/tx.db")

    class Row(adapter.Base):
        __tablename__ = "rows"
        id = Column(Integer, primary_key=True)
        name = Column(String)

    adapter.Base.metadata.create_all(adapter.engine)
    with adapter.engine.connect() as conn:
        with pytest.raises(ValueError):
            transaction_sessions(conn)
        tx = conn.begin()
        factory = transaction_sessions(conn)
        row = adapter.create_element(Row, factory, {"name": "pending"})
        assert adapter.get_element_by_id(Row, factory, row.id).name == "pending"
        tx.rollback()
        assert conn.execute(select(Row)).first() is None
    adapter.close()


@pytest.mark.asyncio
async def test_tortoise_cursor_range_and_not_found(tmp_path):
    pytest.importorskip("tortoise")
    from fastapi import HTTPException

    from fastapi_viewsets.orm.tortoise_adapter import TortoiseAdapter
    from tests.tortoise_models import SimpleTortoiseModel as Row

    adapter = TortoiseAdapter(f"sqlite://{tmp_path}/range.db", ["tests.tortoise_models"])
    await adapter.initialize(generate_schemas=True)
    try:
        for i in range(6):
            await Row.create(name=f"Test{i}", value=i)
        result = await adapter.get_list_queryset_async(
            Row,
            adapter.get_async_session,
            filters={"value": [("gte", 1), ("lte", 4)]},
            ordering=["-value", "id"],
            cursor_values=[3, 4],
        )
        assert [x.value for x in result] == [2, 1]
        with pytest.raises(HTTPException) as error:
            await adapter.get_element_by_id_async(Row, adapter.get_async_session, 999)
        assert error.value.status_code == 404
    finally:
        await adapter.close()
