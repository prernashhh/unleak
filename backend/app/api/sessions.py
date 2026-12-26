"""Member sessions for the localhost Google console."""

import hmac
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth import require_local_console_workspace, require_local_peer
from app.api.errors import ConsoleValidationRoute, GatewayError
from app.config import Settings
from app.console_identity import new_console_token, token_digest
from app.db.models import ConsoleSession, User, Workspace, WorkspaceMember
from app.db.session import get_db_session
from app.gateway.schemas import ErrorDetail

SESSION = "sieve_local_session"
IDLE = timedelta(minutes=30)
LIFETIME = timedelta(hours=12)
router = APIRouter(prefix="/api/v1/session", route_class=ConsoleValidationRoute)


def issue_session(db: Session, settings: Settings, user_id: UUID, workspace_id: UUID,
                  now: datetime, deadline: datetime | None = None, *, google_verified=False) -> str:
    deadline = deadline or now + LIFETIME
    raw = new_console_token()
    db.add(ConsoleSession(
        user_id=user_id, workspace_id=workspace_id, kind="member",
        google_verified_at=now if google_verified else None,
        token_digest=token_digest(settings, "session", raw),
        issued_at=now, last_seen_at=now,
        idle_expires_at=min(now + IDLE, deadline), absolute_expires_at=deadline,
    ))
    return raw


def set_session_cookie(response: Response, raw: str, seconds: int) -> None:
    # Google mode is restricted to the registered localhost HTTP origin.
    response.set_cookie(SESSION, raw, max_age=seconds, httponly=True, samesite="lax")


def denied(status: int = 403) -> GatewayError:
    code, message = {
        401: ("session_required", "Sign in required."),
        403: ("access_denied", "Access denied."),
        404: ("workspace_not_found", "Workspace not found."),
        503: ("session_unavailable", "Session unavailable."),
    }[status]
    return GatewayError(status, ErrorDetail(
        type="server_error" if status == 503 else "authentication_error",
        code=code, message=message,
    ))


@dataclass(frozen=True)
class Principal:
    row: ConsoleSession
    role: str
    csrf: str = field(repr=False)


def authenticate_member(request: Request, db: Session) -> Principal:
    settings = request.app.state.settings
    raw = request.cookies.get(SESSION)
    if not raw or sum(
        part.strip().partition("=")[0] == SESSION
        for header in request.headers.getlist("cookie") for part in header.split(";")
    ) != 1:
        raise denied(401)
    try:
        digest = token_digest(settings, "session", raw)
    except ValueError:
        raise denied(401) from None
    # Lock membership before the session, matching deactivation and cascade order.
    role = db.scalar(
        select(WorkspaceMember.role).join(User).join_from(WorkspaceMember, ConsoleSession)
        .where(ConsoleSession.token_digest == digest, User.is_active.is_(True))
        .with_for_update(read=True, of=[User, WorkspaceMember])
    )
    if role not in ("owner", "editor", "viewer"):
        raise denied(401)
    row = db.scalar(
        select(ConsoleSession)
        .where(ConsoleSession.token_digest == digest, ConsoleSession.kind == "member",
               ConsoleSession.revoked_at.is_(None))
        .with_for_update()
    )
    now = datetime.now(UTC)
    if (row is None or now < row.issued_at
            or now >= min(row.idle_expires_at, row.absolute_expires_at)):
        raise denied(401)

    csrf = token_digest(settings, "csrf", raw).hex()
    if request.method not in ("GET", "HEAD"):
        supplied = request.headers.getlist("x-sieve-csrf")
        if (request.headers.getlist("origin") != [settings.console_origin]
                or len(supplied) != 1
                or not hmac.compare_digest(supplied[0].encode(), csrf.encode())):
            raise denied()

    row.last_seen_at = now
    row.idle_expires_at = min(now + IDLE, row.absolute_expires_at)
    return Principal(row, role, csrf)


def current_member(request: Request, db: Session = Depends(get_db_session)) -> Principal:
    require_local_peer(request)
    try:
        return authenticate_member(request, db)
    except GatewayError:
        raise
    except Exception:
        db.rollback()
        raise denied(503) from None


def console_workspace(request: Request, db: Session = Depends(get_db_session)) -> UUID:
    if request.app.state.settings.console_auth == "local":
        return require_local_console_workspace(request, db)
    return current_member(request, db).row.workspace_id


def policy_workspace(request: Request, db: Session = Depends(get_db_session)) -> UUID:
    if request.app.state.settings.console_auth == "local":
        return require_local_console_workspace(request, db)
    member = current_member(request, db)
    if request.method != "GET" and member.role not in ("owner", "editor"):
        raise denied()
    return member.row.workspace_id


class SwitchWorkspace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace_id: UUID


@router.get("")
def session_info(member: Principal = Depends(current_member), db: Session = Depends(get_db_session)):
    try:
        email, name = db.execute(
            select(User.email, Workspace.name).select_from(WorkspaceMember)
            .join(User).join(Workspace)
            .where(WorkspaceMember.workspace_id == member.row.workspace_id,
                   WorkspaceMember.user_id == member.row.user_id)
        ).one()
    except Exception:
        db.rollback()
        raise denied(503) from None
    result = {
        "email": email, "workspace_name": name,
        "user_id": member.row.user_id, "workspace_id": member.row.workspace_id,
        "role": member.role, "csrf_token": member.csrf,
        "idle_expires_at": member.row.idle_expires_at,
        "absolute_expires_at": member.row.absolute_expires_at,
    }
    commit_session(db)
    return result


def commit_session(db: Session) -> None:
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise denied(503) from None


@router.delete("", status_code=204)
def logout(member: Principal = Depends(current_member), db: Session = Depends(get_db_session)):
    member.row.revoked_at = datetime.now(UTC)
    commit_session(db)
    response = Response(status_code=204)
    response.delete_cookie(SESSION, httponly=True, samesite="lax")
    return response


@router.post("/workspace", status_code=204)
def switch_workspace(body: SwitchWorkspace, request: Request,
                     member: Principal = Depends(current_member),
                     db: Session = Depends(get_db_session)):
    row = member.row
    try:
        target = db.get(WorkspaceMember, (body.workspace_id, row.user_id),
                        with_for_update={"read": True})
        if target is None:
            raise denied(404)
        now = datetime.now(UTC)
        deadline = row.absolute_expires_at
        if now >= min(deadline, row.idle_expires_at):
            raise denied(401)
        row.revoked_at = now
        raw = issue_session(db, request.app.state.settings, row.user_id,
                            target.workspace_id, now, deadline)
        db.commit()
    except GatewayError:
        raise
    except Exception:
        db.rollback()
        raise denied(503) from None
    response = Response(status_code=204)
    set_session_cookie(response, raw, int((deadline - now).total_seconds()))
    return response
