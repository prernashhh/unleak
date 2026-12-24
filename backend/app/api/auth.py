"""Bearer authentication for gateway routes."""

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.api.errors import GatewayError
from app.db.session import get_db_session
from app.gateway.schemas import ErrorDetail
from app.workspaces.keys import GatewayIdentity, authenticate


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
