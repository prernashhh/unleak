"""Tests for the Sieve health endpoint and settings."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_health_returns_ok() -> None:
    """GET /health returns 200 OK with expected service metadata."""
    client = TestClient(create_app(Settings(env="test")))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "Sieve",
        "version": "0.1.0",
        "environment": "test",
    }
