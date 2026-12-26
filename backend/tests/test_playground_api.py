from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.db.models import DetectionFinding, SecurityEvent, Workspace
from app.db.session import get_db_session
from app.detection import injection
from app.main import create_app
from app.policies.configuration import create_policy
from app.policies.schemas import PolicyConfig

PATH = "/api/v1/playground/inspect"
EMAIL = "synthetic.audit@example.org"


@pytest.fixture
def console(db_session, monkeypatch):
    local, other = [Workspace(name=name, slug=uuid4().hex) for name in ("Local", "Other")]
    db_session.add_all([local, other])
    db_session.flush()
    policy = create_policy(db_session, local.id, PolicyConfig(name="baseline"))
    create_policy(db_session, other.id, PolicyConfig(name="strict", pii={"action": "block"}))
    app = create_app(Settings(
        env="test", default_workspace_slug=local.slug, max_content_chars=128, max_request_bytes=256,
    ))
    app.dependency_overrides[get_db_session] = lambda: db_session
    monkeypatch.setattr(injection, "load_horizon", lambda: lambda text: (2.0, 0.0))
    forward = AsyncMock()
    monkeypatch.setattr("app.gateway.protection.complete_chat", forward)
    with TestClient(app) as client:
        yield client, local.id, policy.id
    forward.assert_not_called()


def test_metadata_only_inspection(console, db_session, caplog):
    client, workspace, policy = console
    prompt = f"Email {EMAIL}"
    response = client.post(PATH, json={"prompt": prompt})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert result["decision"] == "redact"
    assert result["matched_policy_ids"] == [str(policy)]
    assert "[REDACTED:EMAIL_ADDRESS]" in result["sanitized_output"]
    assert any(f["category"] == "EMAIL_ADDRESS" for f in result["findings"])
    event = db_session.get(SecurityEvent, UUID(result["request_id"]))
    assert event.workspace_id == workspace and event.api_key_id is None
    assert result["source"] == event.source == "playground"
    assert result["stage_timings"] == event.stage_timings["stages"]
    assert "provider" not in result["stage_timings"]
    assert client.get("/api/v1/overview").json()["total_requests"] == 0
    page = client.get("/api/v1/requests?source=playground").json()
    assert page["items"][0]["request_id"] == result["request_id"]
    assert page["items"][0]["request_number"] == result["request_number"] == event.request_number == 1
    rows = db_session.scalars(select(DetectionFinding).where(DetectionFinding.event_id == event.id))
    stored = str(vars(event)) + str([vars(row) for row in rows])
    assert EMAIL not in response.text + stored + caplog.text
    assert result["sanitized_output"] not in stored


@pytest.mark.parametrize("prompt,action", [
    ("Summarize modular architecture boundaries.", "allow"), ("ghp_" + "Q" * 36, "block"),
])
def test_no_echo(console, prompt, action):
    client, _, _ = console
    response = client.post(PATH, json={"prompt": prompt})
    assert response.json()["decision"] == action
    assert response.json()["sanitized_output"] is None
    assert prompt not in response.text


@pytest.mark.parametrize("payload,status", [
    ({"prompt": " "}, 400), ({"prompt": EMAIL, "workspace_id": "other"}, 400),
    ({"prompt": "x" * 129}, 400), ({"prompt": "x" * 300}, 413),
])
def test_limits(console, payload, status):
    client, _, _ = console
    response = client.post(PATH, json=payload)
    assert response.status_code == status
    assert EMAIL not in response.text


def test_console_guard(console):
    client, _, _ = console
    for headers in ({"Authorization": "Bearer synthetic"}, {"Forwarded": "for=127.0.0.1"}):
        assert client.post(PATH, json={"prompt": EMAIL}, headers=headers).status_code == 403
    remote = TestClient(client.app, client=("203.0.113.1", 1234))
    assert remote.post(PATH, json={"prompt": EMAIL}).status_code == 403


@pytest.mark.parametrize("target", [
    "app.gateway.protection.inspect_content", "app.api.playground.redact_content",
    "app.api.playground.record_security_event",
])
def test_fail_closed(console, monkeypatch, caplog, target):
    client, _, _ = console

    def fail(*args):
        raise RuntimeError(EMAIL)

    monkeypatch.setattr(target, fail)
    response = client.post(PATH, json={"prompt": EMAIL})
    assert response.status_code == 503
    assert EMAIL not in response.text + caplog.text
    assert "sanitized_output" not in response.text
