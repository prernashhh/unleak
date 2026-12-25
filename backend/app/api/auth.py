"""Authentication and local-only console guards for API routes."""

import ipaddress
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import GatewayError
from app.db.models import Workspace
from app.db.session import get_db_session
from app.gateway.schemas import ErrorDetail
from app.workspaces.keys import GatewayIdentity, authenticate

_FORWARDED_HEADERS = ("x-forwarded-for", "forwarded", "x-real-ip", "x-forwarded-host")


def require_gateway_key(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(HTTPBearer(auto_error=False)),
    session: Session = Depends(get_db_session),
) -> GatewayIdentity:
    if credentials and len(request.headers.getlist("authorization")) == 1:
        pepper = request.app.state.settings.gateway_key_pepper.get_secret_value()
        if len(pepper.strip()) < 32:
            raise GatewayError(503, ErrorDetail(
                type="server_error", code="auth_unavailable", message="Gateway authentication unavailable"
            ))
        identity = authenticate(session, credentials.credentials, pepper)
        if identity:
            return identity
    raise GatewayError(401, ErrorDetail(
        type="authentication_error", code="invalid_api_key", message="Invalid gateway credentials"
    ))


def _is_loopback_client(host: str | None, env: str) -> bool:
    if not host:
        return False
    if env == "test" and host == "testclient":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def require_local_console_workspace(
    request: Request,
    session: Session = Depends(get_db_session),
) -> UUID:
    """Allow local-only console management for the single seeded workspace without gateway keys."""
    if request.headers.getlist("authorization"):
        raise GatewayError(403, ErrorDetail(
            type="authentication_error",
            code="console_auth_rejected",
            message="Gateway credentials cannot access console management endpoints.",
        ))

    settings = request.app.state.settings
    if not settings.console_local_only:
        raise GatewayError(503, ErrorDetail(
            type="server_error",
            code="console_auth_required",
            message="Console authentication is required when local-only mode is disabled.",
        ))

    if any(header in request.headers for header in _FORWARDED_HEADERS):
        raise GatewayError(403, ErrorDetail(
            type="authentication_error",
            code="local_console_only",
            message="Console management endpoints are restricted to local connections.",
        ))

    client_host = request.client.host if request.client else None
    if not _is_loopback_client(client_host, settings.env):
        raise GatewayError(403, ErrorDetail(
            type="authentication_error",
            code="local_console_only",
            message="Console management endpoints are restricted to local connections.",
        ))

    workspace_id = session.scalar(
        select(Workspace.id).where(Workspace.slug == settings.default_workspace_slug)
    )
    if workspace_id is None:
        raise GatewayError(503, ErrorDetail(
            type="server_error",
            code="workspace_unavailable",
            message="Default workspace is not initialized.",
        ))
    return workspace_id
