# Build a product API with ViewSetRouter

This example exposes a short product listing, full product details and a separate write schema. A client can submit a price and a name. The database assigns the ID.

Install the dependencies in a clean environment.

```bash
python -m pip install "fastapi-viewsets[sqlalchemy]>=2,<3" uvicorn
```

Save the following application as `main.py` and run `uvicorn main:app` in the same directory. It creates a local SQLite database. Use migrations for an existing database.

## Complete application

```python
from fastapi import FastAPI, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Column, Integer, String

from fastapi_viewsets import BaseViewset, ViewSetRouter, action, adapter_lifespan
from fastapi_viewsets.orm import SQLAlchemyAdapter

db = SQLAlchemyAdapter("sqlite:///products.db")


class Product(db.Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    price = Column(Integer, nullable=False)


class ProductWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    price: int = Field(ge=0)


class ProductSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class ProductRead(ProductSummary):
    price: int


class Products(BaseViewset):
    endpoint = "/products"
    orm_adapter = db
    model = Product
    response_model = ProductRead
    create_model = ProductWrite
    update_model = ProductWrite
    list_model = ProductSummary
    search_fields = ["name"]
    filter_fields = ["name"]
    ordering = ["id"]
    pagination = "cursor"
    page_size = 10
    max_page_size = 50

    @action(detail=False)
    def currency(self):
        return {"currency": "EUR", "unit": "cent"}

    @action(detail=True, methods=["GET"])
    def quote(self, id: int, request: Request):
        product = request.state.viewset_object
        return {"id": id, "cents": product.price}


db.Base.metadata.create_all(db.engine)
app = FastAPI(lifespan=adapter_lifespan(db))
router = ViewSetRouter()
router.register(Products, tags=["Products"])
app.include_router(router)
```

## Try the routes

```bash
curl -X POST http://127.0.0.1:8000/products -H 'Content-Type: application/json' -d '{"name":"Tea","price":450}'
curl http://127.0.0.1:8000/products
curl http://127.0.0.1:8000/products/1/quote
curl -X PATCH http://127.0.0.1:8000/products/1 -H 'Content-Type: application/json' -d '{"price":425}'
```

The list contains `{"items":[{"id":1,"name":"Tea"}],"next_cursor":null}` on an initially empty database. The detail response also includes the price. Open `/docs` to compare the request and response schemas.

## Select a schema per operation

| Operation | Input | Output |
| --- | --- | --- |
| LIST | Query parameters | Array of `list_model` or a cursor page |
| GET | Path ID | `response_model` |
| POST | `create_model` | `response_model` |
| PUT | `update_model` | `response_model` |
| PATCH | `patch_model` or a generated partial update schema | `response_model` |
| DELETE and RESTORE | Path ID | `OperationStatus` with `status` and `text` |

The create, update and list schemas default to `response_model`. A generated PATCH schema retains field validators and constraints. It omits whole-model validators that require a complete object. Explicit `patch_model` schemas keep their declared required fields. Only fields sent by the client reach PATCH. Define separate write schemas when returning associations or server-managed fields.

## Register custom actions

Use `@action(detail=False)` for a collection route and `@action(detail=True)` for a route under `/{id}`. The default path is the function name with underscores replaced by hyphens. Supply `path="preview"` to choose another segment. A detail handler accepts an `id` argument. You can pass FastAPI options such as `response_model`, `summary` and `dependencies`.

Actions run the configured authentication dependency, parent lookup and permission checks. The action name given to permission classes is the Python method name. Include that name in `protected_methods` when using OAuth2. Detail actions receive an already checked object on `request.state.viewset_object`. Collection actions that query data can call `self.list(request=request)` to retain the current user's filters. Use `await` on an async viewset.

Explicitly decorated actions are registered separately from the CRUD method list. Use `methods=[]` for an actions-only router.

## Customize behavior

Override hooks on the viewset. The following example normalizes names on create and update.

```python
class NormalizedProducts(Products):
    def before_create(self, data, request):
        return {**data, "name": data["name"].strip()}

    def before_update(self, instance, data, request):
        if "name" in data:
            data["name"] = data["name"].strip()
        return data
```

| Hook | Contract |
| --- | --- |
| `before_create(data, request)` | Return the data to insert |
| `before_update(instance, data, request)` | Return the changes to apply |
| `before_delete(instance, request)` | Raise an HTTP exception to stop deletion |
| `after_create(instance, request)`, `after_update(instance, request)`, `after_delete(instance, request)` | Observe a successful operation. A failure here can occur after commit |

Hooks on `AsyncBaseViewset` may be synchronous or asynchronous. Keep blocking I/O out of async handlers. Treat instances passed to hooks as read-only. Place durable side effects under your application's transaction policy.

Use `get_response_model(action)` for schema selection, `get_queryset(request, **options)` for list execution and `get_object(id, request=None)` for detail reads. Delegate to `super()` to preserve the built-in scope and loading strategy. Writes use adapter-level constraints and object permissions. Put shared row restrictions in `get_scope`. See [permissions](permissions.md) and [transactions](performance.md).
