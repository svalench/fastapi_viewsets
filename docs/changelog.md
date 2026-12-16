# Changelog

## v2.0.1

- Fix Peewee `__contains` filters when the request omits `search`.
- Support SQLAlchemy comparisons on boolean fields and cursor pagination in both directions. False sorts before true in ascending order.
- Inline nullable enum definitions in OpenAPI filter parameters so generated clients can resolve their schemas.
- Check these behaviors on sync and async routes, including the installed wheel. Extend PostgreSQL coverage to boolean filters and cursors.
- Run the full configured Ruff checks on the package and check unannotated function bodies with mypy.

[Filter examples](pagination-filtering.md)

## v2.0.0

- Combine multiple conditions per field and validate typed filters, including UUID, Decimal, dates and enums.
- Respect the configured CRUD allowlist and document the actual request and response models in OpenAPI.
- Load related objects for write responses. Use scoped SQLAlchemy updates with RETURNING where available and retain ORM delete cascades.
- Select Peewee relationships in one joined query, preserve nullable references and support back-reference prefetching.
- Return 404 for missing Tortoise rows. Run the cross-ORM permission scenarios in CI.
- Add a benchmark, PostgreSQL integration tests, typed-package metadata, transaction helpers and adapter lifespan management.

[Upgrade from 1.8](migration.md)

## v1.8.0

- Optional DRF-style `permission_classes` (`IsAuthenticated`, `IsOwner`, `IsAdminUser`) with SQL `scope` merging for all ORM adapters.
- `auth_dependency` on `register()` to populate `request.state.user`; foreign ids return `404`, explicit denials `403`.
- `init_permissions(user_model=...)` and owner-field auto-detect when exactly one User FK exists.

See [Permissions](permissions.md).

## v1.7.0

- Optional nested resources with automatic parent lookup, URL-managed foreign
  keys, scoped CRUD/restoration, and request-local parent context across all ORMs.
- Custom permission hooks, typed parent path parameters, and body schema support.
- Preserve physical deletion lifecycle/cascades and existing unscoped behavior.
- Fix required-field handling for virtual/backward Tortoise relations.

See [Nested Resources](nested-resources.md).

### Soft delete and restore (included in v1.7.0)

- Optional soft deletion with boolean or timestamp markers across SQLAlchemy
  (sync/async), Tortoise and Peewee.
- Automatic filtering for LIST/GET and 404s for ordinary writes to deleted rows.
- Restore endpoint with DELETE's OAuth2 protection and safe constraint conflicts.
- Existing viewsets retain physical deletion by default.

See [Soft Delete & Restore](soft-delete.md).

## v1.3.0

- **Declarative eager loading** via `RelatedConfig` inside Pydantic schemas.
    Add `select_related = [...]` and/or `prefetch_related = [...]` to a schema's inner `RelatedConfig` class, and `BaseViewset` / `AsyncBaseViewset` automatically applies `joinedload` / `selectinload` (SQLAlchemy) or `prefetch_related` (Tortoise) on `LIST` and `GET` endpoints. This eliminates N+1 queries without duplicating configuration between schemas and viewsets.
- All adapter methods (`get_list_queryset`, `get_element_by_id`, and their async counterparts) accept optional `select_related` and `prefetch_related` arguments for explicit overrides.
- Full backward compatibility: new parameters default to `None`; existing code works unchanged.

## v1.2.2

- **Documentation overhaul**: added async + Pydantic v2 quickstart and override examples to README.

## v1.2.1

- **Hotfix: `SQLAlchemyAdapter` no longer crashes at construction** when the async DB-API driver (`aiosqlite` / `asyncpg` / `aiomysql`) is missing. Sync-only setups keep working out of the box; `get_async_session()` raises a helpful `RuntimeError` lazily if you try to use async without the driver.

## v1.2.0

- Pydantic v2 first: CRUD handlers use `model_dump(exclude_unset=...)`, fixing PATCH semantics that previously overwrote unset fields with defaults.
- Lazy `db_conf`: importing the package no longer creates SQLAlchemy engines unless they are needed, and works without async drivers installed.
- Single source of truth for sync-to-async URL conversion and the default adapter singleton.
- Internal `register()` deduplicated between sync and async viewsets via a shared mixin.
- PEP 621 `pyproject.toml`, `python_requires>=3.9`, FastAPI `>=0.110`, ruff/black/mypy preconfigured.

## v1.1.0

- Multi-ORM support via adapters (SQLAlchemy default, optional Tortoise and Peewee).
- `ORMFactory` and environment-driven `ORM_TYPE` configuration.

## Links

- [GitHub releases](https://github.com/svalench/fastapi_viewsets/releases)
- [PyPI](https://pypi.org/project/fastapi-viewsets/)
- [Release notes (v1.3.0)](https://github.com/svalench/fastapi_viewsets/blob/master/RELEASE_1.3.0.md)
- [Release notes (v1.2.0)](https://github.com/svalench/fastapi_viewsets/blob/master/RELEASE_1.2.0.md)
- [Release notes (v1.1.0)](https://github.com/svalench/fastapi_viewsets/blob/master/RELEASE_1.1.0.md)
