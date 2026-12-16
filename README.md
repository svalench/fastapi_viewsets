# fastapi-viewsets

Django REST Framework-style ViewSets for FastAPI — auto-generate CRUD endpoints from SQLAlchemy, Tortoise ORM, or Peewee models in minutes.

[![PyPI version](https://badge.fury.io/py/fastapi-viewsets.svg)](https://pypi.org/project/fastapi-viewsets/)
[![Python versions](https://img.shields.io/pypi/pyversions/fastapi-viewsets.svg)](https://pypi.org/project/fastapi-viewsets/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/svalench/fastapi_viewsets/blob/master/LICENSE)
[![CI](https://github.com/svalench/fastapi_viewsets/actions/workflows/test.yml/badge.svg?branch=master)](https://github.com/svalench/fastapi_viewsets/actions/workflows/test.yml)
[![codecov](https://codecov.io/gh/svalench/fastapi_viewsets/graph/badge.svg)](https://codecov.io/gh/svalench/fastapi_viewsets)
[![Downloads/month](https://static.pepy.tech/badge/fastapi-viewsets/month)](https://pepy.tech/project/fastapi-viewsets)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/svalench/fastapi_viewsets/pulls)
[![Docs](https://img.shields.io/badge/docs-svalench.github.io-blue.svg)](https://svalench.github.io/fastapi_viewsets/)

**Documentation:** [https://svalench.github.io/fastapi_viewsets/](https://svalench.github.io/fastapi_viewsets/)

## What's new in 2.0

[Version 2.0.1](https://github.com/svalench/fastapi_viewsets/releases/tag/v2.0.1) fixes standalone Peewee substring filters, boolean comparisons and cursor ordering in SQLAlchemy, and nullable enum parameters in OpenAPI.

Define different schemas for writes and reads. Add collection or detail routes with `@action`. Use typed ranges and switch individual lists to cursor pagination. Existing constructor-based viewsets keep their offset pagination by default.

[Upgrade from 1.8](https://svalench.github.io/fastapi_viewsets/migration/) · [Runnable product API](https://svalench.github.io/fastapi_viewsets/declarative/) · [Benchmark and transaction guide](https://svalench.github.io/fastapi_viewsets/performance/)

```python
from fastapi_viewsets import BaseViewset, ViewSetRouter, action


class Products(BaseViewset):
    endpoint = "/products"
    model = Product
    orm_adapter = db
    response_model = ProductRead
    create_model = update_model = ProductWrite
    list_model = ProductSummary
    pagination = "cursor"
    ordering = ["id"]

    @action(detail=False)
    def currency(self):
        return {"currency": "EUR", "unit": "cent"}


router = ViewSetRouter()
router.register(Products)
app.include_router(router)
```

The [full example](https://svalench.github.io/fastapi_viewsets/declarative/) defines the models, database and FastAPI application.

## Why fastapi-viewsets

- **DRF-style ergonomics** on top of FastAPI routers and dependency injection.
- **Less boilerplate** — register LIST, GET, POST, PUT, PATCH, and DELETE from one class.
- **ORM-agnostic core** — pluggable adapters for SQLAlchemy (sync/async), Tortoise ORM, and Peewee (`ORM_TYPE` / optional extras).
- **Typed, Pydantic-first responses** with OpenAPI tags and schemas generated from your `response_model`.
- **Declarative eager loading** (`select_related` / `prefetch_related`) via an inner `RelatedConfig` class on Pydantic schemas — eliminates N+1 without touching the viewset.
- **Built-in list pagination** (`limit` / `offset`), **server-side search**, **declarative ordering** and **advanced filters** (`eq`, `ne`, `gt`, `gte`, `lt`, `lte`, `contains`, `in`) driven by an inner `ListConfig` class on Pydantic schemas, plus optional OAuth2 on selected operations.

## Feature matrix

| Feature | SQLAlchemy (sync) | SQLAlchemy (async) | Tortoise ORM | Peewee |
| --- | --- | --- | --- | --- |
| `BaseViewset` / `AsyncBaseViewset` CRUD | Supported | Supported (`AsyncBaseViewset`) | Supported via adapter + async session | Supported via adapter |
| `limit` / `offset` on LIST | Supported | Supported | Supported | Supported |
| OAuth2 on selected methods (`register`) | Supported | Supported | Supported | Supported |
| Declarative eager loading (`select_related` / `prefetch_related`) | Supported | Supported | Supported (`prefetch_related`) | Supported (joins and backrefs) |
| `search` query on LIST (server-side) | Supported | Supported | Supported | Supported |
| Declarative ordering / advanced filters | Supported | Supported | Supported | Supported |

## Installation

```bash
pip install fastapi-viewsets
```

The base install is ORM-agnostic: it pulls in only FastAPI, Pydantic and
python-dotenv. Pick your ORM via an extra (see `pyproject.toml`):

```bash
pip install "fastapi-viewsets[sqlalchemy]"   # SQLAlchemy 2.x, incl. asyncio support (greenlet)
pip install "fastapi-viewsets[tortoise]"
pip install "fastapi-viewsets[peewee]"
pip install "fastapi-viewsets[test]"   # pytest, httpx, coverage, etc.
```

For a local SQLite app, start with the
[sync quickstart](#quickstart-sqlalchemy-sync); no separate database driver is needed.
To execute the quickstart's `python main.py` (or serve any app) you also
need an ASGI server, e.g. `pip install uvicorn`.

For async SQLAlchemy you still need a driver such as `aiosqlite`, `asyncpg`, or `aiomysql` alongside your database URL.

## Security and Python support

Python 3.9 remains functionally tested for compatibility, but cannot resolve a
fully patched dependency stack. As of the October 2026 audit, its available
AnyIO, Starlette and python-dotenv versions have published security advisories;
the fixed upstream releases require Python 3.10 or newer. The Python 3.9 test
stack also contains an affected pytest version. Applicability depends on which
upstream APIs the application uses, and passing tests does not remove these risks.

For security-sensitive deployments, use Python 3.11 or newer and current
dependencies. Upgrade dependencies in a clean environment and rerun your
application's tests; retaining old dependency pins can retain known vulnerabilities.

## Database connection examples

`fastapi-viewsets` doesn't bundle DB drivers — you pick them per stack.
The table below maps each ORM to the install command, the driver(s)
you need, and the URL shape for **PostgreSQL**, **MySQL**, and
**Microsoft SQL Server**.

| ORM | PostgreSQL | MySQL | MSSQL |
| --- | --- | --- | --- |
| **SQLAlchemy (sync)** | `psycopg[binary]` or `psycopg2-binary` | `pymysql` or `mysqlclient` | `pyodbc` + ODBC Driver 17/18 |
| **SQLAlchemy (async)** | `asyncpg` | `aiomysql` or `asyncmy` | `aioodbc` + ODBC Driver 17/18 |
| **Tortoise ORM** | `asyncpg` (included in `[tortoise]` extra) | `aiomysql` (install separately) | Not supported by Tortoise |
| **Peewee** | `psycopg2-binary` | `pymysql` or `mysqlclient` | Not supported by this adapter |

> The `SQLAlchemyAdapter` auto-converts a sync URL to its async
> counterpart (`postgresql://` → `postgresql+asyncpg://`,
> `mysql://` → `mysql+aiomysql://`, `sqlite:///` →
> `sqlite+aiosqlite:///`). For MSSQL you have to set the async URL
> explicitly via `SQLALCHEMY_ASYNC_DATABASE_URL`. If the matching async
> driver is not installed, `SQLAlchemyAdapter` falls back to sync-only
> mode and `get_async_session()` raises a helpful `RuntimeError`
> (since v1.2.1).

The library reads database configuration from environment variables
(loaded via `python-dotenv` from `.env`). Pick the ORM with `ORM_TYPE`,
then set the URL with `<ORM>_DATABASE_URL` (or the generic
`DATABASE_URL`).

### SQLAlchemy (sync and async)

```bash
# PostgreSQL
pip install "fastapi-viewsets[sqlalchemy]" "psycopg[binary]" asyncpg

# MySQL
pip install "fastapi-viewsets[sqlalchemy]" pymysql aiomysql

# MSSQL (needs Microsoft ODBC Driver 17 or 18 on the host)
pip install "fastapi-viewsets[sqlalchemy]" pyodbc aioodbc
```

Example `.env` (one block at a time):

```dotenv
# --- PostgreSQL ---
ORM_TYPE=sqlalchemy
SQLALCHEMY_DATABASE_URL=postgresql+psycopg://user:pass@db.example.com:5432/app
# Optional explicit async URL; otherwise auto-derived to postgresql+asyncpg://
SQLALCHEMY_ASYNC_DATABASE_URL=postgresql+asyncpg://user:pass@db.example.com:5432/app

# --- MySQL ---
ORM_TYPE=sqlalchemy
SQLALCHEMY_DATABASE_URL=mysql+pymysql://user:pass@db.example.com:3306/app?charset=utf8mb4
SQLALCHEMY_ASYNC_DATABASE_URL=mysql+aiomysql://user:pass@db.example.com:3306/app?charset=utf8mb4

# --- MSSQL ---
ORM_TYPE=sqlalchemy
# URL-encode the ODBC driver name ("+" instead of spaces).
SQLALCHEMY_DATABASE_URL=mssql+pyodbc://user:pass@db.example.com:1433/app?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no
SQLALCHEMY_ASYNC_DATABASE_URL=mssql+aioodbc://user:pass@db.example.com:1433/app?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no
```

Use `BaseViewset` for sync code or `AsyncBaseViewset` for async code
(see the [Async quickstart](#async-quickstart-sqlalchemy-2x--pydantic-v2)
below).

### Tortoise ORM

Tortoise is async-only. The adapter takes a database URL plus a list
of model modules to register on startup.

```bash
# PostgreSQL
pip install "fastapi-viewsets[tortoise]"          # pulls in asyncpg

# MySQL
pip install "fastapi-viewsets[tortoise]" aiomysql
```

```dotenv
# --- PostgreSQL ---
ORM_TYPE=tortoise
TORTOISE_DATABASE_URL=postgres://user:pass@db.example.com:5432/app
TORTOISE_MODELS=["app.models"]
TORTOISE_APP_LABEL=models

# --- MySQL ---
ORM_TYPE=tortoise
TORTOISE_DATABASE_URL=mysql://user:pass@db.example.com:3306/app
TORTOISE_MODELS=["app.models"]
TORTOISE_APP_LABEL=models
```

```python
from contextlib import asynccontextmanager

from fastapi import FastAPI

from fastapi_viewsets import AsyncBaseViewset
from fastapi_viewsets.orm.factory import ORMFactory

app = FastAPI()
adapter = ORMFactory.get_default_adapter()  # built from the env vars above


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the Tortoise connection pool at startup.

    The adapter also initialises Tortoise lazily on the first DB call;
    calling ``initialize()`` here gives you control over schema creation
    and avoids a cold-start penalty on the first request.
    """
    await adapter.initialize(generate_schemas=True)
    yield
    await adapter.close()

app = FastAPI(lifespan=lifespan)


# Define your Tortoise models in app/models.py and pass them to AsyncBaseViewset.
# from app.models import Item
# from app.schemas import ItemSchema
# items = AsyncBaseViewset(
#     endpoint="/items",
#     model=Item,
#     response_model=ItemSchema,
#     db_session=adapter.get_async_session,
#     orm_adapter=adapter,
#     tags=["items"],
# )
# items.register(methods=["LIST", "GET", "POST", "PATCH", "DELETE"])
# app.include_router(items)
```

> **Note:** `generate_schemas=True` is convenient for development. In
> production, use [Aerich](https://github.com/tortoise/aerich) or another
> migration tool instead of auto-generating schemas at startup.
>
> **MSSQL is not supported by Tortoise ORM.** Use SQLAlchemy with
> `aioodbc` for SQL Server.

### Peewee

Peewee is sync-only. The adapter parses the URL and instantiates the
right `Database` class.

```bash
# PostgreSQL
pip install "fastapi-viewsets[peewee]" psycopg2-binary

# MySQL
pip install "fastapi-viewsets[peewee]" pymysql
```

```dotenv
# --- PostgreSQL ---
ORM_TYPE=peewee
PEEWEE_DATABASE_URL=postgresql://user:pass@db.example.com:5432/app

# --- MySQL ---
ORM_TYPE=peewee
PEEWEE_DATABASE_URL=mysql://user:pass@db.example.com:3306/app
```

```python
from fastapi import FastAPI

from fastapi_viewsets import BaseViewset
from fastapi_viewsets.orm.factory import ORMFactory

app = FastAPI()
adapter = ORMFactory.get_default_adapter()  # built from the env vars above

# from app.models import Item            # peewee.Model subclass
# from app.schemas import ItemSchema     # Pydantic v2 schema
# items = BaseViewset(
#     endpoint="/items",
#     model=Item,
#     response_model=ItemSchema,
#     db_session=adapter.get_session,
#     orm_adapter=adapter,
#     tags=["items"],
# )
# items.register(methods=["LIST", "GET", "POST", "PATCH", "DELETE"])
# app.include_router(items)
```

> **MSSQL is not supported by this Peewee adapter** (the URL parser
> only handles `sqlite:///`, `postgresql://`, `postgres://`,
> `mysql://`). For SQL Server, use SQLAlchemy.

### Building the adapter from code (no env vars)

When you don't want to rely on environment variables, instantiate the
adapter directly and pass it to the viewset via `orm_adapter=`:

```python
from fastapi_viewsets.orm.factory import ORMFactory

adapter = ORMFactory.create_adapter(
    "sqlalchemy",
    {
        "database_url": "postgresql+psycopg://user:pass@db.example.com:5432/app",
        "async_database_url": "postgresql+asyncpg://user:pass@db.example.com:5432/app",
    },
)
```

## Quickstart (SQLAlchemy, sync)

Save as `main.py` in an empty folder and run `python main.py` or `uvicorn main:app --reload`.

```python
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Column, Integer, String
from typing import Optional

from fastapi_viewsets import BaseViewset
from fastapi_viewsets.db_conf import Base, engine, get_session

app = FastAPI()


class Item(Base):
    """Example SQLAlchemy model."""

    __tablename__ = "items"
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)


class ItemSchema(BaseModel):
    """Pydantic model for request and response bodies."""

    model_config = ConfigDict(from_attributes=True)
    id: Optional[int] = None
    name: str


Base.metadata.create_all(bind=engine)
items = BaseViewset(endpoint="/items", model=Item, response_model=ItemSchema, db_session=get_session, tags=["items"])
items.register(methods=["LIST", "GET", "POST", "PATCH", "DELETE"])
app.include_router(items)

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
```

`GET /items` returns `200` with a JSON list (possibly empty). Use `POST /items` with `{"name": "apple"}` to create rows.

## Eager loading (`select_related` / `prefetch_related`)

If your Pydantic schema includes nested models (e.g. `author: UserSchema`), SQLAlchemy will normally emit extra queries for every row (the classic **N+1** problem). You can fix this declaratively by adding an inner `RelatedConfig` class to the schema:

```python
from pydantic import BaseModel, ConfigDict


class AuthorSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class PostSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    author: AuthorSchema          # nested model → signals the need for a join

    class RelatedConfig:
        select_related = ["author"]   # FK / many-to-one  → one JOIN query
        prefetch_related = ["tags"]   # collections / M2M → separate SELECT IN
```

When `PostSchema` is passed as `response_model` to a viewset, `LIST` and `GET` automatically apply the correct eager-loading strategy:

```python
posts = AsyncBaseViewset(
    endpoint="/posts",
    model=Post,
    response_model=PostSchema,
    db_session=get_async_session,
)
```

- `select_related` — `joinedload` in SQLAlchemy (single query, FK side).  
- `prefetch_related` — `selectinload` in SQLAlchemy (two queries, collection side, no Cartesian product).  
- Tortoise ORM uses its native `prefetch_related()` for both lists.  
- Peewee selects joined models, preserves nullable foreign keys and prefetches backrefs.

You can also override the config per-call when using the low-level utilities directly:

```python
from fastapi_viewsets.async_utils import get_list_queryset

posts = await get_list_queryset(
    Post,
    db_session=get_async_session,
    response_model=PostSchema,
    select_related=["author"],
    prefetch_related=["tags", "comments"],
)
```

> **Backward compatibility:** all new parameters default to `None`. Existing code and tests continue to work unchanged.

## Async quickstart (SQLAlchemy 2.x + Pydantic v2)

`AsyncBaseViewset` mirrors `BaseViewset` but every CRUD handler is
`async`, backed by an async SQLAlchemy `AsyncSession`. Install an async
driver alongside the package:

```bash
pip install "fastapi-viewsets[sqlalchemy]" aiosqlite
```

Point `SQLALCHEMY_DATABASE_URL` (or `SQLALCHEMY_ASYNC_DATABASE_URL`) at
an async-capable URL and use the lazy helpers from `db_conf`. The
package auto-converts `sqlite://` to `sqlite+aiosqlite://`,
`postgresql://` to `postgresql+asyncpg://`, etc.

Save the following as `main.py` in an empty folder, then run
`uvicorn main:app --reload`. Open `http://127.0.0.1:8000/docs` to try the API.

```python
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Column, Integer, String
from typing import Optional

from fastapi_viewsets import AsyncBaseViewset
from fastapi_viewsets.db_conf import (
    Base,
    async_engine,
    get_async_session,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create tables once on startup using the async engine."""
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(lifespan=lifespan)


class Item(Base):
    """Async-friendly SQLAlchemy model."""

    __tablename__ = "items_async"
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)


class ItemSchema(BaseModel):
    """Pydantic v2 schema reused as request and response model."""

    model_config = ConfigDict(from_attributes=True)
    id: Optional[int] = None
    name: str


items = AsyncBaseViewset(
    endpoint="/items",
    model=Item,
    response_model=ItemSchema,
    db_session=get_async_session,
    tags=["items"],
)
items.register(methods=["LIST", "GET", "POST", "PATCH", "DELETE"])
app.include_router(items)
```

Notes:

- Pydantic v2 is required (`pydantic>=2.5`). Use
  `model_config = ConfigDict(from_attributes=True)` instead of the v1
  `class Config: orm_mode = True`.
- `PATCH` uses `model_dump(exclude_unset=True)` internally, so unset
  fields are no longer overwritten with defaults. Since v1.5.2 the PATCH
  body is validated against an auto-generated all-optional variant of
  your update schema by default, so partial bodies pass validation even when the
  schema has required fields, and an explicit JSON `null` clears a
  nullable column.
- `PUT` replaces exactly the fields present in the payload; model
  columns outside the update schema are left untouched.
- `POST` never sends an explicit `NULL` primary key to the database —
  `id: Optional[int] = None` in the schema is safe on every adapter.
- Integrity violations (e.g. duplicate unique values) return
  `409 Conflict` with a sanitized message; raw SQL and driver internals
  are never exposed in the response body.
- If the async driver (`aiosqlite` / `asyncpg` / `aiomysql`) is not
  installed, sync usage still works — only `get_async_session()` raises
  a helpful `RuntimeError`. The `sqlalchemy` extra installs
  `SQLAlchemy[asyncio]`, which already includes `greenlet` for async
  sessions.

## Overriding `list` and `create_element` (custom LIST and POST)

Every CRUD handler is a regular method, so subclassing the viewset is
the canonical way to add filtering, ordering, validation, conflict
handling, and so on. The example below subclasses `AsyncBaseViewset`
and overrides both `list` (case-insensitive search + simple ordering)
and `create_element` (input normalization + custom conflict message).

> Since v1.5.2 the adapters themselves map `IntegrityError` to
> `409 Conflict`; override `create_element` only when you need a custom
> error payload or extra normalization.

```python
from typing import List, Optional

from fastapi import Body, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Column, DateTime, Integer, String, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi_viewsets import AsyncBaseViewset
from fastapi_viewsets.db_conf import Base, get_async_session


class Item(Base):
    """Item model with timestamps and a unique name."""

    __tablename__ = "items_custom"
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False, unique=True, index=True)
    description = Column(String(1024), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ItemSchema(BaseModel):
    """Single Pydantic v2 schema reused as request and response model.

    Server-controlled fields (``id``, ``created_at``) are optional so
    the same schema can be used for POST/PATCH bodies and responses
    — ``register()`` patches the body annotation to ``response_model``.
    """

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)
    id: Optional[int] = None
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=1024)
    created_at: Optional[object] = None  # datetime in real code


class ItemsViewSet(AsyncBaseViewset):
    """Custom async viewset that overrides LIST and POST."""

    async def list(  # type: ignore[override]
        self,
        limit: int = 20,
        offset: int = 0,
        search: Optional[str] = None,
        order_by: str = "-created_at",
        token: Optional[str] = None,
    ) -> List[ItemSchema]:
        """Custom LIST: case-insensitive search + whitelist ordering.

        Query: ``GET /items?search=foo&order_by=-name&limit=10``.
        """
        session: AsyncSession = self.db_session()
        try:
            stmt = select(self.model)
            if search:
                stmt = stmt.where(self.model.name.ilike(f"%{search}%"))

            # "-name" → desc, "name" → asc; whitelist allowed columns.
            field, desc = (order_by[1:], True) if order_by.startswith("-") else (order_by, False)
            column = {"name": self.model.name, "created_at": self.model.created_at}.get(field)
            if column is None:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unsupported order_by")
            stmt = stmt.order_by(column.desc() if desc else column.asc())
            stmt = stmt.offset(offset).limit(limit)

            rows = (await session.execute(stmt)).scalars().all()
            return [ItemSchema.model_validate(row) for row in rows]
        finally:
            await session.close()

    async def create_element(  # type: ignore[override]
        self,
        item: ItemSchema = Body(...),
        token: Optional[str] = None,
    ) -> ItemSchema:
        """Custom POST: normalize, persist, map IntegrityError to 409."""
        # Pydantic v2 dump; ``str_strip_whitespace`` already trimmed strings.
        payload = item.model_dump(exclude_unset=True, exclude={"id", "created_at"})

        session: AsyncSession = self.db_session()
        try:
            obj = self.model(**payload)
            session.add(obj)
            try:
                await session.commit()
            except IntegrityError as exc:
                await session.rollback()
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    f"Item '{payload.get('name')}' already exists",
                ) from exc
            await session.refresh(obj)
            return ItemSchema.model_validate(obj)
        finally:
            await session.close()


items = ItemsViewSet(
    endpoint="/items",
    model=Item,
    response_model=ItemSchema,
    db_session=get_async_session,
    tags=["items"],
)
items.register(methods=["LIST", "GET", "POST", "PATCH", "DELETE"])
```

Key points when overriding:

- **Keep the method names and the `item` body parameter.** `register()`
  introspects `list`, `get_element`, `create_element`,
  `update_element`, `delete_element`. It also rewrites the
  `item` annotation to the selected create, update or patch schema.
  Each operation can use its own input contract.
- **Adding new query parameters is fine** (`search`, `order_by`,
  filters, etc.); FastAPI picks them up automatically.
- **Manage your own session lifecycle** in overrides (`try/finally` +
  `await session.close()`) or use a FastAPI dependency with `yield`.
- For sync apps, the same pattern applies to `BaseViewset` — just drop
  the `async`/`await` and use `Session` instead of `AsyncSession`.

## Authentication example

`register()` accepts an authentication dependency plus a list of logical operations (`POST`, `PUT`, …).
`OAuth2PasswordBearer` alone only extracts a bearer token and rejects a missing header;
it does not verify signatures, expiration, users or permissions. The example below
illustrates header extraction only. In production, pass a dependency that validates
the token and rejects unauthorized callers, or enforce authentication and object-level
authorization in your own handlers. Never treat an arbitrary bearer string as proof
of identity.

```python
from fastapi import FastAPI
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Column, Integer, String
from typing import Optional
from fastapi_viewsets import BaseViewset
from fastapi_viewsets.db_conf import Base, engine, get_session

app = FastAPI()
oauth2 = OAuth2PasswordBearer(tokenUrl="/token")

class Item(Base):
    """SQLAlchemy model for OAuth2-protected writes."""

    __tablename__ = "items_oauth"
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)


class ItemSchema(BaseModel):
    """Pydantic schema for Item payloads and responses."""

    model_config = ConfigDict(from_attributes=True)
    id: Optional[int] = None
    name: str


Base.metadata.create_all(bind=engine)
router = BaseViewset(endpoint="/items", model=Item, response_model=ItemSchema, db_session=get_session, tags=["items"])
router.register(methods=["LIST", "GET", "POST", "PATCH", "DELETE"], oauth_protect=oauth2, protected_methods=["POST", "PATCH", "DELETE"])
app.include_router(router)
```

## Permissions (v1.8.0)

Authentication (`oauth_protect` or `auth_dependency`) answers whether the caller is logged in. Optional `permission_classes` add object-level rules without overriding every CRUD handler:

```python
from fastapi_viewsets import IsAuthenticated, IsOwner, init_permissions

init_permissions(user_model=User)

class NotesViewset(BaseViewset):
    permission_classes = [IsAuthenticated, IsOwner]
    owner_field = "user_id"  # or rely on a single User FK auto-detect

notes.register(methods=["LIST", "GET", "POST", "PATCH", "DELETE"], auth_dependency=current_user)
```

Another user's row id returns **404**; missing login returns **403**. Details: [docs/permissions.md](docs/permissions.md).

## Pagination, filtering, ordering

**Pagination** — `BaseViewset.list` maps `limit` and `offset` to query parameters on the LIST route. Defaults are `limit=10`, `offset=0`; negative values are rejected with `422`, and `limit` is capped at `10000`.

```python
from fastapi_viewsets import BaseViewset

def pagination_hint() -> str:
    """Document LIST pagination after `register()` (e.g. GET /items?limit=10&offset=20)."""
    return "limit and offset are parsed by `BaseViewset.list`"
```

**Search, ordering and filters** — declare a `ListConfig` inner class on the response schema and the LIST endpoint gains `?search=`, `?ordering=` and whitelisted `?<field>` / `?<field>__<op>` query parameters, applied server-side by every ORM adapter:

```python
from pydantic import BaseModel

class ItemSchema(BaseModel):
    id: int
    name: str
    status: str

    class ListConfig:
        search_fields = ["name"]
        ordering_fields = ["name", "id"]
        ordering = ["-id"]
        filters = ["status"]
```

`GET /items?search=foo&ordering=name&status=active` then works out of the box. Operators: `ne`, `gt`, `gte`, `lt`, `lte`, `contains`, `in` (e.g. `?status__in=active,pending`). Fields outside the whitelist are ignored; ordering by an unknown field returns `400`. Without a `ListConfig`, LIST behaves exactly as before.

## Permissions and custom routes

There is no `get_queryset` hook; scope queries by subclassing `BaseViewset` and overriding `list()`, `get_element()`, or related handlers. The class subclasses `APIRouter`, so attach extra endpoints with `add_api_route` **before** `register()` if paths must win over `/{id}`:

```python
from fastapi_viewsets import BaseViewset


class ItemsWithStats(BaseViewset):
    """Adds a custom read-only route alongside generated CRUD."""

    def __init__(self, *args, **kwargs):
        """Register static paths before CRUD routes."""
        super().__init__(*args, **kwargs)
        self.add_api_route(
            f"{self.endpoint}/stats",
            self.collection_stats,
            methods=["GET"],
            tags=self.tags or [],
            name="items_stats",
        )

    def collection_stats(self) -> dict[str, str]:
        """Return a minimal summary for monitoring or health checks."""
        return {"resource": self.endpoint.strip("/")}


# Instantiate with model, response_model, and db_session (see quickstart), then call register().
```

## What is new

### v1.7.0

Built-in nested resources for SQLAlchemy (sync/async), Tortoise and Peewee:

```python
from fastapi_viewsets import BaseViewset, NestedConfig

comments = BaseViewset(
    endpoint="/posts/{post_id}/comments", model=Comment,
    response_model=CommentSchema, db_session=get_session,
    nested=NestedConfig(parent_model=Post, foreign_key="post_id"),
)
comments.register()
```

The parent is resolved automatically. Child CRUD and restoration are restricted
to that parent; body/query values cannot change the binding. Overrides can access
the parent with `self.get_parent()` and customize permissions through
`resolve_parent(request)`. Existing viewsets remain unchanged without `nested`.

See the [nested resources guide](docs/nested-resources.md) for a full example,
aliases, soft-delete integration, and custom routes.

#### Soft delete and restore (included in v1.7.0)

Opt-in soft deletion with automatic filtering and restoration for SQLAlchemy
(sync/async), Tortoise and Peewee:

```python
from fastapi_viewsets import BaseViewset, SoftDeleteConfig

# Item must have a boolean is_deleted column, defaulting to False.
items = BaseViewset(
    endpoint="/items", model=Item, response_model=ItemSchema,
    db_session=get_session, soft_delete=SoftDeleteConfig(),
)
items.register()
```

`DELETE /items/{id}` marks the record deleted. LIST/GET hide deleted records,
and PUT/PATCH return 404 for them. `POST /items/{id}/restore` restores a deleted
record and inherits DELETE's OAuth2 protection. Timestamp markers are supported
with `SoftDeleteConfig(field="deleted_at", mode="timestamp")` and a nullable
datetime column. Existing viewsets keep physical deletion unless configured.

See the [soft-delete guide](docs/soft-delete.md) for migrations, permissions,
and database constraint behavior.

### v1.5.2

Bugfix release for the CRUD write paths (see
[RELEASE_1.5.2.md](https://github.com/svalench/fastapi_viewsets/blob/master/RELEASE_1.5.2.md)):

- **Multi-viewset apps fixed**: `register()` no longer leaks one viewset's
  body schema into other viewsets — every `POST`/`PUT`/`PATCH` endpoint
  now validates against its own `response_model`.
- **PATCH is truly partial**: the PATCH body is validated against an
  auto-generated all-optional variant of the response schema, and an
  explicit JSON `null` clears a nullable column.
- **PUT no longer nulls columns** that are absent from the Pydantic
  schema.
- **Integrity violations return `409 Conflict`** with a sanitized message
  instead of `400` with raw SQL/driver internals.
- **Create never passes an explicit `NULL` primary key** — fixes Tortoise
  `POST` and PostgreSQL inserts with `id: Optional[int] = None` schemas.
- **Pagination validated**: negative `limit`/`offset` rejected with `422`.
- **Filters advertised in OpenAPI**: whitelisted `ListConfig.filters`
  fields and their `__op` variants show up in Swagger UI.
- **Leaner dependencies**: the base install no longer requires SQLAlchemy
  or uvicorn; the `sqlalchemy` extra installs `SQLAlchemy[asyncio]`
  (includes `greenlet`).

Earlier releases: v1.5.0 (server-side `search`, declarative ordering and
filters — [RELEASE_1.5.0.md](https://github.com/svalench/fastapi_viewsets/blob/master/RELEASE_1.5.0.md)),
v1.4.0 ([RELEASE_1.4.0.md](https://github.com/svalench/fastapi_viewsets/blob/master/RELEASE_1.4.0.md)).

### v1.3.0

- **Declarative eager loading** via `RelatedConfig` inside Pydantic schemas.  
  Add `select_related = [...]` and/or `prefetch_related = [...]` to a schema's inner `RelatedConfig` class, and `BaseViewset` / `AsyncBaseViewset` automatically applies `joinedload` / `selectinload` (SQLAlchemy) or `prefetch_related` (Tortoise) on `LIST` and `GET` endpoints. This eliminates N+1 queries without duplicating configuration between schemas and viewsets.
- All adapter methods (`get_list_queryset`, `get_element_by_id`, and their async counterparts) accept optional `select_related` and `prefetch_related` arguments for explicit overrides.
- Full backward compatibility: new parameters default to `None`; existing code works unchanged.

### v1.2.0

- Pydantic v2 first: CRUD handlers use `model_dump(exclude_unset=...)`, fixing PATCH semantics that previously overwrote unset fields with defaults.
- Lazy `db_conf`: importing the package no longer creates SQLAlchemy engines unless they are needed, and works without async drivers installed.
- Single source of truth for sync→async URL conversion and the default adapter singleton.
- Internal `register()` deduplicated between sync and async viewsets via a shared mixin.
- PEP 621 `pyproject.toml`, `python_requires>=3.9`, FastAPI `>=0.110`, ruff/black/mypy preconfigured.

Previous release: [v1.1.0](https://github.com/svalench/fastapi_viewsets/blob/master/RELEASE_1.1.0.md) introduced multi-ORM support via adapters (SQLAlchemy default, optional Tortoise and Peewee), `ORMFactory` and environment-driven `ORM_TYPE` configuration.

Details: [RELEASE_NOTES.md](https://github.com/svalench/fastapi_viewsets/blob/master/RELEASE_NOTES.md), [RELEASE_1.2.0.md](https://github.com/svalench/fastapi_viewsets/blob/master/RELEASE_1.2.0.md), [RELEASE_1.1.0.md](https://github.com/svalench/fastapi_viewsets/blob/master/RELEASE_1.1.0.md).

## Roadmap (planned)

| Item | Target | Status |
| --- | --- | --- |
| Transaction helpers (`begin` / `atomic`) across adapters | future | Planned |
| Range filters on dates (`date__range`) and null checks (`field__isnull`) | future | Planned |
| Cross-relation search (searching through `select_related` fields) | future | Planned |

Released: server-side `search` (v1.5.0), declarative ordering and advanced filters (v1.5.0).

## Comparison with alternatives

| Approach | Developer experience | ORM support | Permissions | Filtering |
| --- | --- | --- | --- | --- |
| fastapi-viewsets | One `BaseViewset` registers CRUD routes | SQLAlchemy sync/async, Tortoise, Peewee via adapters | OAuth2 per logical method via `register` | `limit`/`offset`, `search`, `ordering` and operator filters via `ListConfig` |
| fastapi-crudrouter | CRUD-focused generators, less ViewSet-shaped | Primarily SQLAlchemy | Custom middleware/deps | Often extended manually |
| Hand-rolled FastAPI | Full control, most boilerplate | Any ORM you integrate | Fully custom | Fully custom |

## Testing

From the repository root (see `pytest.ini`):

```bash
python -m pip install -e ".[test,tortoise,peewee,lint,docs]"
pytest
```

Coverage is enforced with `--cov-fail-under=70` (HTML and XML reports are emitted for local inspection).

## Contributing

See [open issues](https://github.com/svalench/fastapi_viewsets/issues) to propose changes; pull requests are welcome.

## License

Distributed under the MIT License. See [LICENSE](https://github.com/svalench/fastapi_viewsets/blob/master/LICENSE).

## Author

Built by [Alexander Valenchits](https://github.com/svalench) — Tech Lead @ AluSoft, Minsk.
