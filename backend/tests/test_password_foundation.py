"""Identity backfill, password credential constraints and Argon2id policy."""

from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import passwords
from app.console_identity import GOOGLE_ISSUER, provision_google_identity
from app.db.models import PasswordCredential, User, UserIdentity, WorkspaceMember

BACKEND = Path(__file__).resolve().parents[1]
GOOD = SecretStr("synthetic orchard lantern 41")


def test_hashing():
    first, second = passwords.hash_password(GOOD), passwords.hash_password(GOOD)
    assert first != second
    assert first.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert passwords.verify_password(first, GOOD)
    assert not passwords.verify_password(first, SecretStr("another synthetic phrase"))
    assert not passwords.verify_password("not-a-hash", GOOD)
    assert not passwords.needs_rehash(first)


@pytest.mark.parametrize(("value", "reason"), [
    ("fourteen chars", "too_short"), (" " * 20, "too_short"), ("x" * 257, "too_long"),
    ("CorrectHorseBatteryStaple", "too_common"), ("a" * 15, "too_common"),
    ("abcdabcdabcdabcd", "too_common"),
])
def test_policy(value, reason):
    assert passwords.password_problem(SecretStr(value)) == reason
    with pytest.raises(ValueError):
        passwords.hash_password(SecretStr(value))


def test_unicode_forms_match():
    composed, decomposed = "caf\u00e9 synthetic phrase", "cafe\u0301 synthetic phrase"
    assert passwords.verify_password(
        passwords.hash_password(SecretStr(composed)), SecretStr(decomposed))


def test_bounded_concurrency():
    assert passwords._SLOTS.acquire(blocking=False) and passwords._SLOTS.acquire(blocking=False)
    try:
        with pytest.raises(passwords.HasherBusy):
            passwords.hash_password(GOOD)
    finally:
        passwords._SLOTS.release()
        passwords._SLOTS.release()


def google(db, subject):
    return provision_google_identity(
        db, issuer=GOOGLE_ISSUER, subject=subject, email="member@example.test",
        email_verified=True)


def test_identity_and_credential_constraints(db_session):
    member = google(db_session, "identity-one")
    assert google(db_session, "identity-one") == member
    identity = db_session.scalars(select(UserIdentity).where(
        UserIdentity.user_id == member.user_id)).one()
    assert identity.subject == "identity-one"
    hashed = passwords.hash_password(GOOD)
    values = {"user_id": member.user_id, "login_email": "member@example.test",
              "password_hash": hashed}
    for bad in ({"login_email": "Member@example.test"}, {"password_hash": "plaintext"}):
        with pytest.raises(IntegrityError), db_session.begin_nested():
            db_session.add(PasswordCredential(**(values | bad)))
    db_session.add(PasswordCredential(**values))
    db_session.flush()


def test_identity_resolves_user_without_legacy_columns(db_session):
    """A later linked account has no issuer or subject on its profile row."""
    member = google(db_session, "identity-two")
    user = db_session.get(User, member.user_id)
    user.issuer = user.subject = None
    db_session.flush()
    before = db_session.scalar(select(func.count()).select_from(User))
    assert google(db_session, "identity-two") == member
    assert db_session.scalar(select(func.count()).select_from(User)) == before


SNAPSHOT = ("users", "workspaces", "workspace_members", "api_keys", "console_sessions",
            "console_passwords")


def snapshot(engine):
    with engine.connect() as conn:
        return {table: conn.execute(text(
            f"SELECT to_jsonb(t)::text FROM {table} t ORDER BY 1")).scalars().all()
            for table in SNAPSHOT}


def test_upgrade_preserves_accounts_and_downgrade_refuses(test_database_url):
    name = f"migration_{uuid4().hex}_test"
    admin = create_engine(test_database_url, isolation_level="AUTOCOMMIT")
    url = make_url(test_database_url).set(database=name).render_as_string(hide_password=False)
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    with admin.connect() as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
    engine = create_engine(url)
    try:
        command.upgrade(config, "ae0520a718b3")
        with engine.begin() as conn:
            conn.exec_driver_sql(f"""
                WITH w AS (INSERT INTO workspaces (name, slug) VALUES ('Existing', 'existing')
                           RETURNING id),
                u AS (INSERT INTO users (issuer, subject, email, last_login_at)
                      VALUES ('{GOOGLE_ISSUER}', 'existing-subject', 'a@example.test', now())
                      RETURNING id),
                m AS (INSERT INTO workspace_members (workspace_id, user_id, role)
                      SELECT w.id, u.id, 'owner' FROM w, u RETURNING workspace_id, user_id),
                k AS (INSERT INTO api_keys (workspace_id, name, key_prefix, key_hash)
                      SELECT id, 'synthetic', 'test', repeat('a', 64) FROM w),
                p AS (INSERT INTO console_passwords (user_id, login_email, salt, scrypt_hash)
                      SELECT id, 'a@example.test', decode(repeat('00', 16), 'hex'),
                             decode(repeat('00', 32), 'hex') FROM u)
                INSERT INTO console_sessions (workspace_id, user_id, kind, token_digest,
                    issued_at, last_seen_at, idle_expires_at, absolute_expires_at)
                SELECT workspace_id, user_id, 'member', decode(repeat('00', 32), 'hex'),
                    now(), now(), now() + interval '30 minutes', now() + interval '12 hours' FROM m
            """)
        before = snapshot(engine)
        command.upgrade(config, "head")
        assert snapshot(engine) == before
        with Session(engine) as db:
            identity = db.scalars(select(UserIdentity)).one()
            member = db.scalars(select(WorkspaceMember)).one()
            assert (identity.subject, identity.user_id) == ("existing-subject", member.user_id)
            resolved = provision_google_identity(
                db, issuer=GOOGLE_ISSUER, subject="existing-subject", email="a@example.test",
                email_verified=True)
            assert resolved.workspace_id == member.workspace_id
            db.rollback()
        command.downgrade(config, "ae0520a718b3")
        assert snapshot(engine) == before
        command.upgrade(config, "head")
        with engine.begin() as conn:
            conn.exec_driver_sql(
                "INSERT INTO users (email, last_login_at) VALUES ('b@example.test', now())")
        with pytest.raises(RuntimeError, match="Downgrade refused"):
            command.downgrade(config, "ae0520a718b3")
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.exec_driver_sql(f"DROP DATABASE {name} WITH (FORCE)")
        admin.dispose()
