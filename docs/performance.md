# Database lifecycle and performance

## Manage adapter lifetime

Use one adapter per database configuration. The [example application](declarative.md) passes `adapter_lifespan(db)` to FastAPI. It calls `initialize()` when available and disposes resources during shutdown. Tortoise schema creation stays opt-in. Peewee connections are thread-local. The adapter closes connections it opens for a file-backed worker operation. If your application opens its own connection, close it on the same thread.

### External SQLAlchemy transactions

Use `transaction_sessions(connection)` inside an active connection transaction. The returned factory makes short-lived sessions with `join_transaction_mode="rollback_only"`. The outer transaction controls the final commit. A session rollback also rolls back that outer transaction.

```python
from fastapi_viewsets import transaction_sessions

with db.engine.begin() as connection:
    sessions = transaction_sessions(connection)
    product = db.create_element(Product, sessions, {"name": "Tea", "price": 450})
    db.update_element(Product, sessions, product.id, {"price": 425}, partial=True)
```

For async SQLAlchemy, use `async with db.async_engine.begin() as connection` and await the adapter's async methods. Keep the connection local to one request or task. Never store a live transaction on a shared router.

## Understand query counts

A plain SQLAlchemy update can use one statement on databases with UPDATE RETURNING. The fallback reads the updated row inside the same transaction. Related responses, object permissions and lifecycle hooks can require additional reads. Physical deletion uses ORM deletion so configured cascades still run. Peewee selects joined models and uses outer joins for nullable foreign keys.

The regression suite counts SQL statements through serialization. See [eager loading](eager-loading.md) for the relationship configuration.

## Run the benchmark

From a repository checkout, install the test extra and run the ASGI benchmark.

```bash
python -m pip install -e ".[test]"
python benchmarks/crud.py --rows 100000 --requests 200 --concurrency 100
```

It creates a temporary SQLite database in WAL mode with a 60-second busy timeout. It measures GET, deep offset, equivalent cursor and PATCH requests in process. Each line contains throughput, p50 and p95 latency in milliseconds, statements per request and peak traced Python allocations from a separate sample. The latency timer starts when a concurrency slot opens. The run excludes network transit and includes application serialization. Compare runs on the same host with the same dependencies.

The PostgreSQL CI job tests integer identifiers, sync and async reads, updates and deletion. For local checks, point `VIEWSETS_TEST_POSTGRES` at a disposable PostgreSQL database using a `postgresql+psycopg://` URL, install `psycopg[binary]` and `asyncpg`, then run `pytest tests/test_postgres.py -o addopts=`. The test creates a uniquely named table and drops it on exit.
