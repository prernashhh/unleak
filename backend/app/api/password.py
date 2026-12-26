"""Email and password registration, verification and sign-in for the localhost console."""

import re
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from secrets import token_urlsafe

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete, func, select, update

from app.api.auth import require_local_peer
from app.api.errors import ConsoleValidationRoute, GatewayError
from app.api.sessions import LIFETIME, SESSION, issue_session, set_session_cookie
from app.config import Settings
from app.console_identity import (
    create_private_workspace, lock_account_email, new_console_token, token_digest,
)
from app.db.models import (
    ConsoleSession, PasswordCredential, PendingRegistration, User, WorkspaceMember,
)
from app.gateway.schemas import ErrorDetail
from app.passwords import (
    HasherBusy, hash_password, needs_rehash, password_problem, verify_password,
)
from app.rate_limits import hit

PENDING_LIFETIME = timedelta(hours=24)
QUARTER = timedelta(minutes=15)
HOUR = timedelta(hours=1)
# (attempts per client, attempts per account or token, window)
LOGIN_LIMIT = (30, 10, QUARTER)
REGISTER_LIMIT = (10, 3, HOUR)
VERIFY_LIMIT = (30, 10, QUARTER)
# ASCII only, one @, and nothing a mail header could read as a second recipient.
_EMAIL = re.compile(r"""(?:(?![@,;:<>()\[\]\\"])[!-~])+@(?:[a-z0-9-]+\.)+[a-z0-9-]+""")
_PROBLEMS = {
    "too_short": "Use at least 15 characters.",
    "too_long": "Use at most 256 characters.",
    "too_common": "That password is too common. Choose another.",
}


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=320)
    password: SecretStr = Field(max_length=1024)


class Verification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(max_length=128)
    password: SecretStr = Field(max_length=1024)


def normalize_email(value: str) -> str | None:
    value = value.strip().lower()
    return value if len(value) <= 320 and _EMAIL.fullmatch(value) else None


def _error(status: int, code: str, message: str, kind="invalid_request_error") -> GatewayError:
    return GatewayError(status, ErrorDetail(type=kind, code=code, message=message))


def invalid_credentials() -> GatewayError:
    return _error(401, "invalid_credentials", "Email or password is incorrect.", "authentication_error")


def verification_failed() -> GatewayError:
    return _error(400, "verification_failed", "Verification failed.")


def too_many() -> GatewayError:
    return _error(429, "rate_limited", "Too many attempts. Try again later.", "rate_limit_error")


def unavailable() -> GatewayError:
    return _error(503, "auth_unavailable", "Sign-in is unavailable.", "server_error")


class AuthRoute(ConsoleValidationRoute):
    """Map hasher saturation to 429 and any unexpected failure to a fixed 503."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def guarded(request: Request):
            try:
                return await handler(request)
            except GatewayError:
                raise
            except HasherBusy:
                raise too_many() from None
            except Exception:
                raise unavailable() from None

        return guarded


def console_request(request: Request) -> None:
    require_local_peer(request)
    if request.headers.getlist("origin") != [request.app.state.settings.console_origin]:
        raise _error(403, "access_denied", "Access denied.", "authentication_error")


def _limit(request: Request, action: str, limits, subject: str) -> None:
    per_client, per_subject, window = limits
    factory = request.app.state.db_session_factory
    settings = request.app.state.settings
    client = request.client.host if request.client else ""
    # The client is checked first so a blocked client cannot exhaust other accounts.
    if not (hit(factory, settings, action + ":client", client, per_client, window)
            and hit(factory, settings, action + ":account", subject, per_subject, window)):
        raise too_many()


@lru_cache
def _dummy_hash() -> str:
    """Unknown accounts cost the same Argon2id work as known ones."""
    return hash_password(SecretStr(token_urlsafe(32)))


def _account_exists(db, email: str) -> bool:
    return db.scalar(select(PasswordCredential.user_id).where(
        PasswordCredential.login_email == email,
    )) is not None or db.scalar(
        select(User.id).where(func.lower(User.email) == email).limit(1)
    ) is not None


def password_router(settings: Settings) -> APIRouter:
    _dummy_hash()
    router = APIRouter(
        prefix="/api/v1/auth", route_class=AuthRoute,
        dependencies=[Depends(console_request)], include_in_schema=False,
    )

    @router.post("/register", status_code=202)
    def register(body: Credentials, request: Request, background: BackgroundTasks):
        email = normalize_email(body.email)
        if email is None:
            raise _error(422, "invalid_email", "Enter a valid email address.")
        # Checked before counting so a rejected password does not use up an attempt.
        # The answer depends only on the submitted password.
        problem = password_problem(body.password)
        if problem:
            raise _error(422, "password_" + problem, _PROBLEMS[problem])
        _limit(request, "register", REGISTER_LIMIT, email)
        mailer = request.app.state.mailer
        if mailer is None:
            raise _error(503, "email_unavailable", "Registration is unavailable.", "server_error")
        # Hash before looking anything up so both outcomes cost the same.
        hashed = hash_password(body.password)
        token = new_console_token()
        now = datetime.now(UTC)
        with request.app.state.db_session_factory.begin() as db:
            db.execute(delete(PendingRegistration).where(PendingRegistration.expires_at <= now))
            exists = _account_exists(db, email)
            if not exists:
                db.add(PendingRegistration(
                    email=email, password_hash=hashed,
                    token_digest=token_digest(settings, "verify", token),
                    issued_at=now, expires_at=now + PENDING_LIFETIME,
                ))
        # Sent after the commit and after the response, so delivery time reveals nothing.
        if exists:
            background.add_task(
                mailer.send, email, "Unleak sign-up attempt",
                "Someone tried to create an Unleak account with this address. You already have one. "
                f"Sign in at {settings.console_origin}/sign-in using the method you chose before. "
                "If this was not you, ignore this message.",
            )
        else:
            background.add_task(
                mailer.send, email, "Verify your Unleak email",
                f"Verify your email to finish creating your account:\n\n"
                f"{settings.console_origin}/verify-email#token={token}\n\n"
                "The link works once and expires in 24 hours. You need the password you chose. "
                "If you did not sign up, ignore this message.",
            )
        return JSONResponse({"status": "check_email"}, status_code=202, background=background)

    @router.post("/verify-email", status_code=204)
    def verify_email(body: Verification, request: Request):
        _limit(request, "verify", VERIFY_LIMIT, body.token)
        try:
            digest = token_digest(settings, "verify", body.token)
        except ValueError:
            raise verification_failed() from None
        factory = request.app.state.db_session_factory
        with factory() as db:
            pending = db.execute(select(PendingRegistration.email, PendingRegistration.password_hash).where(
                PendingRegistration.token_digest == digest,
                PendingRegistration.expires_at > datetime.now(UTC),
            )).one_or_none()
        # No transaction is open while hashing.
        if pending is None or not verify_password(pending.password_hash, body.password):
            raise verification_failed()
        with factory.begin() as db:
            lock_account_email(db, pending.email)
            now = datetime.now(UTC)
            consumed = db.scalar(delete(PendingRegistration).where(
                PendingRegistration.token_digest == digest, PendingRegistration.expires_at > now,
            ).returning(PendingRegistration.id))
            created = consumed is not None and not _account_exists(db, pending.email)
            if created:
                user = User(email=pending.email, last_login_at=now)
                db.add(user)
                db.flush()
                db.add(PasswordCredential(
                    user_id=user.id, login_email=pending.email, password_hash=pending.password_hash,
                ))
                create_private_workspace(db, user.id)
                db.execute(delete(PendingRegistration).where(PendingRegistration.email == pending.email))
        if not created:
            raise verification_failed()
        return Response(status_code=204)

    @router.post("/login", status_code=204)
    def login(body: Credentials, request: Request):
        # Malformed addresses are counted and hashed like any unknown account.
        email = normalize_email(body.email)
        _limit(request, "login", LOGIN_LIMIT, email or body.email.strip().lower())
        factory = request.app.state.db_session_factory
        with factory() as db:
            found = db.execute(
                select(PasswordCredential.user_id, PasswordCredential.password_hash)
                .where(PasswordCredential.login_email == email)
            ).one_or_none()
        matched = verify_password(found.password_hash if found else _dummy_hash(), body.password)
        if not found or not matched:
            raise invalid_credentials()
        upgraded = (hash_password(body.password)
                    if needs_rehash(found.password_hash) and not password_problem(body.password) else None)
        with factory.begin() as db:
            now = datetime.now(UTC)
            user = db.scalar(select(User).where(User.id == found.user_id).with_for_update())
            credential = db.get(PasswordCredential, found.user_id)
            workspace_id = db.scalar(
                select(WorkspaceMember.workspace_id)
                .where(WorkspaceMember.user_id == found.user_id)
                .order_by(WorkspaceMember.joined_at, WorkspaceMember.workspace_id)
                .limit(1).with_for_update()
            )
            if (user is None or not user.is_active or workspace_id is None
                    or credential is None or credential.password_hash != found.password_hash):
                raise invalid_credentials()
            if upgraded:
                credential.password_hash = upgraded
            user.last_login_at = now
            previous = request.cookies.get(SESSION)
            if previous:
                try:
                    db.execute(update(ConsoleSession).where(
                        ConsoleSession.token_digest == token_digest(settings, "session", previous),
                        ConsoleSession.revoked_at.is_(None),
                    ).values(revoked_at=now))
                except ValueError:
                    pass  # A malformed cookie names no session.
            raw = issue_session(db, settings, user.id, workspace_id, now)
        response = Response(status_code=204)
        set_session_cookie(response, raw, int(LIFETIME.total_seconds()))
        return response

    return router
