"""Explicit offline benchmark. Run with pytest -s tests/benchmark_gateway.py."""

import asyncio
from collections import Counter
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

import httpx
from sqlalchemy import func, select

from app.config import Settings
from app.audit.service import INCOMPLETE
from app.db.models import SecurityEvent, Workspace
from app.db.seed import seed_default_workspace
from app.db.session import create_session_factory
from app.main import create_app
from app.workspaces.keys import create_key


def rss(field="VmRSS"):
    return round(int(Path("/proc/self/status").read_text().split(field + ":")[1].split()[0]) / 1024, 1)


def elapsed(start):
    return round((perf_counter() - start) * 1000, 2)


def percentiles(values):
    return round(median(values), 2), sorted(values)[ceil(0.95 * len(values)) - 1]


async def exercise(app, token, workspace):
    transport = httpx.ASGITransport(app=app)
    errors = Counter()
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        async def request():
            start = perf_counter()
            response = await client.post("/v1/chat/completions",
                headers={"Authorization": "Bearer " + token},
                json={"model": "mock-echo-v1", "messages": [
                    {"role": "user", "content": "Summarize modular architecture boundaries."},
                ]})
            duration = elapsed(start)
            if response.status_code != 200:
                code = response.json()["error"]["code"]
                assert code in ("gateway_busy", "inspection_failed")
                errors[code] += 1
            return response.status_code, duration

        start = perf_counter()
        async with app.router.lifespan_context(app):
            print("startup_ms", elapsed(start), "ready_MiB", rss(), flush=True)
            status, first = await request()
            assert status == 200
            warm = [await request() for _ in range(30)]
            assert all(code == 200 for code, _ in warm)
            print("first_ms", first, "warm_ms", percentiles([t for _, t in warm]), "warm_MiB", rss())
            with app.state.db_session_factory() as db:
                rows = db.scalars(select(SecurityEvent.stage_timings).where(
                    SecurityEvent.workspace_id == workspace).order_by(SecurityEvent.created_at).offset(1)).all()
                for stage in ("request_content", "request_injection", "response_inspection"):
                    print(stage, percentiles([row["stages"][stage]["duration_ms"] for row in rows]))

            pool = app.state.db_engine.pool
            for width in (2, 4, 8, 16):
                outcomes, probes, connections = [], [], []
                for _ in range(4):
                    batch = asyncio.gather(*(request() for _ in range(width)))
                    while not batch.done():
                        await asyncio.sleep(0.01)
                        connections.append(pool.checkedout())
                        start = perf_counter()
                        assert (await client.get("/ready")).status_code == 200
                        probes.append(elapsed(start))
                    outcomes.extend(await batch)
                    assert pool.checkedout() == 0
                print("width", width, dict(Counter(code for code, _ in outcomes)),
                      "all_ms", percentiles([t for _, t in outcomes]),
                      "ready_ms", percentiles(probes), "db_max", max(connections), "MiB", rss(), flush=True)
                assert all(code in (200, 503) for code, _ in outcomes)
            assert (await request())[0] == 200
            print("failure_counts", dict(errors), "peak_MiB", rss("VmHWM"))
            with app.state.db_session_factory() as db:
                completed = db.scalar(select(func.count()).select_from(SecurityEvent).where(
                    SecurityEvent.workspace_id == workspace,
                    SecurityEvent.failure_reason.is_distinct_from(INCOMPLETE),
                ))
                assert completed == 1 + len(warm) + 4 * (2 + 4 + 8 + 16) + 1 - errors["gateway_busy"]
            assert pool.checkedout() == 0
        assert (await client.get("/ready")).status_code == 503


def test_mock_capacity(test_engine, test_database_url):
    pepper = uuid4().hex
    settings = Settings(env="test", database_url=test_database_url, default_workspace_slug=uuid4().hex,
                        default_model="mock-echo-v1", default_provider="mock",
                        external_forwarding_enabled=False, gateway_key_pepper=pepper)
    factory = create_session_factory(test_engine)
    with factory.begin() as db:
        workspace = seed_default_workspace(db, settings).workspace.id
        _, token = create_key(db, workspace, "benchmark", pepper)
    try:
        asyncio.run(exercise(create_app(settings), token, workspace))
    finally:
        with factory.begin() as db:
            db.delete(db.get(Workspace, workspace))
