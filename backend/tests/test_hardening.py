"""Offline production boundary and payload regressions with synthetic configuration."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db.session import get_db_session
from app.main import create_app


def production(**options):
    return Settings(_env_file=None, **{
        "env": "production", "database_url": "postgresql+psycopg://synthetic:private@localhost/security_test",
        "gateway_key_pepper": "synthetic-only-" * 3, "production_hosts": ["localhost"],
        **options,
    })


@pytest.mark.parametrize("local_only", [True, False])
def test_production_gateway_has_no_console(local_only):
    settings = production(console_local_only=local_only)
    app = create_app(settings)
    assert not any(path.startswith("/api/") for path in app.openapi()["paths"])
    client = TestClient(app, base_url="https://localhost", client=("127.0.0.1", 1234))
    app.dependency_overrides[get_db_session] = lambda: None
    for path in ("/api/v1/overview", "/api/v1/policies", "/api/v1/session", "/api/v1/api-keys",
                 "/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
    assert client.post("/api/v1/playground/inspect").status_code == 404
    response = client.post("/v1/chat/completions", headers={"Origin": "http://localhost:5173"})
    assert response.status_code == 401
    assert "access-control-allow-origin" not in response.headers
    assert response.headers["strict-transport-security"] == "max-age=31536000"
    assert client.get("/health", headers={"host": "other.invalid"}).status_code == 400
    assert client.get("/health", headers=[("host", "localhost"), ("host", "localhost")]).status_code == 400
    assert "private" not in settings.model_dump_json() + repr(settings)
    assert "gateway_key_pepper" not in settings.model_dump()


@pytest.mark.parametrize("option", [
    {"debug": True}, {"db_echo": True}, {"log_level": "debug"}, {"console_docker_bridge": True},
    {"console_auth": "google"}, {"password_auth_enabled": True}, {"email_enabled": True},
    {"gateway_key_pepper": ""}, {"production_hosts": ["*"]}, {"production_hosts": []},
    {"database_url": Settings.model_fields["database_url"].default}, {"external_forwarding_enabled": True},
    {"database_url": "sqlite://"}, {"default_provider": "groq"},
    {"production_hosts": ["https://gateway.invalid"]}, {"production_hosts": [" "]},
    {"database_url": "postgresql+psycopg://sieve:sieve@postgres:5432/sieve?sslmode=verify-full"},
    {"database_url": "postgresql+psycopg://user@localhost/sieve"},
    {"database_url": "postgresql+psycopg://user@db.example/unleak"},
    {"database_url": "postgresql+psycopg://user@db.example/unleak?sslmode=require"},
    {"database_url": "postgresql+psycopg://user@localhost/unleak?host=db.example"},
    {"database_url": "postgresql+psycopg://user@localhost/unleak?dbname=sieve"},
    {"database_url": "postgresql+psycopg://user@localhost/"},
    {"database_url": "postgresql+psycopg://user@localhost:bad/unleak"},
])
def test_unsafe_production_settings_refused(option):
    with pytest.raises(RuntimeError, match="production gateway"):
        create_app(production(**option))


def test_production_remote_database_with_verified_tls():
    url = "postgresql+psycopg://user@db.example/unleak?sslmode=verify-full&sslrootcert=/run/secrets/db-ca.pem"
    assert create_app(production(database_url=url)).state.settings.env == "production"


def test_production_unexpected_failure_is_private(caplog):
    app = create_app(production())

    def unavailable():
        raise RuntimeError("synthetic-sensitive-diagnostic")

    app.dependency_overrides[get_db_session] = unavailable
    response = TestClient(app, base_url="https://localhost").post("/v1/chat/completions")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "synthetic-sensitive-diagnostic" not in caplog.text + response.text
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("path", ["/api/v1/policies", "/api/v1/overview", "/v1/chat/completions"])
def test_security_headers_on_refusals(path):
    app = create_app(Settings(env="test"))
    app.dependency_overrides[get_db_session] = lambda: None
    response = TestClient(app).post(path, headers={"Origin": "https://invalid.example"})
    assert response.status_code in (401, 403)
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "strict-transport-security" not in response.headers


def test_console_stream_is_bounded_before_validation():
    app = create_app(Settings(env="test", max_request_bytes=128))
    app.dependency_overrides[get_db_session] = lambda: pytest.fail("Unexpected database access")
    response = TestClient(app).post("/api/v1/policies", headers={"Content-Type": "application/json"},
                                    content=iter([b" " * 120, b"synthetic-private"]))
    assert response.status_code == 413
    assert "synthetic-private" not in response.text
