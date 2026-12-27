"""Backpressure is shared across inspection routes and never grants access."""

import asyncio
from unittest.mock import Mock

import anyio
import httpx
import pytest

from app.api.errors import GatewayError
from app.config import Settings
from app.db.session import get_db_session
from app.detection import injection
from app.detection.schemas import DetectionInput
from app.detection.service import InspectionFailed
from app.main import create_app


def test_capacity_cancellation_overflow_and_recovery():
    app = create_app(Settings(env="test"))
    capacity = app.state.inspection_capacity
    app.dependency_overrides[get_db_session] = lambda: pytest.fail("Unexpected database checkout")

    async def exercise():
        for _ in range(4):
            await capacity.acquire()
        queued = [asyncio.create_task(capacity.acquire()) for _ in range(12)]
        await asyncio.sleep(0)
        assert capacity.admitted == 16
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://testserver") as client:
            for path in ("/v1/chat/completions", "/api/v1/playground/inspect"):
                response = await client.post(path)
                assert response.status_code == 503
                assert response.json()["error"]["code"] == "gateway_busy"
            for task in queued:
                task.cancel()
            await asyncio.gather(*queued, return_exceptions=True)
            assert capacity.admitted == 4
            with pytest.raises(GatewayError) as error:
                await capacity.acquire()
            assert error.value.status == 503 and capacity.admitted == 4
            for _ in range(4):
                capacity.release()
            app.dependency_overrides[get_db_session] = lambda: None
            assert (await client.post("/v1/chat/completions")).status_code == 401
            assert capacity.admitted == 0

    asyncio.run(exercise())


def test_health_probes_do_not_require_spare_sync_workers():
    app = create_app(Settings(env="test"))
    app.state.injection_scanner = object()

    async def exercise():
        limiter = anyio.to_thread.current_default_thread_limiter()
        limiter.total_tokens = 1
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://testserver") as client:
            async with limiter, asyncio.timeout(1):
                for path in ("/health", "/ready"):
                    assert (await client.get(path)).status_code == 200

    asyncio.run(exercise())


def test_classifier_wait_is_bounded_and_does_not_submit_after_timeout(monkeypatch):
    logits = Mock(return_value=(1.0, 0.0))
    monkeypatch.setattr(injection, "load_horizon", lambda: logits)
    scanner = injection.InjectionScanner(1, 0.05)
    source = DetectionInput(direction="request", messages=["Synthetic readiness sample."])

    async def exercise():
        async with scanner.turns:
            with pytest.raises(InspectionFailed, match="deadline"):
                await scanner.score_request(source)
        logits.assert_not_called()
        scanner.timeout = 2
        assert len(await scanner.score_request(source)) == 1
        logits.assert_called_once()

    try:
        asyncio.run(exercise())
    finally:
        scanner.close()
