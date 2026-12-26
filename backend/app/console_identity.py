"""Storage primitives for already verified Google claims. No OAuth transport."""

import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import (
    PasswordCredential, ProviderConfig, User, UserIdentity, Workspace, WorkspaceMember,
)
from app.db.seed import DEFAULT_POLICY_NAME
from app.policies.configuration import create_policy
from app.policies.schemas import PolicyConfig

GOOGLE_ISSUER = "https://accounts.google.com"


@dataclass(frozen=True)
class Membership:
    user_id: UUID
    workspace_id: UUID


class PasswordAccountExists(PermissionError):
    """An unknown Google subject matches a password account. Never link by email."""


def lock_account_email(session: Session, email: str) -> None:
    """Serialize account creation for one address until the transaction ends."""
    session.execute(select(func.pg_advisory_xact_lock(
        func.hashtextextended("account-email:" + email.lower(), 0),
    )))


def create_private_workspace(session: Session, user_id: UUID) -> Membership:
    """Workspace, owner membership, mock routing and baseline policy for a new user."""
    workspace = Workspace(name="Personal workspace", slug=f"personal-{uuid4().hex}")
    session.add(workspace)
    session.flush()
    session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user_id, role="owner"))
    session.add(ProviderConfig(
        workspace_id=workspace.id, provider_type="mock",
        default_model="mock-echo-v1", is_active=True,
    ))
    create_policy(session, workspace.id, PolicyConfig(name=DEFAULT_POLICY_NAME))
    return Membership(user_id, workspace.id)


def provision_google_identity(
    session: Session, *, issuer: str, subject: str, email: str, email_verified: bool
) -> Membership:
    """Caller verifies OIDC first and owns the outer transaction."""
    if (
        issuer not in (GOOGLE_ISSUER, "accounts.google.com")
        or email_verified is not True
        or not isinstance(subject, str)
        or not re.fullmatch(r"[!-~]{1,255}", subject)
        or not isinstance(email, str)
        or len(email) > 320
        or not re.fullmatch(r"[^@\s\x00]+@[^@\s\x00]+", email)
    ):
        raise ValueError("Invalid Google identity")

    with session.begin_nested():
        now = datetime.now(UTC)
        identity = select(UserIdentity.user_id).where(
            UserIdentity.issuer == GOOGLE_ISSUER, UserIdentity.subject == subject,
        )
        user_id = session.scalar(identity)
        created = False
        if user_id is None:
            lock_account_email(session, email)
            if session.scalar(select(PasswordCredential.user_id).where(
                PasswordCredential.login_email == email.lower(),
            )) is not None and session.scalar(identity) is None:
                raise PasswordAccountExists("Password account exists")
            # The unique insert serializes concurrent first logins at READ COMMITTED.
            user_id = session.scalar(
                insert(User)
                .values(issuer=GOOGLE_ISSUER, subject=subject, email=email, last_login_at=now)
                .on_conflict_do_nothing(index_elements=[User.issuer, User.subject])
                .returning(User.id)
            )
            created = user_id is not None
            if not created:
                user_id = session.scalar(select(User.id).where(
                    User.issuer == GOOGLE_ISSUER, User.subject == subject,
                ))
            session.execute(
                insert(UserIdentity)
                .values(user_id=user_id, provider="google", issuer=GOOGLE_ISSUER, subject=subject)
                .on_conflict_do_nothing()
            )
        if not created:
            user = session.scalar(
                select(User)
                .where(User.id == user_id)
                .execution_options(populate_existing=True)
                .with_for_update()
            )
            if user is None or not user.is_active:
                raise PermissionError("Identity unavailable")
            workspace_id = session.scalar(
                select(WorkspaceMember.workspace_id)
                .where(WorkspaceMember.user_id == user.id)
                .order_by(WorkspaceMember.joined_at, WorkspaceMember.workspace_id)
                .limit(1)
                .with_for_update()
            )
            if workspace_id is None:
                raise PermissionError("Membership unavailable")
            user.email = email
            user.last_login_at = datetime.now(UTC)
            return Membership(user.id, workspace_id)

        return create_private_workspace(session, user_id)


def new_console_token() -> str:
    return secrets.token_urlsafe(32)


def _console_pepper(settings: Settings) -> bytes:
    pepper = settings.console_session_pepper.get_secret_value().encode()
    gateway = settings.gateway_key_pepper.get_secret_value().encode()
    if len(pepper.strip()) < 32 or hmac.compare_digest(pepper, gateway):
        raise RuntimeError("Dedicated console secret required")
    return pepper


def limit_digest(settings: Settings, scope: str, value: str) -> bytes:
    """Keyed rate-limit bucket. Raw addresses and IPs are never stored."""
    return hmac.digest(_console_pepper(settings), f"console:limit:{scope}:{value}".encode(), "sha256")


def token_digest(settings: Settings, purpose: str, token: str) -> bytes:
    pepper = _console_pepper(settings)
    if purpose not in ("session", "csrf", "state", "nonce", "binding", "verify"):
        raise ValueError("Invalid token purpose")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise ValueError("Invalid console token")
    return hmac.digest(pepper, f"console:{purpose}:{token}".encode(), "sha256")


def verify_console_token(settings: Settings, purpose: str, token: str, digest: bytes) -> bool:
    try:
        actual = token_digest(settings, purpose, token)
    except ValueError:
        return False
    return hmac.compare_digest(actual, digest)
