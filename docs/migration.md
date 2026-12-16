# Upgrade from 1.8 to 2.0

If you already use 2.0.0, upgrade to 2.0.1 with the same ORM extras. No database or cursor changes are required. Regenerate clients that use nullable enum filters. See the [patch notes](changelog.md#v201).

Upgrade in a test environment with the extra for your ORM. The examples below use SQLAlchemy.

```bash
python -m pip install --upgrade "fastapi-viewsets[sqlalchemy]>=2,<3"
python -m pip check
```

Keep your database driver installed separately. No database migration is required by the package. Existing constructor-based viewsets, the public utility modules and offset pagination remain available.

## Review application behavior

1. **Check the route table.** `allowed_methods` now limits the generated CRUD routes. A conflicting explicit `register(methods=...)` raises `ValueError`. An empty list selects no CRUD operations. DELETE still enables RESTORE on soft-delete viewsets. Repeated registration skips methods already added.
2. **Update clients generated from OpenAPI.** PUT and PATCH determine their own partial-update semantics. Remove any `partial` query parameter. DELETE and RESTORE publish a typed response. Router tags appear once.
3. **Test filter values.** Multiple conditions on a field now combine with AND. Query values use the list schema's field types. A string such as `0012` keeps its leading zeros. Invalid typed inputs yield HTTP 422. Fields absent from the schema retain legacy coercion.
4. **Review Peewee queries.** Nullable foreign keys now preserve rows with missing relations. A list can contain more items than before. Make the corresponding response field nullable.
5. **Review custom SQLAlchemy writes.** Standard updates use scoped SQL statements and may use RETURNING. Move per-instance update logic to `before_update` if it previously relied on assignment events. Physical deletes retain ORM cascade handling. Session factories must supply a fresh session per operation.
6. **Check list response shapes.** Cursor pagination is opt-in. Enable it only once clients understand `items` and `next_cursor`. Offset routes still return arrays.
7. **Validate custom adapters.** Each field in `filters` carries a single `(operator, value)` tuple or a list of these tuples for repeated conditions. Use `fastapi_viewsets.filtering.iter_filters` to handle both. Cursor-enabled adapters also receive `cursor_values` after the first page. Existing adapters can keep `supports_write_context = False` for traditional view-level object checks.

## Adopt new schemas gradually

Start with the model used by the existing GET route.

```python
items = BaseViewset(
    endpoint="/items",
    model=Item,
    db_session=get_session,
    response_model=ItemRead,
    create_model=ItemCreate,
    update_model=ItemUpdate,
)
items.register(methods=["LIST", "GET", "POST", "PUT", "PATCH"])
```

Define `ItemCreate` and `ItemUpdate` with writable fields only. PATCH derives its schema from `ItemUpdate` until you provide an explicit `patch_model`. The [complete example](declarative.md) shows how to move this configuration to a class.

## Verify the upgrade

Compare the generated OpenAPI document, run your request tests and check the number of SQL statements for your most common operations. Include missing IDs, explicit nulls, related objects, nested resources and role-specific access. If you need to roll back, restore your previous dependency lock and any client or route changes made for 2.0.
