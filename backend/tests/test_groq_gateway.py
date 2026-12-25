"""Controlled activation through the real gateway with offline HTTP and isolated PostgreSQL."""

import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from app.audit.queries import overview
from app.audit.service import INCOMPLETE
from app.config import Settings
from app.db.models import DetectionFinding, Policy, ProviderConfig, SecurityEvent, Workspace
from app.db.seed import seed_default_workspace
from app.db.session import create_session_factory
from app.detection import injection
from app.main import create_app
from app.workspaces.keys import create_key

PATH = "/v1/chat/completions"
MODEL = "synthetic/model-v1"
KEY = "synthetic-groq-credential"
EMAIL = "synthetic.request@example.org"
REPLY = "synthetic.reply@example.org"
TOKEN = "ghp_" + "Q" * 36
BODY = {"model": MODEL, "messages": [{"role": "user", "content": f"Email {EMAIL}"}]}


@pytest.fixture
def gateway(test_engine, test_database_url, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", KEY)
    settings = Settings(
        env="development", database_url=test_database_url, default_workspace_slug=uuid4().hex,
        gateway_key_pepper="synthetic-only-" * 3, default_provider="groq", default_model=MODEL,
        external_forwarding_enabled=True,
    )
    factory = create_session_factory(test_engine)
    with factory.begin() as session:
        seed = seed_default_workspace(session, settings)
        workspace = seed.workspace.id
        _, token = create_key(session, workspace, "fixture", settings.gateway_key_pepper.get_secret_value())

    calls = []
    upstream = {"status": 200, "content": f"Reply {REPLY}"}

    def respond(request):
        with factory() as reader:
            reservation = reader.scalars(select(SecurityEvent).where(
                SecurityEvent.workspace_id == workspace, SecurityEvent.failure_reason == INCOMPLETE,
            )).one()
            calls.append((request, reservation.id, overview(reader, workspace)))
        return httpx.Response(upstream["status"], json={
            "object": "chat.completion",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": upstream["content"]}}],
        })

    # Replace transport below the adapter so its live configuration and reservation gates run.
    client_type = httpx.AsyncClient

    def offline(**kwargs):
        kwargs["transport"] = httpx.MockTransport(respond)
        return client_type(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", offline)
    monkeypatch.setattr(injection, "load_horizon", lambda: lambda text: (2.0, 0.0))
    try:
        with TestClient(create_app(settings)) as client:
            client.headers["Authorization"] = f"Bearer {token}"
            yield client, factory, seed, calls, upstream
    finally:
        with factory.begin() as session:
            session.delete(session.get(Workspace, workspace))


def test_controlled_dispatch_and_completed_metrics(gateway, caplog):
    client, factory, seed, calls, _ = gateway
    response = client.post(PATH, json=BODY)
    assert response.status_code == 200
    request, event_id, during = calls[0]
    assert len(calls) == 1 and during.total_requests == 0 and during.average_latency_ms is None
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert json.loads(request.content)["messages"][0]["content"] == "Email [REDACTED:EMAIL_ADDRESS]"
    assert response.json()["choices"][0]["message"]["content"] == "Reply [REDACTED:EMAIL_ADDRESS]"
    with factory() as reader:
        workspace = seed.workspace.id
        event = reader.scalars(select(SecurityEvent).where(SecurityEvent.workspace_id == workspace)).one()
        assert event.id == event_id and event.provider_type == "groq" and event.decision == "redact"
        findings = reader.scalars(select(DetectionFinding).where(
            DetectionFinding.workspace_id == workspace, DetectionFinding.event_id == event_id,
        )).all()
        assert {row.stage for row in findings} == {"request_pii", "response_inspection"}
        completed = overview(reader, workspace)
        assert completed.total_requests == completed.redacted_requests == 1
        assert completed.average_latency_ms == event.latency_ms
        captured = response.text + caplog.text + repr(vars(event)) + repr([vars(f) for f in findings])
        for value in (KEY, EMAIL, REPLY, client.headers["Authorization"]):
            assert value not in captured


@pytest.mark.parametrize("case", [
    "disabled", "missing_key", "invalid_key", "provider_mismatch", "model_mismatch",
    "inactive", "no_injection", "allow_pii", "no_response", "no_credentials", "no_scanner",
])
def test_configuration_fails_before_dispatch(gateway, case):
    client, factory, seed, calls, _ = gateway
    settings = client.app.state.settings
    with factory.begin() as writer:
        config = writer.get(ProviderConfig, seed.provider_config.id)
        policy = writer.get(Policy, seed.default_policy.id)
        if case == "disabled":
            settings.external_forwarding_enabled = False
        elif case in ("missing_key", "invalid_key"):
            settings.groq_api_key = SecretStr("" if case == "missing_key" else "bad\nkey")
        elif case == "provider_mismatch":
            settings.default_provider = "mock"
        elif case == "model_mismatch":
            config.default_model = "another-model"
        elif case == "inactive":
            config.is_active = False
        elif case == "no_injection":
            policy.detect_injection = False
        elif case == "allow_pii":
            policy.pii_action = "allow"
        elif case == "no_response":
            policy.inspect_response = False
        elif case == "no_credentials":
            policy.detect_credentials = False
        elif case == "no_scanner":
            client.app.state.injection_scanner = None
    response = client.post(PATH, json=BODY)
    assert response.status_code == 503 and not calls
    assert KEY not in response.text and EMAIL not in response.text


@pytest.mark.parametrize("case,status,count", [
    ("request", 403, 0), ("response", 403, 1), ("key_echo", 502, 1), ("rate_limit", 429, 1),
])
def test_block_or_provider_failure(gateway, case, status, count):
    client, factory, seed, calls, upstream = gateway
    upstream.update(content=KEY if case == "key_echo" else TOKEN, status=429 if case == "rate_limit" else 200)
    body = {"model": MODEL, "messages": [{"role": "user", "content": TOKEN}]} if case == "request" else BODY
    response = client.post(PATH, json=body)
    assert response.status_code == status and len(calls) == count
    assert TOKEN not in response.text and KEY not in response.text
    with factory() as reader:
        event = reader.scalars(select(SecurityEvent).where(SecurityEvent.workspace_id == seed.workspace.id)).one()
        assert event.status_code == status and event.failure_reason != INCOMPLETE
        assert overview(reader, seed.workspace.id).total_requests == 1


@pytest.mark.parametrize("failure", [1, 2])
def test_commit_failure_never_releases_response(gateway, monkeypatch, failure):
    client, factory, seed, calls, _ = gateway
    session = factory()
    original = session.commit
    commits = 0

    def commit():
        nonlocal commits
        commits += 1
        if commits == failure:
            raise RuntimeError("synthetic failure")
        original()

    monkeypatch.setattr(session, "commit", commit)
    monkeypatch.setattr(client.app.state, "db_session_factory", lambda: session)
    response = client.post(PATH, json=BODY)
    assert response.status_code == 503 and response.json()["error"]["code"] == "audit_unavailable"
    assert len(calls) == failure - 1
    with factory() as reader:
        assert overview(reader, seed.workspace.id).total_requests == 0
