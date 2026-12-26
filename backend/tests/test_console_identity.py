"""Synthetic PostgreSQL tests for the console storage boundary."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from runpy import run_path
from threading import Barrier
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import delete, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.console_identity import (
    GOOGLE_ISSUER, new_console_token, provision_google_identity, token_digest,
    verify_console_token,
)
from app.db.base import Base
from app.db.models import (
    ApiKey, ConsoleSession, OAuthAttempt, Policy, ProviderConfig, User, Workspace,
    WorkspaceMember,
)
from app.db.seed import seed_default_workspace


def login(db, subject="first", email="member@example.test", **kwargs):
    return provision_google_identity(
        db, issuer=kwargs.get("issuer", GOOGLE_ISSUER), subject=subject,
        email=email, email_verified=kwargs.get("verified", True),
    )


def test_identity_is_not_email_or_local_workspace(db_session):
    local = seed_default_workspace(db_session).workspace
    first = login(db_session)
    other = login(db_session, "second")
    assert len({local.id, first.workspace_id, other.workspace_id}) == 3
    assert first.user_id != other.user_id
    assert login(db_session, issuer="accounts.google.com", email="new@example.test") == first
    user = db_session.get(User, first.user_id)
    assert user.email == "new@example.test"
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(User(issuer=user.issuer, subject=user.subject, email=user.email,
                            last_login_at=user.last_login_at))
    user.is_active = False
    with pytest.raises(PermissionError):
        login(db_session)


@pytest.mark.parametrize("bad", [{"verified": False}, {"issuer": "https://example.test"},
                                 {"subject": " "}, {"email": ""}])
def test_invalid_claims(db_session, bad):
    with pytest.raises(ValueError, match="Invalid Google identity"):
        login(db_session, **bad)


def test_concurrent_first_login(test_engine):
    subject = uuid4().hex
    barrier = Barrier(2)

    def worker(_):
        with Session(test_engine) as db, db.begin():
            barrier.wait(timeout=10)
            return login(db, subject)

    try:
        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(worker, range(2))
        assert first == second
        with Session(test_engine) as db:
            member = db.scalars(select(WorkspaceMember).filter_by(user_id=first.user_id)).one()
            assert member.role == "owner" and member.workspace_id == first.workspace_id
            scope = {"workspace_id": first.workspace_id}
            provider = db.scalars(select(ProviderConfig).filter_by(**scope)).one()
            assert provider.provider_type == "mock" and provider.is_active
            policy = db.scalars(select(Policy).filter_by(**scope)).one()
            assert policy.is_enabled and policy.inspect_response
            assert db.scalar(select(ApiKey).filter_by(**scope)) is None
    finally:
        with Session(test_engine) as db, db.begin():
            ids = db.scalars(select(WorkspaceMember.workspace_id).join(User)
                             .where(User.subject == subject)).all()
            db.execute(delete(Workspace).where(Workspace.id.in_(ids)))
            db.execute(delete(User).where(User.subject == subject))


def test_atomic_defaults(db_session, monkeypatch):
    def unavailable(*args):
        raise RuntimeError("Unavailable")

    monkeypatch.setattr("app.console_identity.create_policy", unavailable)
    with pytest.raises(RuntimeError):
        login(db_session)
    assert db_session.scalar(select(User).filter_by(subject="first")) is None


def test_digest_separation_and_masking():
    token = new_console_token()
    settings = Settings(console_session_pepper="c" * 64, gateway_key_pepper="g" * 64)
    assert "c" * 64 not in repr(settings)
    assert "console_session_pepper" not in settings.model_dump()
    digest = token_digest(settings, "session", token)
    assert len(digest) == 32 and token.encode() != digest
    assert verify_console_token(settings, "session", token, digest)
    assert not verify_console_token(settings, "session", new_console_token(), digest)
    assert not verify_console_token(settings, "state", token, digest)
    assert not verify_console_token(settings, "session", "", digest)
    for invalid in ("", "short", "g" * 64):
        with pytest.raises(RuntimeError):
            token_digest(Settings(console_session_pepper=invalid, gateway_key_pepper="g" * 64),
                         "session", token)


def test_membership_and_session_constraints(db_session):
    member = login(db_session)
    other = login(db_session, "second")
    now = datetime.now(UTC)
    values = dict(user_id=member.user_id, workspace_id=member.workspace_id, kind="member",
                  token_digest=b"a"*32, issued_at=now, last_seen_at=now,
                  idle_expires_at=now + timedelta(minutes=30),
                  absolute_expires_at=now + timedelta(hours=12))
    for invalid in ({"workspace_id": other.workspace_id}, {"token_digest": b"short"},
                    {"idle_expires_at": now}, {"kind": "demo"},
                    {"absolute_expires_at": now + timedelta(hours=13)}):
        with pytest.raises(IntegrityError), db_session.begin_nested():
            db_session.add(ConsoleSession(**(values | invalid)))
    row = ConsoleSession(**values)
    db_session.add(row)
    db_session.flush()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(ConsoleSession(**values))
    membership = db_session.get(WorkspaceMember, (member.workspace_id, member.user_id))
    with pytest.raises(IntegrityError), db_session.begin_nested():
        membership.role = "admin"
    db_session.delete(membership)
    db_session.flush()
    assert db_session.scalar(select(ConsoleSession.id).filter_by(id=row.id)) is None
    with pytest.raises(PermissionError):
        login(db_session)


def test_oauth_storage(db_session):
    now = datetime.now(UTC)
    values = dict(state_digest=b"s"*32, nonce_digest=b"n"*32, binding_digest=b"b"*32,
                  issued_at=now, expires_at=now + timedelta(minutes=5))
    for invalid in ({"consumed_at": values["expires_at"]}, {"binding_digest": b"short"},
                    {"expires_at": now + timedelta(minutes=6)}):
        with pytest.raises(IntegrityError), db_session.begin_nested():
            db_session.add(OAuthAttempt(**(values | invalid)))
    db_session.add(OAuthAttempt(**values))
    db_session.flush()
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(OAuthAttempt(**values))


def test_migration_preserves_gateway_data(test_engine):
    path = Path(__file__).resolve().parents[1] / "alembic/versions/0004_console_identity.py"
    migration = run_path(str(path))
    assert migration["down_revision"] == "30be02f7a912"
    schema = "fixture_" + uuid4().hex
    with test_engine.connect() as conn:
        # Transactional DDL, no changes to shared test tables.
        conn.exec_driver_sql(f"CREATE SCHEMA {schema}")
        conn.exec_driver_sql(f"SET LOCAL search_path TO {schema}")
        for table in ("workspaces", "api_keys"):
            conn.exec_driver_sql(f"CREATE TABLE {table} (LIKE public.{table} INCLUDING ALL)")
        workspace = conn.scalar(Workspace.__table__.insert().values(
            name="Existing", slug="existing", last_request_number=42).returning(Workspace.id))
        conn.execute(ApiKey.__table__.insert().values(
            workspace_id=workspace, name="Synthetic", key_prefix="test", key_hash="a"*64))
        context = MigrationContext.configure(conn, opts={"target_metadata": Base.metadata})
        with Operations.context(context):
            for action in ("upgrade", "downgrade"):
                migration[action]()
                tables = set(inspect(conn).get_table_names(schema=schema))
                expected = {"users", "workspace_members", "oauth_attempts", "console_sessions"}
                assert tables == ({"workspaces", "api_keys"} | (expected if action == "upgrade" else set()))
                assert conn.execute(select(Workspace.id, Workspace.last_request_number)).one() == (workspace, 42)
                assert conn.execute(select(ApiKey.workspace_id, ApiKey.key_hash)).one() == (workspace, "a"*64)
