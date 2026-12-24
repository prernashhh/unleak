"""SQLAlchemy engine, session lifecycle, and connectivity helpers."""

from collections.abc import Generator

from fastapi import Request
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings


def create_engine_from_settings(settings: Settings | None = None) -> Engine:
    """Build a SQLAlchemy engine configured from application settings."""
    resolved = settings or get_settings()
    return create_engine(
        resolved.database_url,
        echo=resolved.db_echo,
        pool_pre_ping=True,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory bound to the given engine."""
    return sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )


def get_db_session(request: Request) -> Generator[Session, None, None]:
    """FastAPI dependency yielding a transactional database session."""
    session_factory: sessionmaker[Session] = request.app.state.db_session_factory
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_connection(engine: Engine) -> bool:
    """Verify live PostgreSQL connectivity with a minimal SELECT 1 probe."""
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1")).scalar_one()
    return result == 1
