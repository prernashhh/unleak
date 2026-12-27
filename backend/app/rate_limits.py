"""PostgreSQL fixed-window counters shared by every process."""

import hmac
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.console_identity import limit_digest
from app.db.models import RateLimit


def hit(factory: sessionmaker[Session], settings: Settings, scope: str, value: str,
        limit: int, window: timedelta) -> bool:
    """Count one attempt and commit it. False once the window is exhausted.

    Database errors propagate so callers fail closed.
    """
    now = datetime.now(UTC)
    with factory.begin() as db:
        count = _increment(db, scope, limit_digest(settings, scope, value), now, window)
    with factory.begin() as db:
        db.execute(delete(RateLimit).where(RateLimit.expires_at <= now))
    return count <= limit


def _increment(db: Session, scope: str, digest: bytes, now: datetime, window: timedelta) -> int:
    seconds = int(window.total_seconds())
    start = datetime.fromtimestamp(int(now.timestamp()) // seconds * seconds, UTC)
    statement = insert(RateLimit).values(
        scope=scope, bucket_digest=digest,
        window_start=start, count=1, expires_at=start + window,
    )
    statement = statement.on_conflict_do_update(
        index_elements=[RateLimit.scope, RateLimit.bucket_digest, RateLimit.window_start],
        set_={"count": RateLimit.count + 1},
    ).returning(RateLimit.count)
    return db.execute(statement).scalar_one()


def reserve_groq_budget(db: Session, settings: Settings, workspace: UUID) -> bool:
    """Commit these counters with the audit reservation before any upstream attempt."""
    now = datetime.now(UTC)
    pepper = settings.gateway_key_pepper.get_secret_value().encode()
    db.execute(delete(RateLimit).where(
        RateLimit.scope.in_(("groq-minute", "groq-day")), RateLimit.expires_at <= now,
    ))
    # A shared ceiling protects the server credential across workspaces and workers.
    for bucket, minute, day in ((str(workspace), 3, 12), ("server", 6, 24)):
        digest = hmac.digest(pepper, f"groq:budget:{bucket}".encode(), "sha256")
        if (_increment(db, "groq-minute", digest, now, timedelta(minutes=1)) > minute
                or _increment(db, "groq-day", digest, now, timedelta(days=1)) > day):
            return False
    return True
