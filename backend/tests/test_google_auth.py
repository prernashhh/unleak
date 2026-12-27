"""Run the real OAuth client against a synthetic Google transport only."""

import base64
import hashlib
import socket
from datetime import UTC, datetime, timedelta
from time import time
from urllib.parse import parse_qs, urlsplit

import httpx2 as httpx
import httpx as legacy_httpx
import pytest
from fastapi.testclient import TestClient
from joserfc import jwt
from joserfc.jwk import RSAKey
from sqlalchemy import func, select, update
from sqlalchemy.orm import sessionmaker

from app.api.google import FLOW, SESSION, TOKEN, KEYS
from app.config import Settings
from app.console_identity import GOOGLE_ISSUER, token_digest
from app.db.models import ConsoleSession, OAuthAttempt, PasswordCredential, User
from app.main import create_app

START = "/api/v1/auth/google/start"
CALLBACK = "/api/v1/auth/google/callback"
BASE = "http://localhost:8000"
ORIGIN = {"Origin": "http://localhost:5173"}
CROSS = {"Sec-Fetch-Site": "cross-site"}
SECRET = "synthetic-client-secret"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail("Unexpected outbound connection")

    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(legacy_httpx.HTTPTransport, "handle_request", deny)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", deny)


@pytest.fixture(scope="module")
def signing_key():
    return RSAKey.generate_key(2048, parameters={"kid": "fixture"})


@pytest.fixture
def flow(db_session, signing_key, monkeypatch):
    settings = Settings(env="test", console_auth="google", GOOGLE_CLIENT_ID="fixture",
                        GOOGLE_CLIENT_SECRET=SECRET, console_session_pepper="p"*64,
                        cors_origins=[ORIGIN["Origin"]])
    app = create_app(settings)
    app.state.db_session_factory = sessionmaker(
        bind=db_session.connection(), join_transaction_mode="create_savepoint",
    )
    client = TestClient(app, base_url=BASE, follow_redirects=False)
    calls = []
    claims = dict(iss=GOOGLE_ISSUER, aud="fixture", iat=int(time()), exp=int(time())+600,
                  email="private@example.test", sub="synthetic", email_verified=True)

    def transport(req):
        calls.append(req)
        if str(req.url) == KEYS:
            return httpx.Response(200, json={"keys": [signing_key.as_dict(private=False)]}, request=req)
        assert str(req.url) == TOKEN
        signed = jwt.encode({"alg": "RS256", "kid": "fixture"}, claims, signing_key)
        return httpx.Response(200, json={"access_token": "synthetic-access",
                                        "token_type": "Bearer", "id_token": signed}, request=req)

    from app.api import google
    real_client = google.oauth_client
    monkeypatch.setattr(google, "oauth_client", lambda settings: real_client(
        settings, transport=httpx.MockTransport(transport),
    ))
    return client, claims, calls


def begin(flow):
    client, claims, _ = flow
    result = client.post(START, headers=ORIGIN)
    assert result.status_code == 303
    assert "HttpOnly" in result.headers["set-cookie"]
    url = urlsplit(result.headers["location"])
    assert url.hostname == "accounts.google.com"
    params = parse_qs(url.query)
    assert params["scope"] == ["openid email"]
    assert params["redirect_uri"] == [BASE + CALLBACK]
    assert params["code_challenge_method"] == ["S256"]
    verifier = client.cookies[FLOW]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    assert params["code_challenge"] == [challenge.decode().rstrip("=")]
    claims["nonce"] = params["nonce"][0]
    return {"state": params["state"][0], "code": "synthetic-private-code"}


def test_shared_start_budget_survives_app_recreation(flow, monkeypatch):
    from app import rate_limits
    from app.rate_limits import hit

    client, _, calls = flow
    factory = client.app.state.db_session_factory
    settings = client.app.state.settings
    now = datetime.now(UTC)

    class Clock(datetime):
        @staticmethod
        def now(zone):
            return now

    monkeypatch.setattr(rate_limits, "datetime", Clock)
    for _ in range(29):
        assert hit(factory, settings, "oauth:start", "server", 30, timedelta(minutes=15))
    begin(flow)
    second = create_app(settings)
    second.state.db_session_factory = factory
    response = TestClient(second, base_url=BASE).post(START, headers=ORIGIN)
    assert response.status_code == 429 and not calls


def test_success_and_replay(flow, db_session, caplog):
    client, claims, calls = flow
    params = begin(flow)
    verifier = client.cookies[FLOW]
    response = client.get(CALLBACK, params=params, headers=CROSS)
    assert response.status_code == 303
    assert response.headers["location"] == ORIGIN["Origin"] + "/overview"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert FLOW not in client.cookies
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=lax" in response.headers["set-cookie"]
    assert "Domain=" not in response.headers["set-cookie"]
    assert len(calls) == 2
    assert "authorization" not in calls[1].headers
    form = parse_qs(calls[0].content.decode())
    assert form["code_verifier"] == [verifier]
    assert form["redirect_uri"] == [BASE + CALLBACK]
    assert form["client_secret"] == [SECRET]
    raw = client.cookies[SESSION]
    row = db_session.scalars(select(ConsoleSession)).one()
    assert row.token_digest == token_digest(client.app.state.settings, "session", raw)
    assert db_session.get(User, row.user_id).subject == claims["sub"]
    client.cookies.set(FLOW, verifier, domain="localhost.local")
    assert client.get(CALLBACK, params=params, headers=CROSS).status_code == 400
    assert len(calls) == 2
    for value in [raw, SECRET, verifier, claims["email"], params["code"], params["state"]]:
        assert value not in caplog.text + response.text + response.headers["location"]
    assert client.get("/api/v1/overview").status_code == 200
    assert client.get("/api/v1/session").json()["workspace_id"] == str(row.workspace_id)


@pytest.mark.parametrize("invalid", [
    {"iss": "https://example.test"}, {"aud": "another"}, {"azp": "another"},
    {"aud": ["fixture", "another"]}, {"iat": 9999999999}, {"exp": 1},
    {"email_verified": False}, {"nonce": "n"*43}, {"sub": ""},
])
def test_invalid_identity(flow, invalid, db_session):
    client, claims, _ = flow
    params = begin(flow)
    claims.update(invalid)
    result = client.get(CALLBACK, params=params)
    assert result.status_code == 400
    assert result.json() == {"error": "sign_in_failed"}
    assert SESSION not in client.cookies and FLOW not in client.cookies
    assert db_session.scalar(select(User)) is None


@pytest.mark.parametrize("case", ["missing", "binding", "duplicate", "expired", "cancel", "state"])
def test_invalid_attempt(flow, case, db_session):
    client, _, calls = flow
    params = begin(flow)
    if case == "missing":
        client.cookies.clear()
    elif case == "binding":
        begin(flow)
    elif case == "duplicate":
        params["state"] = [params["state"]]*2
    elif case == "expired":
        db_session.execute(update(OAuthAttempt).values(
            issued_at=OAuthAttempt.issued_at - timedelta(minutes=6),
            expires_at=OAuthAttempt.expires_at - timedelta(minutes=6),
        ))
    elif case == "cancel":
        params["error"] = "access_denied"
    else:
        params["state"] = "a"*43
    assert client.get(CALLBACK, params=params).status_code == 400
    assert calls == [] and FLOW not in client.cookies


def test_boundaries(flow):
    client, _, calls = flow
    for headers in [{}, {"Origin": "null"}, {"Origin": "https://example.test"},
                    {**ORIGIN, "Host": "127.0.0.1:8000"}, {**ORIGIN, "Forwarded": "secret"}]:
        assert client.post(START, headers=headers).status_code == 403
    assert client.get("/api/v1/overview", headers=CROSS).status_code == 403
    assert client.post(CALLBACK, headers=CROSS).status_code == 403
    assert client.get(CALLBACK, headers={"Origin": "null"}).status_code == 403
    cors = client.options(START, headers={**ORIGIN, "Access-Control-Request-Method": "POST"})
    assert cors.headers["access-control-allow-origin"] == ORIGIN["Origin"]
    assert cors.headers["access-control-allow-credentials"] == "true"
    assert not calls


def test_cancelled_navigation_returns_only_fixed_error(flow):
    client, _, calls = flow
    params = begin(flow)
    params.update(error="access_denied", error_description="private", next="https://example.test")
    result = client.get(CALLBACK, params=params, headers={**CROSS, "Sec-Fetch-Mode": "navigate"})
    assert result.status_code == 303
    assert result.headers["location"] == ORIGIN["Origin"] + "/sign-in?error=oauth"
    assert FLOW not in client.cookies and not calls


def test_prototype_password_routes_are_gone(flow):
    client, _, calls = flow
    body = {"email": "fixture@example.test", "password": "synthetic testing password 82"}
    for method in ("POST", "PUT"):
        response = client.request(method, "/api/v1/auth/password", headers=ORIGIN, json=body)
        assert response.status_code == 404
        assert SESSION not in client.cookies
    assert not calls


@pytest.mark.parametrize("failure", ["signature", "network"])
def test_provider_error(flow, monkeypatch, failure, caplog, signing_key):
    client, _, _ = flow
    params = begin(flow)

    def fail(req):
        if failure == "network":
            raise httpx.ConnectError(SECRET)
        if str(req.url) == KEYS:
            return httpx.Response(200, json={"keys": [signing_key.as_dict(private=False)]})
        forged = jwt.encode({"alg": "RS256", "kid": "fixture"}, flow[1],
                            RSAKey.generate_key(2048))
        return httpx.Response(200, json={"access_token": "mock", "id_token": forged})

    monkeypatch.setattr(httpx.MockTransport, "handle_request", lambda self, req: fail(req))
    result = client.get(CALLBACK, params=params)
    assert result.status_code == (400 if failure == "signature" else 503)
    assert SECRET not in result.text + caplog.text
    assert SESSION not in client.cookies


def test_disabled_and_incomplete():
    local = TestClient(create_app(Settings(env="test")), base_url=BASE)
    assert local.post(START, headers=ORIGIN).status_code == 404
    assert local.get(CALLBACK, headers=CROSS).status_code == 403
    with pytest.raises(RuntimeError):
        create_app(Settings(console_auth="google", GOOGLE_CLIENT_SECRET=""))


def test_test_mode_cannot_use_live_transport():
    from app.api.google import oauth_client

    with pytest.raises(RuntimeError):
        oauth_client(Settings(env="test"))


def test_rotation_and_cors_scope(flow, db_session):
    client, _, _ = flow
    for _ in range(2):
        assert client.get(CALLBACK, params=begin(flow)).status_code == 303
    rows = db_session.scalars(select(ConsoleSession)).all()
    assert len(rows) == 2 and sum(row.revoked_at is None for row in rows) == 1
    gateway = client.options("/v1/chat/completions", headers={
        **ORIGIN, "Access-Control-Request-Method": "POST",
    })
    assert "access-control-allow-credentials" not in gateway.headers


def test_private_callback_scope_and_store_failure(flow, monkeypatch):
    client, _, calls = flow
    params = begin(flow)
    scopes = []
    app = client.app

    async def observe(scope, receive, send):
        scopes.append(scope)
        await app(scope, receive, send)

    def unavailable():
        raise RuntimeError(SECRET)

    monkeypatch.setattr(app.state.db_session_factory, "begin", unavailable)
    probe = TestClient(observe, base_url=BASE, cookies={FLOW: client.cookies[FLOW]})
    result = probe.get(CALLBACK, params=params)
    assert result.status_code == 503 and SECRET not in result.text
    assert scopes[0]["query_string"] == b""
    assert result.headers["cache-control"] == "no-store"
    assert not calls and SESSION not in result.cookies


@pytest.mark.parametrize("navigate", [False, True])
def test_password_account_is_never_linked_by_email(flow, db_session, navigate):
    client, claims, _ = flow
    user = User(email=claims["email"], last_login_at=datetime.now(UTC))
    db_session.add(user)
    db_session.flush()
    db_session.add(PasswordCredential(
        user_id=user.id, login_email=claims["email"], password_hash="$argon2id$synthetic",
    ))
    db_session.commit()
    params = begin(flow)
    headers = {**CROSS, "Sec-Fetch-Mode": "navigate"} if navigate else CROSS
    result = client.get(CALLBACK, params=params, headers=headers)
    if navigate:
        assert result.headers["location"] == ORIGIN["Origin"] + "/sign-in?error=password_account"
    else:
        assert result.status_code == 400
    assert SESSION not in client.cookies
    assert db_session.scalar(select(func.count()).select_from(User)) == 1
