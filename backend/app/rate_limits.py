"""PostgreSQL fixed-window counters shared by every process."""

from datetime import UTC, datetime, timedelta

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
    seconds = int(window.total_seconds())
    start = datetime.fromtimestamp(int(now.timestamp()) // seconds * seconds, UTC)
    statement = insert(RateLimit).values(
        scope=scope, bucket_digest=limit_digest(settings, scope, value),
        window_start=start, count=1, expires_at=start + window,
    )
    statement = statement.on_conflict_do_update(
        index_elements=[RateLimit.scope, RateLimit.bucket_digest, RateLimit.window_start],
        set_={"count": RateLimit.count + 1},
    ).returning(RateLimit.count)
    with factory.begin() as db:
        count = db.scalar(statement)
    with factory.begin() as db:
        db.execute(delete(RateLimit).where(RateLimit.expires_at <= now))
    return count <= limit
