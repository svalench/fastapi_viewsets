# fastapi-viewsets 2.0.0

This release adds per-operation request and response schemas, declarative viewsets, custom actions, lifecycle hooks and opt-in keyset pagination. Existing constructor-based routes and offset list responses remain available.

## Changes

- Combine multiple conditions per field and validate typed filters, including UUID, Decimal, dates and enums.
- Respect the configured CRUD allowlist and document the actual request and response models in OpenAPI.
- Load related objects for write responses. Use scoped SQLAlchemy updates with RETURNING where available and retain ORM delete cascades.
- Select Peewee relationships in one joined query, preserve nullable references and support back-reference prefetching.
- Return 404 for missing Tortoise rows. Run the cross-ORM permission scenarios in CI.
- Add a benchmark, PostgreSQL integration tests, typed-package metadata, transaction helpers and adapter lifespan management.

## Before upgrading

Review route allowlists, typed filter errors and custom adapters in the [migration guide](https://svalench.github.io/fastapi_viewsets/migration/). Rebuild clients that relied on the internal partial flag. See the [complete API example](https://svalench.github.io/fastapi_viewsets/declarative/) to opt into the new features.
