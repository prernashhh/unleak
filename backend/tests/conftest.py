"""Pytest fixtures enforcing isolated test-database execution."""

from __future__ import annotations

import os
import socket
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.db.session import create_session_factory
from app.config import Settings
from app.db.session import create_engine_from_settings

DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://sieve:sieve@127.0.0.1:5435/sieve_test"
_BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def offline_credentials(monkeypatch):
    """Keep private dotenv values and outbound Python connections out of tests."""
    for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GROQ_API_KEY",
                 "RESEND_API_KEY", "SIEVE_CONSOLE_SESSION_PEPPER", "SIEVE_GATEWAY_KEY_PEPPER"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("SIEVE_CONSOLE_AUTH", "local")
    monkeypatch.setenv("SIEVE_EXTERNAL_FORWARDING_ENABLED", "false")
    monkeypatch.setenv("SIEVE_EMAIL_ENABLED", "false")
    monkeypatch.setenv("SIEVE_PASSWORD_AUTH_ENABLED", "false")

    def deny(*args, **kwargs):
        pytest.fail("Unexpected network access. Use a mocked transport.")

    # PostgreSQL uses libpq. The isolated Docker run also has no external interface.
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket.socket, "connect_ex", deny)


def resolve_isolated_test_database_url() -> str:
    """Resolve and validate that database tests target an isolated *_test database only."""
    url_str = os.environ.get("SIEVE_TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)
    parsed = make_url(url_str)
    db_name = parsed.database or ""
    # Psycopg can override the URL path via dbname or embedded connection info.
    if (
        "dbname" in parsed.query
        or "=" in db_name
        or not (db_name == "test" or db_name.endswith("_test"))
    ):
        raise RuntimeError(
            "Refusing to run database tests against a non-test database or ambiguous URL. "
            "Set SIEVE_TEST_DATABASE_URL to a dedicated '*_test' database."
        )
    return url_str


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Apply Alembic migrations to the isolated test database once per test session."""
    url = resolve_isolated_test_database_url()
    alembic_cfg = Config(str(_BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(alembic_cfg, "head")
    return url


@pytest.fixture(scope="session")
def test_engine(test_database_url: str) -> Generator[Engine, None, None]:
    """Create a SQLAlchemy engine bound strictly to the isolated test database."""
    settings = Settings(env="test", database_url=test_database_url)
    engine = create_engine_from_settings(settings)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def db_session(test_engine: Engine) -> Generator[Session, None, None]:
    """Provide a transactional PostgreSQL session that always rolls back after each test."""
    # Endpoint commits release savepoints without committing test fixtures.
    with test_engine.connect() as connection:
        outer = connection.begin()
        try:
            with create_session_factory(test_engine)(
                bind=connection, join_transaction_mode="create_savepoint",
            ) as session:
                yield session
        finally:
            outer.rollback()
