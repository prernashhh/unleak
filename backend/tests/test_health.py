"""Tests for the Unleak health endpoint and settings."""

import asyncio
import traceback
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.detection import injection, pii
from app.detection.schemas import DetectionInput
from app.detection.service import InspectionFailed
from app.gateway.protection import inspect_content
from app.main import create_app


def test_health_returns_ok() -> None:
    """GET /health returns 200 OK with expected service metadata."""
    client = TestClient(create_app(Settings(env="test")))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "Unleak",
        "version": "0.1.0",
        "environment": "test",
    }


def test_readiness_and_reuse(monkeypatch):
    logits = Mock(return_value=(1.0, 0.0))
    loader = Mock(return_value=logits)
    monkeypatch.setattr(injection, "load_horizon", loader)
    app = create_app(Settings(env="test"))
    probe = TestClient(app)
    assert probe.get("/ready").status_code == 503
    with TestClient(app) as client:
        assert pii._load_analyzer.cache_info().currsize == 1
        misses = pii._load_analyzer.cache_info().misses
        hits = pii._load_analyzer.cache_info().hits
        for _ in range(2):
            response = client.get("/ready")
            assert response.status_code == 200 and response.json() == {"status": "ready"}
            assert response.headers["cache-control"] == "no-store"
        assert logits.call_count == 1
        assert pii._load_analyzer.cache_info().hits == hits
        source = DetectionInput(direction="request", messages=["test@example.org"])
        assert any(f.category == "EMAIL_ADDRESS" for f in inspect_content(source))
        assert pii._load_analyzer.cache_info().hits == hits + 1
        assert pii._load_analyzer.cache_info().misses == misses
        assert len(asyncio.run(app.state.injection_scanner.score_all(source))) == 1
        loader.assert_called_once_with()
        assert logits.call_count == 2
    assert probe.get("/ready").status_code == 503
    assert probe.get("/health").status_code == 200


@pytest.mark.parametrize("failure", ["pii_load", "empty_pii", "inference"])
def test_failed_warmup_never_ready_and_drains_scanner(monkeypatch, failure, caplog):
    marker = "synthetic-initialization-diagnostic"
    logits = Mock(return_value=(1.0, 0.0))
    monkeypatch.setattr(injection, "load_horizon", lambda: logits)
    if failure == "pii_load":
        monkeypatch.setattr(pii, "_load_analyzer", Mock(side_effect=RuntimeError(marker)))
    elif failure == "empty_pii":
        monkeypatch.setattr(pii.PIIDetector, "detect", lambda self, source: [])
    else:
        logits.side_effect = RuntimeError(marker)
    close = injection.InjectionScanner.close
    closed = Mock(side_effect=close)
    monkeypatch.setattr(injection.InjectionScanner, "close", lambda self: closed(self))
    app = create_app(Settings(env="test"))
    with pytest.raises(InspectionFailed) as error:
        with TestClient(app):
            pytest.fail("Startup succeeded without both detectors")
    closed.assert_called_once()
    assert TestClient(app).get("/ready").status_code == 503
    assert marker not in caplog.text + "".join(traceback.format_exception(error.value))
