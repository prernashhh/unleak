"""Workspace gateway keys. Callers own the transaction."""

import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import ApiKey


@dataclass(frozen=True)
class GatewayIdentity:
    workspace_id: UUID
    api_key_id: UUID


def key_digest(token: str, pepper: str) -> str:
    if len(pepper.strip()) < 32:
        raise ValueError("Configure SIEVE_GATEWAY_KEY_PEPPER with at least 32 characters.")
    return hmac.digest(pepper.encode(), token.encode(), "sha256").hex()


def create_key(session: Session, workspace_id: UUID, name: str, pepper: str,
               *, expires_at: datetime | None = None) -> tuple[UUID, str]:
    prefix = f"sv_live_{secrets.token_hex(4)}"
    token = f"{prefix}_{secrets.token_urlsafe(32)}"
    key = ApiKey(workspace_id=workspace_id, name=name, key_prefix=prefix,
                 key_hash=key_digest(token, pepper), expires_at=expires_at)
    session.add(key)
    session.flush()
    return key.id, token


def revoke_key(session: Session, workspace_id: UUID, key_id: UUID) -> bool:
    revoked = session.scalar(
        update(ApiKey)
        .where(ApiKey.workspace_id == workspace_id, ApiKey.id == key_id, ApiKey.revoked_at.is_(None))
        .values(is_active=False, revoked_at=datetime.now(UTC))
        .returning(ApiKey.id)
    )
    return revoked is not None


def authenticate(session: Session, token: str, pepper: str) -> GatewayIdentity | None:
    match = re.fullmatch(r"(sv_live_[0-9a-f]{8})_[A-Za-z0-9_-]{43}", token)
    if not match:
        return None
    digest = key_digest(token, pepper)
    now = datetime.now(UTC)
    # Prefixes are public and non-unique. Only a verified digest establishes scope.
    candidates = session.scalars(
        select(ApiKey).where(
            ApiKey.key_prefix == match[1],
            ApiKey.is_active.is_(True),
            ApiKey.revoked_at.is_(None),
            (ApiKey.expires_at.is_(None) | (ApiKey.expires_at > now)),
        )
    )
    for key in candidates:
        if hmac.compare_digest(key.key_hash, digest):
            key.last_used_at = now
            return GatewayIdentity(key.workspace_id, key.id)
    return None
