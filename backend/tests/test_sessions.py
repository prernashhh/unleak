"""Session and workspace authorization against transactional PostgreSQL fixtures."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.api.sessions import SESSION, issue_session
from app.config import Settings
from app.console_identity import GOOGLE_ISSUER, provision_google_identity
from app.db.models import ApiKey, ConsoleSession, Policy, User, WorkspaceMember
from app.detection.injection import InjectionScanner
from app.main import create_app
from app.workspaces.keys import authenticate, create_key, key_digest

INFO = "/api/v1/session"
KEYS = "/api/v1/api-keys"
SWITCH = INFO + "/workspace"
POLICIES = "/api/v1/policies"
PLAY = "/api/v1/playground/inspect"
ORIGIN = "http://localhost:5173"
BASE = "http://localhost:8000"
PEPPER = "synthetic-gateway-" * 3


@pytest.fixture
def console(db_session):
    settings = Settings(
        env="test", console_auth="google", GOOGLE_CLIENT_ID="fixture",
        GOOGLE_CLIENT_SECRET="synthetic", console_session_pepper="p"*64,
        gateway_key_pepper=PEPPER, cors_origins=[ORIGIN],
    )
    app = create_app(settings)
    app.state.db_session_factory = sessionmaker(
        bind=db_session.connection(), join_transaction_mode="create_savepoint",
    )
    client = TestClient(app, base_url=BASE)
    first, other = [
        provision_google_identity(db_session, issuer=GOOGLE_ISSUER, subject=uuid4().hex,
                                  email="user@example.test", email_verified=True)
        for _ in range(2)
    ]
    raw = issue_session(db_session, settings, first.user_id, first.workspace_id,
                        datetime.now(UTC) - timedelta(minutes=5))
    db_session.flush()
    client.cookies.set(SESSION, raw, domain="localhost.local")
    return client, first, other


def headers(client):
    return {"Origin": ORIGIN, "X-Sieve-CSRF": client.get(INFO).json()["csrf_token"]}


def test_owner_key_lifecycle(console, db_session, caplog):
    client, first, other = console
    auth = headers(client)
    foreign, _ = create_key(db_session, other.workspace_id, "private", PEPPER)
    assert client.delete(f"{KEYS}/{foreign}", headers=auth).status_code == 404
    assert client.get(KEYS).json() == []
    expires = datetime.now(UTC) + timedelta(days=1)
    response = client.post(KEYS, headers=auth, json={
        "name": "  Build service  ", "expires_at": expires.isoformat(),
    })
    assert response.status_code == 201 and response.headers["cache-control"] == "no-store"
    token = response.json()["key"]
    key_id = UUID(response.json()["id"])
    row = db_session.get(ApiKey, key_id)
    assert row.workspace_id == first.workspace_id and row.expires_at == expires
    assert row.key_hash == key_digest(token, PEPPER)
    assert token not in repr(vars(row))
    assert authenticate(db_session, token, PEPPER).api_key_id == key_id
    listing = client.get(KEYS)
    assert listing.headers["cache-control"] == "no-store"
    assert token not in listing.text and row.key_hash not in listing.text
    assert [item["name"] for item in listing.json()] == ["Build service"]
    assert client.post(KEYS, headers=auth, json={"name": token}).status_code == 422
    path = f"{KEYS}/{key_id}"
    assert client.delete(path).status_code == 403
    assert client.delete(path, headers=auth).status_code == 204
    assert client.delete(path, headers=auth).status_code == 404
    assert client.get(KEYS).json()[0]["revoked_at"]
    assert authenticate(db_session, token, PEPPER) is None
    assert token not in caplog.text


@pytest.mark.parametrize("role", ["viewer", "editor"])
def test_keys_require_owner(console, db_session, role):
    client, first, _ = console
    key, _ = create_key(db_session, first.workspace_id, "private", PEPPER)
    db_session.get(WorkspaceMember, (first.workspace_id, first.user_id)).role = role
    db_session.flush()
    auth = headers(client)
    assert client.get(KEYS).status_code == 403
    assert client.post(KEYS, headers=auth, json={"name": "test"}).status_code == 403
    assert client.delete(f"{KEYS}/{key}", headers=auth).status_code == 403


def test_key_validation_and_expiry(console, db_session):
    client, _, other = console
    auth = headers(client)
    for invalid in ({"name": " "}, {"name": "x"*121}, {"workspace_id": str(other.workspace_id)},
                    {"expires_at": "2020-01-01T00:00:00Z"}, {"expires_at": "2099-01-01T10:00"}):
        assert client.post(KEYS, headers=auth, json={"name": "test", **invalid}).status_code == 422
    for bad in ({"Origin": ORIGIN}, {**auth, "Origin": "null"}, {**auth, "X-Sieve-CSRF": "bad"}):
        assert client.post(KEYS, headers=bad, json={"name": "test"}).status_code == 403
    assert client.get(KEYS).json() == []
    result = client.post(KEYS, headers=auth, json={"name": "temporary"}).json()
    row = db_session.get(ApiKey, UUID(result["id"]))
    assert row.expires_at is None
    row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.flush()
    assert authenticate(db_session, result["key"], PEPPER) is None
    client.cookies.clear()
    assert client.get(KEYS).status_code == 401


def test_logout_and_replay(console, db_session):
    client, first, _ = console
    raw = client.cookies[SESSION]
    info = client.get(INFO)
    assert info.headers["cache-control"] == "no-store"
    assert info.json()["workspace_id"] == str(first.workspace_id)
    assert info.json()["email"] == "user@example.test"
    assert info.json()["workspace_name"] == "Personal workspace"
    assert raw not in info.text
    assert client.delete(INFO).status_code == 403
    response = client.delete(INFO, headers=headers(client))
    assert response.status_code == 204 and SESSION not in client.cookies
    assert "Max-Age=0" in response.headers["set-cookie"]
    client.cookies.set(SESSION, raw, domain="localhost.local")
    assert client.get(INFO).status_code == 401
    assert db_session.scalar(select(ConsoleSession.revoked_at)) is not None


@pytest.mark.parametrize("cause", ["expired", "idle", "inactive", "removed", "revoked"])
def test_revocation(console, db_session, cause):
    client, first, _ = console
    row = db_session.scalar(select(ConsoleSession))
    now = datetime.now(UTC)
    if cause == "expired":
        row.issued_at = now - timedelta(hours=12)
        row.idle_expires_at = row.absolute_expires_at = now
    elif cause == "idle":
        row.issued_at = row.last_seen_at = now - timedelta(minutes=30)
        row.idle_expires_at = now
        row.absolute_expires_at = row.issued_at + timedelta(hours=12)
    elif cause == "inactive":
        user = db_session.get(User, first.user_id)
        user.is_active = False
        db_session.flush()
        user.is_active = True
    elif cause == "removed":
        db_session.delete(db_session.get(WorkspaceMember, (first.workspace_id, first.user_id)))
    else:
        row.revoked_at = now
    db_session.flush()
    for path in (INFO, POLICIES, "/api/v1/events", "/api/v1/overview", "/api/v1/requests"):
        result = client.get(path)
        assert result.status_code == 401 and "www-authenticate" not in result.headers


def test_switch_rotates_and_keeps_deadline(console, db_session):
    client, first, other = console
    old = client.cookies[SESSION]
    auth = headers(client)
    target = {"workspace_id": str(other.workspace_id)}
    old_info = client.get(INFO).json()
    assert client.post(SWITCH, json=target, headers=auth).status_code == 404
    assert client.cookies[SESSION] == old
    db_session.add(WorkspaceMember(user_id=first.user_id, workspace_id=other.workspace_id,
                                   role="viewer"))
    db_session.flush()
    assert client.post(SWITCH, json=target).status_code == 403
    assert client.post(SWITCH, json=target, headers=auth).status_code == 204
    assert client.cookies[SESSION] != old
    info = client.get(INFO).json()
    assert info["workspace_id"] == target["workspace_id"] and info["role"] == "viewer"
    assert info["absolute_expires_at"] == old_info["absolute_expires_at"]
    assert info["csrf_token"] != old_info["csrf_token"]
    assert client.delete(INFO, headers=auth).status_code == 403
    client.cookies.set(SESSION, old, domain="localhost.local")
    assert client.get(INFO).status_code == 401


@pytest.mark.parametrize("role", ["owner", "editor", "viewer"])
def test_policy_permissions(console, db_session, role):
    client, first, other = console
    auth = headers(client)
    db_session.get(WorkspaceMember, (first.workspace_id, first.user_id)).role = role
    db_session.flush()
    foreign = db_session.scalar(select(Policy.id).filter_by(workspace_id=other.workspace_id))
    policy = client.get(POLICIES).json()[0]
    assert policy["id"] != str(foreign)
    assert client.get(f"{POLICIES}/{foreign}").status_code == 404
    denied = role == "viewer"
    assert client.delete(f"{POLICIES}/{foreign}", headers=auth).status_code == (403 if denied else 404)
    result = client.post(POLICIES, headers=auth, json={"name": "Another policy"})
    assert result.status_code == (403 if denied else 201)
    path = POLICIES + "/" + (policy if denied else result.json())["id"]
    for method in ("PUT", "PATCH"):
        response = client.request(method, path, json={"name": "Changed policy"}, headers=auth)
        assert response.status_code == (403 if denied else 200)
    assert client.delete(path, headers=auth).status_code == (403 if denied else 204)


def test_viewer_playground_and_foreign_events(console, db_session, monkeypatch):
    client, first, other = console
    db_session.get(WorkspaceMember, (first.workspace_id, first.user_id)).role = "viewer"
    db_session.add(WorkspaceMember(user_id=first.user_id, workspace_id=other.workspace_id,
                                   role="owner"))
    db_session.flush()
    monkeypatch.setattr("app.detection.injection.load_horizon", lambda: lambda text: (2.0, 0.0))
    scanner = InjectionScanner(1, 5)
    client.app.state.injection_scanner = scanner
    try:
        body = {"prompt": "Summarize this example."}
        assert client.post(PLAY, json=body).status_code == 403
        result = client.post(PLAY, headers=headers(client), json=body)
        assert result.status_code == 200
        event = result.json()["request_id"]
        assert client.get("/api/v1/events/" + event).status_code == 200
        assert client.post(SWITCH, headers=headers(client),
                           json={"workspace_id": str(other.workspace_id)}).status_code == 204
        for name in ("events", "requests"):
            path = "/api/v1/" + name
            assert client.get(path).json()["items"] == []
            assert client.get(path + "/" + event).status_code == 404
    finally:
        scanner.close()


def test_csrf_and_credentials(console, db_session):
    client, first, _ = console
    auth = headers(client)
    for bad in ({"Origin": ORIGIN}, {"X-Sieve-CSRF": auth["X-Sieve-CSRF"]},
                {**auth, "Origin": "null"}, {**auth, "Origin": "https://example.test"},
                {**auth, "X-Sieve-CSRF": "wrong"}):
        assert client.post(POLICIES, headers=bad, json={"name": "Rejected"}).status_code == 403
    _, key = create_key(db_session, first.workspace_id, "synthetic", PEPPER)
    assert client.get(INFO, headers={"Authorization": "Bearer " + key}).status_code == 403
    chat = "/v1/chat/completions"
    assert client.post(chat).status_code == 401
    assert client.post(chat, headers={"Authorization": "Bearer " + client.cookies[SESSION]}).status_code == 401
    client.cookies.set(SESSION, key, domain="localhost.local")
    assert client.get(INFO).status_code == 401


def test_store_failure(console, monkeypatch):
    client, _, _ = console

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic-private")

    monkeypatch.setattr("sqlalchemy.orm.Session.scalar", fail)
    result = client.get(INFO)
    assert result.status_code == 503 and "synthetic-private" not in result.text


def test_failed_commit_never_releases_session(console, monkeypatch):
    client, first, _ = console
    auth = headers(client)

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic-private")

    monkeypatch.setattr("sqlalchemy.orm.Session.commit", fail)
    for result in (client.get(INFO), client.delete(INFO, headers=auth),
                   client.post(SWITCH, headers=auth, json={"workspace_id": str(first.workspace_id)})):
        assert result.status_code == 503
        assert "set-cookie" not in result.headers
        assert "synthetic-private" not in result.text and "csrf_token" not in result.text


def test_idle_renewal_and_ambiguous_credentials(console, db_session):
    client, _, _ = console
    original = db_session.scalar(select(ConsoleSession))
    response = client.get(INFO)
    body = response.json()
    assert datetime.fromisoformat(body["idle_expires_at"]) > original.idle_expires_at
    assert datetime.fromisoformat(body["absolute_expires_at"]) == original.absolute_expires_at
    raw = client.cookies[SESSION]
    duplicate = {"Cookie": f"{SESSION}=invalid; {SESSION}={raw}"}
    assert client.get(INFO, headers=duplicate).status_code == 401
    csrf = ("X-Sieve-CSRF", body["csrf_token"])
    assert client.delete(INFO, headers=[("Origin", ORIGIN), csrf, csrf]).status_code == 403
