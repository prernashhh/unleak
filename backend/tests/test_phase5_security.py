"""Phase 5E. Exercise real session teardown and committed workspace state."""

from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.db.models import DetectionFinding, SecurityEvent, Workspace
from app.db.seed import seed_default_workspace
from app.db.session import create_session_factory
from app.detection import injection
from app.gateway.schemas import AssistantMessage, ChatChoice
from app.main import create_app
from app.policies.configuration import update_workspace_policy
from app.policies.schemas import PolicyUpdate
from app.providers.mock import MockProvider
from app.workspaces.keys import create_key

CHAT = "/v1/chat/completions"
POLICIES = "/api/v1/policies"
EMAIL = "audit.fixture@example.org"
BODY = {"model": "mock-echo-v1", "messages": [{"role": "user", "content": "Hello"}]}


@pytest.fixture
def audit(test_database_url, test_engine, monkeypatch):
    settings = Settings(
        env="test", database_url=test_database_url, default_workspace_slug=uuid4().hex,
        gateway_key_pepper="synthetic-only-" * 3, default_provider="mock", default_model=BODY["model"],
    )
    factory = create_session_factory(test_engine)
    with factory.begin() as setup:
        seeded = seed_default_workspace(setup, settings)
        workspace = seeded.workspace.id
        _, token = create_key(setup, workspace, "fixture", settings.gateway_key_pepper.get_secret_value())
    monkeypatch.setattr(injection, "load_horizon", lambda: lambda text: (2.0, 0.0))
    try:
        with TestClient(create_app(settings), raise_server_exceptions=False) as client:
            yield client, factory, seeded, {"Authorization": f"Bearer {token}"}
    finally:
        with factory.begin() as cleanup:
            cleanup.delete(cleanup.get(Workspace, workspace))


def events(factory, seeded):
    with factory() as session:
        return list(session.scalars(select(SecurityEvent).where(
            SecurityEvent.workspace_id == seeded.workspace.id
        ).order_by(SecurityEvent.created_at)))


def test_commit_failure_withholds_completion(audit, monkeypatch):
    client, factory, seeded, headers = audit
    session = factory()
    commit = Mock(side_effect=RuntimeError("synthetic commit failure"))
    monkeypatch.setattr(session, "commit", commit)
    monkeypatch.setattr(client.app.state, "db_session_factory", lambda: session)
    response = client.post(CHAT, headers=headers, json=BODY)
    commit.assert_called_once()
    assert not events(factory, seeded)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "audit_unavailable"


def test_read_only_transaction_stops_before_provider(audit, monkeypatch):
    client, factory, seeded, headers = audit
    session = factory()
    session.execute(text("SET TRANSACTION READ ONLY"))
    monkeypatch.setattr(client.app.state, "db_session_factory", lambda: session)
    provider = AsyncMock(return_value=ChatChoice(
        index=0, message=AssistantMessage(content="OK"), finish_reason="stop",
    ))
    monkeypatch.setattr(MockProvider, "complete", provider)
    response = client.post(CHAT, headers=headers, json=BODY)
    assert response.status_code == 503
    assert not events(factory, seeded)
    assert provider.await_count == 0


@pytest.mark.parametrize("fail_final_commit", [False, True])
def test_durable_reservation_and_atomic_release(audit, monkeypatch, fail_final_commit):
    client, factory, seeded, headers = audit
    session = factory()
    monkeypatch.setattr(client.app.state, "db_session_factory", lambda: session)
    request_id = uuid4()
    monkeypatch.setattr("app.api.chat.uuid4", lambda: request_id)
    original_commit = session.commit
    commits = []
    calls = []

    def commit():
        commits.append(True)
        if fail_final_commit and len(commits) == 2:
            raise RuntimeError("synthetic final commit failure")
        original_commit()

    async def complete(self, request):
        calls.append(True)
        assert not session.in_transaction()
        reservation, = events(factory, seeded)
        assert reservation.id == request_id
        assert reservation.failure_reason == "audit_incomplete"
        assert reservation.decision == "error"
        return ChatChoice(index=0, message=AssistantMessage(content=EMAIL), finish_reason="stop")

    monkeypatch.setattr(session, "commit", commit)
    monkeypatch.setattr(MockProvider, "complete", complete)
    response = client.post(CHAT, json=BODY, headers=headers)
    assert len(commits) == 2
    assert EMAIL not in response.text
    event, = events(factory, seeded)
    assert event.id == request_id
    with factory() as reader:
        findings = list(reader.scalars(select(DetectionFinding).where(
            DetectionFinding.workspace_id == seeded.workspace.id,
            DetectionFinding.event_id == request_id,
        )))
    if fail_final_commit:
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "audit_unavailable"
        assert event.failure_reason == "audit_incomplete" and not findings
    else:
        assert response.status_code == 200
        assert event.decision == "redact" and event.failure_reason is None
        assert any(row.category == "EMAIL_ADDRESS" for row in findings)

    # A repeated internal ID must never dispatch an incomplete or completed request again.
    assert client.post(CHAT, json=BODY, headers=headers).status_code == 503
    assert len(calls) == 1 and len(events(factory, seeded)) == 1


def test_playground_commit_failure_withholds_preview(audit, monkeypatch):
    client, factory, seeded, _ = audit
    session = factory()
    monkeypatch.setattr(session, "commit", Mock(side_effect=RuntimeError("commit failed")))
    monkeypatch.setattr(client.app.state, "db_session_factory", lambda: session)
    response = client.post("/api/v1/playground/inspect", json={"prompt": EMAIL})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "audit_unavailable"
    assert "sanitized_output" not in response.text
    assert not events(factory, seeded)


def test_inflight_snapshot_and_next_request_after_policy_change(audit, monkeypatch):
    client, factory, seeded, headers = audit

    async def complete(self, request):
        with factory.begin() as writer:
            writer.execute(text("SET LOCAL lock_timeout = '2s'"))
            update_workspace_policy(
                writer, seeded.workspace.id, seeded.default_policy.id,
                PolicyUpdate(pii={"action": "block"}),
            )
        return ChatChoice(index=0, message=AssistantMessage(content=EMAIL), finish_reason="stop")

    monkeypatch.setattr(MockProvider, "complete", complete)
    first = client.post(CHAT, headers=headers, json=BODY)
    assert first.status_code == 200 and "[REDACTED:EMAIL_ADDRESS]" in first.text
    second = client.post(CHAT, headers=headers, json=BODY)
    assert second.status_code == 403
    assert EMAIL not in first.text + second.text
    assert [e.decision for e in events(factory, seeded)] == ["redact", "block"]


def test_overlapping_policy_writers_serialize(audit):
    _, factory, seeded, _ = audit
    args = (seeded.workspace.id, seeded.default_policy.id)
    with factory.begin() as first:
        update_workspace_policy(first, *args, PolicyUpdate(priority=10))
        with pytest.raises(OperationalError) as blocked, factory.begin() as second:
            second.execute(text("SET LOCAL lock_timeout = '150ms'"))
            update_workspace_policy(second, *args, PolicyUpdate(priority=20))
        assert blocked.value.orig.sqlstate == "55P03"


def test_lower_configured_threshold_is_effective(audit, monkeypatch):
    client, factory, seeded, headers = audit
    with factory.begin() as writer:
        update_workspace_policy(
            writer, seeded.workspace.id, seeded.default_policy.id,
            PolicyUpdate(injection={"threshold": 0.4}),
        )
    detector = client.app.state.injection_scanner.service._registry.resolve("injection")
    # Class-1 probability ~0.45, above the configured block threshold.
    monkeypatch.setattr(detector, "logits", lambda _: (0.2, 0.0))
    response = client.post(CHAT, headers=headers, json=BODY)
    assert response.status_code == 403
    assert events(factory, seeded)[0].decision == "block"


def test_console_rejects_untrusted_browser_origin(audit):
    client, _, _, _ = audit
    response = client.get(POLICIES, headers={"Origin": "https://untrusted.invalid"})
    assert "access-control-allow-origin" not in response.headers
    assert response.status_code == 403


def test_policy_validation_does_not_echo_unknown_input(audit):
    client, _, _, _ = audit
    response = client.post(POLICIES, json={"name": "synthetic", "extra": EMAIL})
    assert response.status_code == 422
    assert EMAIL not in response.text


def test_playground_never_echoes_policy_allowed_text(audit, caplog):
    client, factory, seeded, _ = audit
    with factory.begin() as writer:
        update_workspace_policy(
            writer, seeded.workspace.id, seeded.default_policy.id,
            PolicyUpdate(pii={"action": "allow"}, credential={"action": "redact"}),
        )
    token = "ghp_" + "Q" * 36
    result = client.post("/api/v1/playground/inspect", json={"prompt": f"{EMAIL} {token}"})
    assert result.status_code == 200 and "[REDACTED:" in result.json()["sanitized_output"]
    event, = events(factory, seeded)
    assert event.source == "playground"
    for value in (EMAIL, token):
        assert value not in result.text + caplog.text + str(vars(event))
