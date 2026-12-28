import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import event

from app.config import Settings
from app.db.models import ProviderConfig, Workspace
from app.db.session import get_db_session
from app.detection.credentials import CredentialDetector
from app.detection import injection
from app.detection.pii import PIIDetector
from app.gateway.schemas import AssistantMessage, ChatChoice, ChatCompletionRequest, ChatCompletionResponse
from app.gateway.service import complete_chat
from app.main import create_app
from app.policies.configuration import create_policy
from app.policies.schemas import PolicyConfig
from app.providers.errors import ProviderRateLimited, ProviderTimeout, ProviderUnavailable
from app.providers.mock import MockProvider
from app.workspaces.keys import create_key, revoke_key

PATH = "/v1/chat/completions"
PEPPER = "synthetic-only-" * 3
PRIVATE = "synthetic-private-content-123"
MODEL = "mock-echo-v1"
BODY = {"model": MODEL, "messages": [{"role": "user", "content": PRIVATE}]}


@pytest.fixture
def client(db_session, monkeypatch):
    settings = Settings(env="test", default_model=MODEL, gateway_key_pepper=PEPPER)
    app = create_app(settings)
    app.dependency_overrides[get_db_session] = lambda: db_session
    monkeypatch.setattr(injection, "load_horizon", lambda: lambda text: (1.0, 0.0))
    with TestClient(app) as session:
        yield session


def provision(
    session,
    provider="mock",
    active=True,
    model=MODEL,
    policy: PolicyConfig | None = PolicyConfig(name="default-baseline"),
):
    workspace = Workspace(name="Synthetic", slug=str(uuid4()))
    session.add(workspace)
    session.flush()
    if provider:
        session.add(ProviderConfig(
            workspace_id=workspace.id, provider_type=provider, default_model=model, is_active=active,
        ))
    if policy is not None:
        create_policy(session, workspace.id, policy)
    key_id, token = create_key(session, workspace.id, "synthetic", PEPPER)
    return workspace.id, key_id, {"Authorization": f"Bearer {token}"}


def test_all_roles_inspected_before_provider(client, db_session, monkeypatch, caplog):
    _, _, headers = provision(
        db_session,
        policy=PolicyConfig(
            name="inspect-all-roles",
            credential={"action": "redact"},
            pii={"action": "allow"},
            injection={"action": "allow"},
        ),
    )
    seen = []
    findings = []
    original = injection.InjectionDetector.detect

    def collect(detector, source):
        findings.extend(original(detector, source))
        return findings

    def classify(text):
        seen.append(text)
        return (0.0, 0.0)

    detector = client.app.state.injection_scanner.service._registry.resolve("injection")
    monkeypatch.setattr(detector, "logits", classify)
    monkeypatch.setattr(injection.InjectionDetector, "detect", collect)
    texts = ["system example", "password=synthetic!123", "assistant example"]
    payload = {**BODY, "messages": [
        {"role": role, "content": text}
        for role, text in zip(("system", "user", "assistant"), texts, strict=True)
    ]}
    response = client.post(PATH, json=payload, headers=headers)
    assert response.status_code == 200
    assert seen == texts
    assert [f.message_index for f in findings] == [0, 1, 2]
    assert all(f.category == "PROMPT_INJECTION" and f.confidence == 0.5 for f in findings)
    assert all(text not in caplog.text + response.text + repr(findings) for text in texts)


@pytest.mark.parametrize("failure", ["unavailable", "error", "invalid", "timeout"])
def test_classifier_failure_never_calls_provider(client, db_session, monkeypatch, caplog, failure):
    from time import sleep

    _, _, headers = provision(db_session)
    scanner = client.app.state.injection_scanner
    def classify(text):
        if failure == "timeout":
            sleep(0.1)
            return (1, 0)
        if failure == "invalid":
            return (0, float("nan"))
        raise RuntimeError(text)

    if failure == "unavailable":
        monkeypatch.setattr(client.app.state, "injection_scanner", None)
    else:
        monkeypatch.setattr(scanner.service._registry.resolve("injection"), "logits", classify)
        scanner.timeout = 0.01
    call = AsyncMock()
    monkeypatch.setattr(MockProvider, "complete", call)
    response = client.post(PATH, json=BODY, headers=headers)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "inspection_failed"
    assert PRIVATE not in response.text + caplog.text
    call.assert_not_awaited()


def test_body_deadline_releases_capacity_without_forwarding(client, db_session, monkeypatch):
    from fastapi import Request

    _, _, headers = provision(db_session)
    call = AsyncMock()

    async def stalled(request):
        yield b"{"
        await asyncio.sleep(5)

    monkeypatch.setattr("app.api.chat.BODY_TIMEOUT_SECONDS", 0.01)
    monkeypatch.setattr(Request, "stream", stalled)
    monkeypatch.setattr(MockProvider, "complete", call)
    response = client.post(PATH, json=BODY, headers=headers)
    assert response.status_code == 408
    assert response.json()["error"]["code"] == "request_timeout"
    call.assert_not_awaited()
    assert client.app.state.inspection_capacity.admitted == 0


def test_mock_completion_does_not_store_or_log_prompt(client, db_session, caplog):
    _, _, headers = provision(db_session)
    caplog.set_level("DEBUG")

    def check_sql(conn, cursor, statement, parameters, context, executemany):
        assert PRIVATE not in statement and PRIVATE not in repr(parameters)

    connection = db_session.connection()
    event.listen(connection, "before_cursor_execute", check_sql)
    try:
        for _ in range(2):
            response = client.post(PATH, json=BODY, headers=headers)
            assert response.status_code == 200
            result = ChatCompletionResponse.model_validate(response.json())
            assert result.model == MODEL
            assert result.choices[0].message.content == "OK"
            assert PRIVATE not in response.text
        invalid = client.post(PATH, json={**BODY, "stream": True}, headers=headers)
        assert invalid.status_code == 400
        db_session.flush()
        assert PRIVATE not in caplog.text + invalid.text
    finally:
        event.remove(connection, "before_cursor_execute", check_sql)


def test_both_directions_redacted(client, db_session, monkeypatch, caplog):
    _, _, headers = provision(
        db_session,
        policy=PolicyConfig(
            name="redact-both",
            credential={"action": "redact"},
            pii={"action": "redact"},
        ),
    )
    email = "synthetic@example.org"
    token = "ghp_" + "Z" * 36
    payload = {**BODY, "messages": [
        {"role": "system", "content": "keep this"},
        {"role": "user", "content": f'password="Bearer {token}"'},
        {"role": "user", "content": f"Email {email}"},
    ]}
    call = AsyncMock(return_value=ChatChoice(
        index=0, finish_reason="stop",
        message=AssistantMessage(content=f"Email {email}\nBearer {token}"),
    ))
    monkeypatch.setattr(MockProvider, "complete", call)
    response = client.post(PATH, json=payload, headers=headers)
    assert response.status_code == 200
    call.assert_awaited_once()
    sent = call.await_args.args[0].messages
    assert [m.role for m in sent] == ["system", "user", "user"]
    assert [m.content for m in sent] == [
        "keep this", 'password="[REDACTED:PASSWORD]"', "Email [REDACTED:EMAIL_ADDRESS]",
    ]
    reply = response.json()["choices"][0]["message"]["content"]
    assert reply == "Email [REDACTED:EMAIL_ADDRESS]\nBearer [REDACTED:GITHUB_TOKEN]"
    assert all(value not in response.text + caplog.text for value in (token, email))


@pytest.mark.parametrize("detector", [PIIDetector, CredentialDetector])
@pytest.mark.parametrize("direction", ["request", "response"])
def test_required_inspection_failure(client, db_session, monkeypatch, caplog, detector, direction):
    _, _, headers = provision(db_session)
    original = detector.detect

    def fail(self, source):
        if source.direction == direction:
            raise RuntimeError(PRIVATE)
        return original(self, source)

    call = AsyncMock(return_value=ChatChoice(
        index=0, finish_reason="stop", message=AssistantMessage(content=PRIVATE),
    ))
    monkeypatch.setattr(detector, "detect", fail)
    monkeypatch.setattr(MockProvider, "complete", call)
    response = client.post(PATH, json=BODY, headers=headers)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "inspection_failed"
    assert call.await_count == (0 if direction == "request" else 1)
    assert PRIVATE not in response.text + caplog.text


def test_oversized_body_never_calls_provider(client, db_session, monkeypatch):
    _, _, headers = provision(db_session)
    call = AsyncMock()
    monkeypatch.setattr(MockProvider, "complete", call)
    oversized = "x" * (client.app.state.settings.max_request_bytes + 1)
    response = client.post(PATH, json={**BODY, "messages": [{"role": "user", "content": oversized}]},
                           headers=headers)
    assert response.status_code == 413
    call.assert_not_awaited()


def test_auth_precedes_validation(client, db_session):
    workspace_id, key_id, headers = provision(db_session)
    assert revoke_key(db_session, workspace_id, key_id)
    for auth in ({}, {"Authorization": "Bearer invalid"}, headers):
        response = client.post(PATH, json={**BODY, "stream": True}, headers=auth)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_api_key"


@pytest.mark.parametrize("config", [
    {"provider": None}, {"active": False}, {"provider": "groq"}, {"model": "other-model"},
])
def test_no_cross_workspace_fallback(client, db_session, config):
    allowed, _, first = provision(db_session)
    blocked, _, second = provision(db_session, **config)
    first["X-Workspace-ID"] = str(blocked)
    second["X-Workspace-ID"] = str(allowed)
    assert client.post(PATH, json=BODY, headers=first).status_code == 200
    response = client.post(PATH, json=BODY, headers=second)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_unavailable"
    assert PRIVATE not in response.text
    assert "groq" not in response.text


@pytest.mark.parametrize(("failure", "status", "code"), [
    (ProviderUnavailable, 503, "provider_unavailable"),
    (ConnectionError, 503, "provider_unavailable"),
    (ProviderRateLimited, 429, "provider_rate_limited"),
    (ProviderTimeout, 504, "provider_timeout"),
    (TimeoutError, 504, "provider_timeout"),
    (RuntimeError, 502, "provider_error"),
])
def test_provider_errors_are_private_and_not_retried(
    client, db_session, monkeypatch, caplog, failure, status, code
):
    _, _, headers = provision(db_session)
    credential = headers["Authorization"]
    call = AsyncMock(side_effect=failure(f"{PRIVATE} {credential}"))
    monkeypatch.setattr(MockProvider, "complete", call)
    caplog.set_level("DEBUG")
    response = client.post(PATH, json=BODY, headers=headers)
    call.assert_awaited_once()
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    assert error["type"] == ("rate_limit_error" if status == 429 else "server_error")
    for value in (PRIVATE, credential.split()[1]):
        assert value not in response.text + str(response.headers) + caplog.text


@pytest.mark.parametrize("choice", [
    None,
    {"message": PRIVATE},
    ChatChoice(index=0, message=AssistantMessage(content=PRIVATE + "\ud800"), finish_reason="stop"),
    ChatChoice(index=1, message=AssistantMessage(content=PRIVATE), finish_reason="stop"),
    ChatChoice.model_construct(
        index=0, finish_reason="stop",
        message=AssistantMessage.model_construct(role="user", content=PRIVATE),
    ),
])
def test_malformed_provider_output(client, db_session, monkeypatch, caplog, choice):
    _, _, headers = provision(db_session)
    call = AsyncMock(return_value=choice)
    monkeypatch.setattr(MockProvider, "complete", call)
    response = client.post(PATH, json=BODY, headers=headers)
    call.assert_awaited_once()
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "invalid_provider_response"
    assert PRIVATE not in response.text + caplog.text


def test_provider_deadline(client, db_session, monkeypatch):
    _, _, headers = provision(db_session)
    client.app.state.settings.provider_timeout_seconds = 0.01
    cancelled = False

    async def slow(request):
        nonlocal cancelled
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            cancelled = True
            raise

    call = AsyncMock(side_effect=slow)
    monkeypatch.setattr(MockProvider, "complete", call)
    response = client.post(PATH, json=BODY, headers=headers)
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "provider_timeout"
    assert cancelled
    call.assert_awaited_once()


def test_caller_cancellation_propagates():
    async def exercise():
        started = asyncio.Event()

        async def wait(request):
            started.set()
            await asyncio.sleep(5)

        provider = MockProvider()
        provider.complete = AsyncMock(side_effect=wait)
        body = ChatCompletionRequest.model_validate(BODY, context=Settings(default_model=MODEL))
        task = asyncio.create_task(complete_chat(provider, body, timeout_seconds=10))
        await asyncio.wait_for(started.wait(), timeout=1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        provider.complete.assert_awaited_once()

    asyncio.run(exercise())


@pytest.mark.parametrize("seconds", [0, -1, float("inf"), float("nan")])
def test_timeout_must_be_positive_and_finite(seconds):
    with pytest.raises(ValidationError):
        Settings(provider_timeout_seconds=seconds)


@pytest.mark.parametrize("messages,code", [
    ([{"role": "user", "content": "x" * 16385}], "message_too_long"),
    ([{"role": "user", "content": "hello"}] * 65, "too_many_messages"),
])
def test_limit_errors_say_what_to_do(client, db_session, messages, code):
    _, _, headers = provision(db_session)
    response = client.post(PATH, json={**BODY, "messages": messages}, headers=headers)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == code
    assert "xxxx" not in response.text


def test_token_limit_is_refused_with_guidance(client, db_session, monkeypatch):
    from app.detection.service import InputTooLong

    _, _, headers = provision(db_session)
    forward = AsyncMock()
    monkeypatch.setattr("app.gateway.protection.complete_chat", forward)

    def classify(text):
        raise InputTooLong("Input too long")

    detector = client.app.state.injection_scanner.service._registry.resolve("injection")
    monkeypatch.setattr(detector, "logits", classify)
    response = client.post(PATH, json=BODY, headers=headers)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "message_too_long"
    assert PRIVATE not in response.text
    forward.assert_not_called()
