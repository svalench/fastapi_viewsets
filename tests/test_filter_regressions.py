"""HTTP regressions for boolean ordering, typed OpenAPI filters and Peewee."""

from enum import Enum
from typing import Optional

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Boolean, Column, Integer, String

from fastapi_viewsets import AsyncBaseViewset, BaseViewset, adapter_lifespan
from fastapi_viewsets.orm import PeeweeAdapter, SQLAlchemyAdapter


class Status(str, Enum):
    OPEN = "open"
    CLOSED = "closed"


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    active: bool
    status: Optional[Status]


@pytest.fixture(params=[BaseViewset, AsyncBaseViewset], ids=["sync", "async"])
def sql_client(tmp_path, request):
    adapter = SQLAlchemyAdapter(f"sqlite:///{tmp_path}/items.sqlite")

    class Item(adapter.Base):
        __tablename__ = "items"
        id = Column(Integer, primary_key=True)
        name = Column(String, nullable=False)
        active = Column(Boolean, nullable=False)
        status = Column(String)

    adapter.Base.metadata.create_all(adapter.engine)
    with adapter.get_session() as db:
        for i in range(1, 7):
            db.add(Item(id=i, name=f"row-{i}", active=bool(i % 2), status="open"))
        db.commit()

    class Items(request.param):
        endpoint = "/items"
        model = Item
        orm_adapter = adapter
        response_model = ItemOut
        pagination = "cursor"
        page_size = 2
        filter_fields = ["active", "status", "id"]
        ordering_fields = ["active", "id"]

    items = Items()
    items.register(methods=["LIST"])
    app = FastAPI(lifespan=adapter_lifespan(adapter))
    app.include_router(items)
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


def _read_pages(client, **params):
    result = []
    for _ in range(7):
        response = client.get("/items", params=params)
        assert response.status_code == 200, (params, response.status_code, response.text)
        page = response.json()
        result.extend(row["id"] for row in page["items"])
        if page["next_cursor"] is None:
            return result
        params["cursor"] = page["next_cursor"]
    pytest.fail("The cursor did not terminate")


def test_integer_order_and_range(sql_client):
    assert _read_pages(sql_client, ordering="-id", id__gte=2, id__lte=5) == [5, 4, 3, 2]


def test_boolean_equality(sql_client):
    assert _read_pages(sql_client, active="false") == [2, 4, 6]


@pytest.mark.parametrize("size", [1, 2, 3, 5, 6, 10])
@pytest.mark.parametrize(
    ("direction", "expected"),
    [
        ("active", [2, 4, 6, 1, 3, 5]),
        ("-active", [1, 3, 5, 2, 4, 6]),
        ("active,-id", [6, 4, 2, 5, 3, 1]),
        ("-active,-id", [5, 3, 1, 6, 4, 2]),
    ],
)
def test_boolean_cursor(sql_client, direction, size, expected):
    assert _read_pages(sql_client, ordering=direction, limit=size) == expected


def test_boolean_cursor_with_filters(sql_client):
    ids = _read_pages(sql_client, ordering="-active,id", limit=1, id__gte=2, id__lt=6)
    assert ids == [3, 5, 2, 4]
    assert sql_client.get("/items?active__gte=unknown").status_code == 422
    assert sql_client.get("/items?ordering=active&limit=0").status_code == 422


@pytest.mark.parametrize(
    ("op", "value", "expected"),
    [
        ("gt", "false", [1, 3, 5]),
        ("gte", "true", [1, 3, 5]),
        ("lt", "true", [2, 4, 6]),
        ("lte", "false", [2, 4, 6]),
        ("gt", "true", []),
        ("lt", "false", []),
        ("gte", "false", [1, 2, 3, 4, 5, 6]),
        ("lte", "true", [1, 2, 3, 4, 5, 6]),
    ],
)
def test_boolean_range(sql_client, op, value, expected):
    response = sql_client.get("/items", params={f"active__{op}": value, "limit": 10})
    assert response.status_code == 200, response.text
    assert [row["id"] for row in response.json()["items"]] == expected


def _local_refs(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str) and value.startswith("#/"):
                yield value
            else:
                yield from _local_refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _local_refs(item)


def test_nullable_enum_filter_openapi(sql_client):
    spec = sql_client.get("/openapi.json").json()
    params = spec["paths"]["/items"]["get"]["parameters"]
    status = next(item for item in params if item["name"] == "status")
    assert {"open", "closed"} == set(
        next(choice["enum"] for choice in status["schema"]["anyOf"] if "enum" in choice)
    )
    assert _read_pages(sql_client, status="open") == [1, 2, 3, 4, 5, 6]
    assert sql_client.get("/items?status=unknown").status_code == 422
    for ref in _local_refs(spec):
        node = spec
        for part in ref[2:].split("/"):
            part = part.replace("~1", "/").replace("~0", "~")
            assert part in node, f"Unresolved reference in the status filter: {ref}"
            node = node[part]


def test_peewee_contains_without_search(tmp_path):
    pw = pytest.importorskip("peewee")

    db = pw.SqliteDatabase(str(tmp_path / "products.sqlite"))
    adapter = PeeweeAdapter("sqlite:///:memory:", database=db)

    class Product(pw.Model):
        name = pw.CharField()

        class Meta:
            database = db

    class ProductOut(BaseModel):
        model_config = ConfigDict(from_attributes=True)
        id: int
        name: str

        class ListConfig:
            search_fields = ["name"]
            filters = ["name"]

    with db.connection_context():
        db.create_tables([Product])
        Product.insert_many([{"name": "Product"}, {"name": "Tea"}]).execute()

    view = BaseViewset(
        endpoint="/products",
        model=Product,
        orm_adapter=adapter,
        db_session=adapter.get_session,
        response_model=ProductOut,
    )
    view.register(methods=["LIST"])
    app = FastAPI()
    app.include_router(view)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/products", params={"search": "pro"}).status_code == 200
        response = client.get("/products", params={"name__contains": "pro"})
        assert response.status_code == 200, (response.status_code, response.text)
        assert [row["name"] for row in response.json()] == ["Product"]
        combined = client.get("/products", params={"search": "Tea", "name__contains": "pro"})
        assert combined.status_code == 200
        assert combined.json() == []
