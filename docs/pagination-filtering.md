# Pagination, Search, Ordering & Filtering

## Pagination

`BaseViewset.list` (and `AsyncBaseViewset.list`) map `limit` and `offset` to query parameters on the LIST route.

```
GET /items?limit=10&offset=20
```

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `limit` | `int` | `10` | Maximum number of items to return (must be `0..10000`, negative values are rejected with `422`) |
| `offset` | `int` | `0` | Number of items to skip (negative values are rejected with `422`) |

No additional configuration needed — pagination is built into the default `list()` handler.

## Search, ordering and filters via `ListConfig`

Since v1.5.0 the LIST endpoint supports server-side search, declarative
ordering and whitelisted filters. Declare an inner `ListConfig` class on
your Pydantic response schema:

```python
from pydantic import BaseModel

class ItemSchema(BaseModel):
    id: int
    name: str
    status: str
    price: float

    class ListConfig:
        search_fields = ["name"]          # ?search=foo → case-insensitive substring
        ordering_fields = ["name", "price", "id"]  # ?ordering= allowed fields
        ordering = ["-id"]                # default ordering (newest first)
        filters = ["status", "price"]      # ?<field>=... allowed fields
```

That is all — the default `list()` handler picks the configuration up
automatically.

### Search

`GET /items?search=foo` performs a case-insensitive substring match,
OR-ed across every field in `search_fields`.

### Ordering

`GET /items?ordering=-price,name` orders by `price` descending, then
`name` ascending. A leading `-` means descending.

* The field must be listed in `ordering_fields`, otherwise the endpoint
  returns `400 Bad Request`.
* When the `ordering` parameter is omitted, the declarative default
  (`ListConfig.ordering`) applies.
* When `ordering_fields` is not declared, ordering via the query
  parameter is disabled (the parameter is ignored).

### Filters

Any field listed in `filters` can be filtered with an exact-match query
parameter, and supports operator suffixes:

| Example | Meaning |
| --- | --- |
| `?status=active` | `status == "active"` |
| `?status__ne=active` | `status != "active"` |
| `?price__gt=100` | `price > 100` |
| `?price__gte=100` | `price >= 100` |
| `?price__lt=100` | `price < 100` |
| `?price__lte=100` | `price <= 100` |
| `?name__contains=pro` | case-insensitive substring |
| `?status__in=active,pending` | `status IN (...)` |

A Peewee request such as `GET /items?name__contains=pro` matches `Product` case-insensitively. It works independently of `search`. Use `search` when you want to match across all configured search fields.

For a SQLAlchemy boolean field, `false` precedes `true`. For example, `?active__gt=false` selects active records. Comparisons exclude SQL NULL. Use `?active=true` or `?active=false` for direct equality.

For a nullable string enum such as `status: Optional[Status]`, the generated OpenAPI query schema includes the enum choices. A value outside those choices returns HTTP 422.

* Fields not listed in `filters` are ignored — arbitrary fields never
  reach the ORM.
* Each filter uses its field type in the list schema. Invalid typed input returns HTTP 422. Fields absent from the schema retain automatic numeric and boolean coercion.
* Conditions on the same field combine with AND. Both `?price__gte=10&price__lte=20` and the reverse order select the inclusive interval from 10 to 20.
* Everything composes: `?search=pro&status=active&ordering=-price&limit=5`.

All built-in adapters (SQLAlchemy sync/async, Tortoise ORM, Peewee)
implement search, ordering and filters. The utility layer
(`fastapi_viewsets.utils.get_list_queryset` /
`fastapi_viewsets.async_utils.get_list_queryset`) also accepts
`search`, `search_fields`, `ordering` and `filters` keyword arguments
for programmatic use.

## Cursor pagination

Choose a stable ordering of non-null fields present in the list schema. The router appends `id` as a tie-breaker when needed. Add an index covering the ordering on large tables.

```python
class ListConfig:
    pagination = "cursor"
    ordering = ["-created_at", "-id"]
    page_size = 50
    max_page_size = 200
```

The first request is `GET /items?limit=50`. Each response contains `items` and `next_cursor`. Pass the returned string in `?cursor=...` with the same filters and order. Stop when `next_cursor` is null. The cursor encodes ordering fields and their values, so choose fields suitable for disclosure to clients. The server reapplies request scope on each page. Avoid changing sort keys during traversal.

For example, set `ordering_fields = ["active", "id"]` and use a non-nullable boolean `active` field in the list schema. Request `/items?ordering=-active&limit=2` to see active rows first. Use the same order on subsequent requests and pass the returned token via `cursor`. The ID tie-breaker keeps rows with the same boolean value in a stable order.

Offset and a zero limit are invalid in cursor mode. Invalid cursor values or incompatible orderings return 422. See the [product example](declarative.md) for a complete application.

### Backward compatibility

Without a `ListConfig` on the response schema, the LIST endpoint
behaves exactly as before: `?search=` is ignored (no fields to search),
`?ordering=` is ignored, and unknown query parameters are dropped.

## Custom filtering beyond the whitelist

For anything the declarative config does not cover, subclass
`BaseViewset` or `AsyncBaseViewset` and override `list()`:

```python
from typing import List, Optional

from fastapi import Depends
from sqlalchemy import select

from fastapi_viewsets import AsyncBaseViewset


class ItemsWithSearch(AsyncBaseViewset):
    async def list(
        self,
        limit: int = 20,
        offset: int = 0,
        search: Optional[str] = None,
        token: Optional[str] = Depends(lambda: None),
    ) -> list:
        """Custom LIST with search beyond the whitelist."""
        session = self.db_session()
        try:
            stmt = select(self.model)
            if search:
                stmt = stmt.where(self.model.name.ilike(f"%{search}%"))
            stmt = stmt.offset(offset).limit(limit)
            rows = (await session.execute(stmt)).scalars().all()
            return [self.response_model.model_validate(row) for row in rows]
        finally:
            await session.close()
```

See [Overriding Handlers](overrides.md) for the full example with search + ordering + conflict handling.

## Roadmap

| Item | Target | Status |
| --- | --- | --- |
| Server-side `search` on LIST | v1.5.0 | Released |
| Declarative ordering on LIST | v1.5.0 | Released |
| Advanced filters (`__gt`, `__lt`, `__in`, ...) via query params | v1.5.0 | Released |
| Date-range filters (`__range`) and null checks (`__isnull`) | future | Planned |
| Transaction helpers (`begin` / `atomic`) across adapters | future | Planned |

## Next steps

- [Overriding Handlers](overrides.md) — complete override example
- [API Reference](api-reference.md) — `list()` signature and parameters
