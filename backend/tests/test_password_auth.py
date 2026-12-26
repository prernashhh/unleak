"""Registration, verification, login and limits with a recording mailer and no network."""

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import sessionmaker

from app.api import password as password_api
from app.api.sessions import SESSION
from app.config import Settings
from app.console_identity import (
    GOOGLE_ISSUER, PasswordAccountExists, provision_google_identity,
)
from app.db.models import (
    ApiKey, ConsoleSession, PasswordCredential, PendingRegistration, Policy, ProviderConfig,
    RateLimit, User, WorkspaceMember,
)
from app.mail import ResendMailer, create_mailer
from app.main import create_app
from app.rate_limits import hit

BASE = "http://localhost:8000"
ORIGIN = {"Origin": "http://localhost:5173"}
EMAIL = "member@example.test"
PASSWORD = "synthetic orchard lantern 41"
OTHER = "another synthetic passphrase 93"


class Outbox:
    def __init__(self):
        self.messages = []

    def send(self, to, subject, text):
        self.messages.append((to, subject, text))

    def token(self, index=-1):
        return re.search(r"/verify-email#token=([A-Za-z0-9_-]{43})", self.messages[index][2]).group(1)


def google_settings(**extra):
    return Settings(**{
        "env": "test", "console_auth": "google", "password_auth_enabled": True,
        "GOOGLE_CLIENT_ID": "fixture", "GOOGLE_CLIENT_SECRET": "synthetic-client-secret",
        "console_session_pepper": "p" * 64, "cors_origins": [ORIGIN["Origin"]], **extra,
    })


def make_client(factory, **extra):
    app = create_app(google_settings(**extra))
    app.state.db_session_factory = factory
    app.state.mailer = Outbox()
    return TestClient(app, base_url=BASE, follow_redirects=False), app.state.mailer


@pytest.fixture
def factory(db_session):
    return sessionmaker(bind=db_session.connection(), join_transaction_mode="create_savepoint")


@pytest.fixture
def console(factory):
    return make_client(factory)


def post(client, path, body, headers=ORIGIN):
    return client.post("/api/v1/auth/" + path, json=body, headers=headers)


def register(client, email=EMAIL, password=PASSWORD):
    return post(client, "register", {"email": email, "password": password})


def verify(client, token, password=PASSWORD):
    return post(client, "verify-email", {"token": token, "password": password})


def login(client, email=EMAIL, password=PASSWORD):
    return post(client, "login", {"email": email, "password": password})


def signup(client, outbox, email=EMAIL, password=PASSWORD):
    assert register(client, email, password).status_code == 202
    assert verify(client, outbox.token(), password).status_code == 204


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


def test_full_journey_reuses_sessions_and_workspaces(console, db_session):
    client, outbox = console
    result = register(client, "  Member@Example.TEST ")
    assert (result.status_code, result.json()) == (202, {"status": "check_email"})
    assert result.headers["cache-control"] == "no-store"
    # Nothing but the pending row exists before verification.
    for model in (User, WorkspaceMember, PasswordCredential, ConsoleSession):
        assert count(db_session, model) == 0
    assert login(client).status_code == 401 and SESSION not in client.cookies
    [(to, _, _)] = outbox.messages
    assert to == EMAIL

    token = outbox.token()
    assert verify(client, token).status_code == 204
    assert SESSION not in client.cookies
    assert client.get("/api/v1/overview").status_code == 401
    assert verify(client, token).status_code == 400, "single use"
    user = db_session.scalars(select(User)).one()
    assert (user.issuer, user.subject, user.email) == (None, None, EMAIL)
    member = db_session.scalars(select(WorkspaceMember)).one()
    assert (member.user_id, member.role) == (user.id, "owner")
    assert db_session.scalars(select(ProviderConfig.provider_type).where(
        ProviderConfig.workspace_id == member.workspace_id)).all() == ["mock"]
    assert db_session.scalar(select(func.count()).select_from(Policy).where(
        Policy.workspace_id == member.workspace_id)) == 1
    assert count(db_session, ApiKey) == 0 and count(db_session, PendingRegistration) == 0

    result = login(client, "MEMBER@example.test")
    assert result.status_code == 204
    cookie = result.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Domain=" not in cookie
    session = client.get("/api/v1/session").json()
    assert (session["email"], session["role"]) == (EMAIL, "owner")
    assert client.get("/api/v1/overview").status_code == 200
    first = client.cookies[SESSION]
    assert login(client).status_code == 204 and client.cookies[SESSION] != first
    assert count(db_session, ConsoleSession) == 2
    assert db_session.scalar(select(func.count()).select_from(ConsoleSession)
                             .where(ConsoleSession.revoked_at.is_(None))) == 1
    csrf = client.get("/api/v1/session").json()["csrf_token"]
    assert client.delete("/api/v1/session", headers=ORIGIN).status_code == 403
    assert client.delete("/api/v1/session",
                         headers={**ORIGIN, "X-Sieve-CSRF": csrf}).status_code == 204
    assert client.get("/api/v1/session").status_code == 401


def test_register_and_login_do_not_reveal_accounts(console, db_session):
    client, outbox = console
    signup(client, outbox)
    provision_google_identity(db_session, issuer=GOOGLE_ISSUER, subject="google-only",
                              email="Google@Example.test", email_verified=True)
    db_session.commit()
    before = count(db_session, User)
    fresh = register(client, "new@example.test")
    for email in (EMAIL, "google@example.test"):
        taken = register(client, email, OTHER)
        assert (taken.status_code, taken.json()) == (fresh.status_code, fresh.json())
        assert outbox.messages[-1][1] == "Unleak sign-up attempt"
        assert "#token=" not in outbox.messages[-1][2]
    assert count(db_session, User) == before
    assert db_session.scalars(select(PendingRegistration.email)).all() == ["new@example.test"]

    failures = [login(client, password=OTHER), login(client, "nobody@example.test"),
                login(client, "google@example.test"), login(client, "new@example.test"),
                login(client, "not an address")]
    assert {(r.status_code, r.text) for r in failures} == {(401, failures[0].text)}
    assert SESSION not in client.cookies


def test_unknown_accounts_still_hash(console, monkeypatch):
    client, _ = console
    seen = []
    real = password_api.verify_password
    monkeypatch.setattr(password_api, "verify_password",
                        lambda *args: seen.append(args[0]) or real(*args))
    assert login(client, "nobody@example.test").status_code == 401
    assert seen and seen[0].startswith("$argon2id$")


def test_pre_hijacking_needs_the_chosen_password(console, db_session):
    client, outbox = console
    assert register(client, password=OTHER).status_code == 202  # attacker
    attacker = outbox.token()
    assert register(client).status_code == 202  # owner of the mailbox
    owner = outbox.token()
    assert verify(client, attacker, PASSWORD).status_code == 400
    assert verify(client, owner).status_code == 204
    assert verify(client, attacker, OTHER).status_code == 400, "first verified signup wins"
    assert count(db_session, User) == 1
    assert login(client, password=OTHER).status_code == 401
    assert login(client).status_code == 204


def test_expired_and_malformed_links(console, db_session):
    client, outbox = console
    register(client)
    db_session.execute(update(PendingRegistration).values(
        issued_at=PendingRegistration.issued_at - timedelta(hours=25),
        expires_at=PendingRegistration.expires_at - timedelta(hours=25),
    ))
    db_session.commit()
    for token in (outbox.token(), "a" * 43, "short", ""):
        assert verify(client, token).status_code == 400
    assert count(db_session, User) == 0


def test_google_cannot_take_over_a_password_account(console, db_session):
    client, outbox = console
    signup(client, outbox)
    users = count(db_session, User)
    with pytest.raises(PasswordAccountExists):
        provision_google_identity(db_session, issuer=GOOGLE_ISSUER, subject="same-address",
                                  email="Member@example.test", email_verified=True)
    assert count(db_session, User) == users


def test_google_signup_wins_over_an_older_pending_signup(console, db_session):
    client, outbox = console
    register(client)
    member = provision_google_identity(db_session, issuer=GOOGLE_ISSUER, subject="first",
                                       email=EMAIL, email_verified=True)
    db_session.commit()
    assert verify(client, outbox.token()).status_code == 400
    assert count(db_session, User) == 1 and count(db_session, PasswordCredential) == 0
    again = provision_google_identity(db_session, issuer=GOOGLE_ISSUER, subject="first",
                                      email=EMAIL, email_verified=True)
    assert again == member


def test_deactivated_account_cannot_sign_in(console, db_session):
    client, outbox = console
    signup(client, outbox)
    db_session.execute(update(User).values(is_active=False))
    db_session.commit()
    assert login(client).status_code == 401 and SESSION not in client.cookies


@pytest.mark.parametrize(("body", "code"), [
    ({"email": "nope", "password": PASSWORD}, "invalid_email"),
    ({"email": "a@b@example.test", "password": PASSWORD}, "invalid_email"),
    ({"email": "a@example.test,b@example.test", "password": PASSWORD}, "invalid_email"),
    ({"email": EMAIL, "password": "fourteen chars"}, "password_too_short"),
    ({"email": EMAIL, "password": "x" * 300}, "password_too_long"),
    ({"email": EMAIL, "password": "a" * 20}, "password_too_common"),
    ({"email": EMAIL, "password": PASSWORD, "role": "owner"}, "invalid_parameters"),
    ({"email": EMAIL, "password": "private" * 200}, "invalid_parameters"),
])
def test_rejected_input_is_not_echoed(console, body, code):
    client, outbox = console
    result = post(client, "register", body)
    assert (result.status_code, result.json()["error"]["code"]) == (422, code)
    assert body["password"] not in result.text and body["email"] not in result.text
    assert not outbox.messages


def test_origin_is_required(console, db_session):
    client, outbox = console
    body = {"email": EMAIL, "password": PASSWORD}
    for headers in ({}, {"Origin": "null"}, {"Origin": "https://example.test"},
                    {**ORIGIN, "Forwarded": "x"}, {**ORIGIN, "Host": "127.0.0.1:8000"}):
        for path in ("register", "login"):
            assert post(client, path, body, headers).status_code == 403
    assert not outbox.messages and count(db_session, PendingRegistration) == 0


@pytest.mark.parametrize("extra", [
    {"password_auth_enabled": False}, {"console_auth": "local"},
])
def test_routes_are_absent_unless_enabled(factory, extra):
    client, _ = make_client(factory, **extra)
    for path in ("register", "login", "verify-email"):
        assert post(client, path, {"email": EMAIL, "password": PASSWORD}).status_code == 404


def test_disabled_email_blocks_registration_but_not_login(console, db_session):
    client, outbox = console
    signup(client, outbox)
    client.app.state.mailer = None
    for email in (EMAIL, "new@example.test"):
        result = register(client, email)
        assert (result.status_code, result.json()["error"]["code"]) == (503, "email_unavailable")
    assert count(db_session, PendingRegistration) == 0
    assert login(client).status_code == 204


def test_login_limit_per_account_survives_restart(factory, db_session):
    client, _ = make_client(factory)
    assert [login(client, password=OTHER).status_code for _ in range(10)] == [401] * 10
    restarted, _ = make_client(factory)
    result = login(restarted)
    assert (result.status_code, result.json()["error"]["code"]) == (429, "rate_limited")
    assert login(restarted, "other@example.test").status_code == 401
    for row in db_session.scalars(select(RateLimit)):
        assert len(row.bucket_digest) == 32
        assert EMAIL.encode() not in row.bucket_digest and b"testclient" not in row.bucket_digest


def test_login_limit_per_client(console):
    client, _ = console
    statuses = [login(client, f"user{n}@example.test").status_code for n in range(31)]
    assert statuses == [401] * 30 + [429]


def test_register_and_verify_limits(console, db_session):
    client, outbox = console
    assert [register(client, password="a" * 20).status_code for _ in range(4)] == [422] * 4
    assert [register(client).status_code for _ in range(4)] == [202, 202, 202, 429]
    assert len(outbox.messages) == 3
    token = outbox.token()
    assert [verify(client, token, OTHER).status_code for _ in range(11)] == [400] * 10 + [429]
    assert verify(client, token).status_code == 429
    assert count(db_session, User) == 0


def test_unavailable_counters_fail_closed(console, db_session, monkeypatch):
    client, outbox = console

    def broken(*args, **kwargs):
        raise RuntimeError("private database detail")

    monkeypatch.setattr(password_api, "hit", broken)
    for result in (register(client), login(client), verify(client, "a" * 43)):
        assert (result.status_code, result.json()["error"]["code"]) == (503, "auth_unavailable")
        assert "private" not in result.text
    assert not outbox.messages and count(db_session, PendingRegistration) == 0


def test_busy_hasher_answers_429(console, db_session):
    from app import passwords

    client, _ = console
    assert passwords._SLOTS.acquire(blocking=False) and passwords._SLOTS.acquire(blocking=False)
    try:
        assert login(client).status_code == 429
        assert register(client).status_code == 429
    finally:
        passwords._SLOTS.release()
        passwords._SLOTS.release()
    assert count(db_session, PendingRegistration) == 0


def test_secrets_stay_out_of_logs_and_rows(console, db_session, caplog):
    client, outbox = console
    caplog.set_level(logging.DEBUG)
    register(client)
    token = outbox.token()
    pending = db_session.scalars(select(PendingRegistration)).one()
    assert pending.password_hash.startswith("$argon2id$") and token.encode() != pending.token_digest
    verify(client, token)
    login(client)
    for value in (PASSWORD, token, EMAIL, client.cookies[SESSION]):
        assert value not in caplog.text


def test_concurrent_verification_and_counting(test_engine):
    """Real commits on separate connections. Rows are removed afterwards."""
    factory = sessionmaker(bind=test_engine, expire_on_commit=False)
    settings = google_settings()
    email = "race@example.test"
    client, outbox = make_client(factory)
    try:
        with ThreadPoolExecutor(8) as pool:
            allowed = list(pool.map(lambda _: hit(
                factory, settings, "race", "bucket", 5, timedelta(hours=1)), range(16)))
        assert sum(allowed) == 5
        assert register(client, email).status_code == 202
        assert register(client, email).status_code == 202
        tokens = [outbox.token(0), outbox.token(1)]
        with ThreadPoolExecutor(2) as pool:
            statuses = list(pool.map(
                lambda t: verify(make_client(factory)[0], t).status_code, tokens))
        assert sorted(statuses) == [204, 400]
        with factory() as db:
            assert db.scalar(select(func.count()).select_from(PasswordCredential).where(
                PasswordCredential.login_email == email)) == 1
    finally:
        with factory.begin() as db:
            users = select(User.id).where(User.email == email)
            workspaces = db.scalars(select(WorkspaceMember.workspace_id).where(
                WorkspaceMember.user_id.in_(users))).all()
            db.execute(delete(User).where(User.email == email))
            from app.db.models import Workspace
            db.execute(delete(Workspace).where(Workspace.id.in_(workspaces)))
            db.execute(delete(PendingRegistration))
            db.execute(delete(RateLimit))


def test_resend_adapter_and_settings(caplog, monkeypatch):
    # Alembic's logging setup in the test session disables existing loggers.
    monkeypatch.setattr(logging.getLogger("app.mail"), "disabled", False)
    settings = google_settings(email_enabled=True, email_from="Unleak <no-reply@example.test>",
                               RESEND_API_KEY="synthetic-resend-key")
    sent = []
    status = [200]

    def transport(request):
        sent.append(request)
        return httpx.Response(status[0], json={"message": EMAIL})

    ResendMailer(settings, transport=httpx.MockTransport(transport)).send(EMAIL, "s", "private link")
    assert str(sent[0].url) == "https://api.resend.com/emails"
    assert sent[0].headers["authorization"] == "Bearer synthetic-resend-key"
    status[0] = 422
    ResendMailer(settings, transport=httpx.MockTransport(transport)).send(EMAIL, "s", "private link")
    assert "status 422" in caplog.text
    assert EMAIL not in caplog.text and "private link" not in caplog.text
    with pytest.raises(RuntimeError):
        ResendMailer(settings).send(EMAIL, "s", "t")
    assert isinstance(create_mailer(settings), ResendMailer)
    assert create_mailer(google_settings()) is None
    for missing in ({"RESEND_API_KEY": ""}, {"email_from": " "}):
        with pytest.raises(RuntimeError):
            create_mailer(google_settings(**{
                "email_enabled": True, "email_from": "a@example.test",
                "RESEND_API_KEY": "synthetic", **missing,
            }))
    assert "synthetic-resend-key" not in repr(settings) + settings.model_dump_json()
