"""Owner-only gateway credentials for the selected member workspace."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.errors import ConsoleValidationRoute, GatewayError
from app.api.sessions import Principal, current_member, denied
from app.db.models import ApiKey
from app.db.session import get_db_session
from app.gateway.schemas import ErrorDetail
from app.workspaces.keys import create_key, revoke_key

router = APIRouter(prefix="/api/v1/api-keys", tags=["API keys"], route_class=ConsoleValidationRoute)


def owner_workspace(member: Principal = Depends(current_member)) -> UUID:
    if member.role != "owner":
        raise denied()
    return member.row.workspace_id


class NewKey(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    expires_at: AwareDatetime | None = None

    @field_validator("name")
    @classmethod
    def safe_label(cls, value: str) -> str:
        if not value.isprintable() or "sv_live_" in value:
            raise ValueError("Use a descriptive label only.")
        return value

    @field_validator("expires_at")
    @classmethod
    def future(cls, value: datetime | None) -> datetime | None:
        if value is not None and value <= datetime.now(UTC):
            raise ValueError("Expiration must be in the future.")
        return value


class KeyInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    key_prefix: str
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None
    is_active: bool


class IssuedKey(BaseModel):
    id: UUID
    key: str = Field(repr=False)


def unavailable() -> GatewayError:
    return GatewayError(503, ErrorDetail(
        type="server_error", code="keys_unavailable", message="Key management unavailable.",
    ))


@router.get("")
def list_keys(workspace: UUID = Depends(owner_workspace),
              db: Session = Depends(get_db_session)) -> list[KeyInfo]:
    try:
        rows = db.scalars(select(ApiKey).where(ApiKey.workspace_id == workspace)
                          .order_by(ApiKey.created_at.desc(), ApiKey.id))
        result = [KeyInfo.model_validate(row) for row in rows]
        db.commit()
        return result
    except SQLAlchemyError:
        db.rollback()
        raise unavailable() from None


@router.post("", status_code=201)
def issue(body: NewKey, request: Request, workspace: UUID = Depends(owner_workspace),
          db: Session = Depends(get_db_session)) -> IssuedKey:
    pepper = request.app.state.settings.gateway_key_pepper.get_secret_value()
    try:
        key_id, token = create_key(db, workspace, body.name, pepper, expires_at=body.expires_at)
        db.commit()
    except (SQLAlchemyError, ValueError):
        db.rollback()
        raise unavailable() from None
    return IssuedKey(id=key_id, key=token)


@router.delete("/{key_id}", status_code=204)
def revoke(key_id: UUID, workspace: UUID = Depends(owner_workspace),
           db: Session = Depends(get_db_session)):
    try:
        if not revoke_key(db, workspace, key_id):
            raise GatewayError(404, ErrorDetail(
                type="invalid_request_error", code="key_not_found", message="Key not found.",
            ))
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise unavailable() from None
