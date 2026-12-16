# fastapi-viewsets 2.0.1

This patch fixes three cases where list requests could return HTTP 500 and corrects the OpenAPI schema for nullable enum filters.

- Fix Peewee `__contains` filters when the request omits `search`.
- Support SQLAlchemy comparisons on boolean fields and cursor pagination in both directions. False sorts before true in ascending order.
- Inline nullable enum definitions in OpenAPI filter parameters so generated clients can resolve their schemas.
- Check these behaviors on sync and async routes, including the installed wheel. Extend PostgreSQL coverage to boolean filters and cursors.
- Run the full configured Ruff checks on the package and check unannotated function bodies with mypy.

## Upgrading from 2.0.0

Upgrade the package with your existing ORM extras. The database schema, public call signatures and pagination format are unchanged. If you generate API clients, regenerate them from the updated OpenAPI document.

See the [filtering and pagination guide](https://svalench.github.io/fastapi_viewsets/pagination-filtering/) for examples. For upgrades from 1.8, follow the [migration guide](https://svalench.github.io/fastapi_viewsets/migration/).
