"""Measure the ASGI request path on an isolated SQLite file. Run from the repository root."""

import argparse
import asyncio
import json
import statistics
import tempfile
import time
import tracemalloc
from pathlib import Path

import httpx
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Column, Integer, String, event, insert

from fastapi_viewsets import AsyncBaseViewset
from fastapi_viewsets.orm.sqlalchemy_adapter import SQLAlchemyAdapter
from fastapi_viewsets.pagination import page_result


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


async def run(path, rows, requests, concurrency):
    db = SQLAlchemyAdapter(f"sqlite:///{path}?timeout=60")

    class Item(db.Base):
        __tablename__ = "items"
        id = Column(Integer, primary_key=True)
        name = Column(String)

    with db.engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode=WAL")
    db.Base.metadata.create_all(db.engine)
    with db.engine.begin() as conn:
        for start in range(0, rows, 1000):
            conn.execute(
                insert(Item), [{"name": str(i)} for i in range(start, min(rows, start + 1000))]
            )
    app = FastAPI()

    class Items(AsyncBaseViewset):
        ordering = ["id"]

    class Cursor(Items):
        pagination = "cursor"

    for cls, endpoint in [(Items, "/items"), (Cursor, "/cursor")]:
        view = cls(endpoint=endpoint, model=Item, orm_adapter=db, response_model=ItemOut)
        view.register(methods=["LIST", "GET", "PATCH"])
        app.include_router(view)

    statements = 0

    @event.listens_for(db.async_engine.sync_engine, "before_cursor_execute")
    def count(*args):
        nonlocal statements
        statements += 1

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://bench"
        ) as c:
            depth = max(1, rows - 10)
            first = (await c.get("/cursor?limit=1&ordering=id")).json()

            token = page_result([Item(id=depth), Item(id=depth + 1)], 1, ["id"])["next_cursor"]
            assert first["items"][0]["id"] == 1
            cases = [
                ("get", "/items/1"),
                ("offset", f"/items?offset={depth}"),
                ("cursor", f"/cursor?cursor={token}"),
                ("patch", "/items/1"),
            ]
            for case, url in cases:
                gate = asyncio.Semaphore(concurrency)

                async def request(gate=gate, case=case, url=url):
                    async with gate:
                        start = time.perf_counter()
                        res = await (
                            c.patch(url, json={"name": "x"}) if case == "patch" else c.get(url)
                        )
                        res.raise_for_status()
                        return 1000 * (time.perf_counter() - start)

                await request()
                statements = 0
                start = time.perf_counter()
                times = sorted(await asyncio.gather(*(request() for _ in range(requests))))
                elapsed = time.perf_counter() - start
                sql_count = statements
                tracemalloc.start()
                await asyncio.gather(*(request() for _ in range(min(requests, concurrency))))
                peak = tracemalloc.get_traced_memory()[1]
                tracemalloc.stop()
                print(
                    json.dumps(
                        dict(
                            case=case,
                            rows=rows,
                            requests=requests,
                            concurrency=concurrency,
                            rps=round(requests / elapsed, 1),
                            p50_ms=round(statistics.median(times), 2),
                            p95_ms=round(times[(95 * requests - 1) // 100], 2),
                            sql=sql_count / requests,
                            peak_python_bytes=peak,
                        )
                    ),
                    flush=True,
                )
    finally:
        await db.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=100000)
    parser.add_argument("--requests", type=int, default=200)
    parser.add_argument("--concurrency", type=int, default=100)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        asyncio.run(run(Path(temp) / "bench.db", **vars(args)))
