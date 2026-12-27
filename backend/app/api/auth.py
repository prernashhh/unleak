"""Authentication and local-only console guards for API routes."""

import ipaddress
import re
import sys
from pathlib import Path
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.errors import GatewayError, gateway_error_response
from app.config import Settings
from app.db.models import Workspace
from app.db.session import get_db_session
from app.gateway.schemas import ErrorDetail
from app.workspaces.keys import GatewayIdentity, authenticate

_LOCAL_ORIGIN = re.compile(r"https?://(?:localhost|127\.0\.0\.1|\[::1\])(?::[1-9][0-9]{0,4})?")


class ConsoleBoundary:
    """Validate console authorities before CORS, body parsing and route execution."""

    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.google = settings.console_auth == "google"
        self.production = settings.env == "production"
        self.production_hosts = {host.lower() for host in settings.production_hosts}
        names = ("localhost", "127.0.0.1", "[::1]")
        self.hosts = {f"{name}:{settings.port}" for name in names}
        if settings.port in (80, 443):
            self.hosts.update(names)
        if settings.env == "test":
            self.hosts.add("testserver")
        self.origins = {
            origin for origin in settings.cors_origins if _LOCAL_ORIGIN.fullmatch(origin)
        }

    def trusted(self, scope: Scope) -> bool:
        headers = Headers(scope=scope)
        hosts = headers.getlist("host")
        if len(hosts) != 1 or hosts[0].lower() not in self.hosts:
            return False
        origins = headers.getlist("origin")
        if self.google:
            if hosts != ["localhost:8000"] or scope["scheme"] != "http":
                return False
            if origins:
                return origins == ["http://localhost:5173"]
            if scope["path"] == "/api/v1/auth/google/callback" and scope["method"] == "GET":
                return True
        if not origins:
            return "cross-site" not in headers.getlist("sec-fetch-site")
        return len(origins) == 1 and origins[0] in self.origins

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"].startswith("/api/v1/auth/"):
            # Uvicorn formats the request target from this scope on response start.
            query = scope["query_string"]
            scope["query_string"] = b""
            if self.google and scope["path"] == "/api/v1/auth/google/callback":
                scope.setdefault("state", {})["oauth_query"] = query
        if scope["type"] == "http":
            original_send = send
            started = False

            async def private_send(message: Message) -> None:
                nonlocal started
                if message["type"] == "http.response.start":
                    started = True
                    headers = MutableHeaders(scope=message)
                    headers["cache-control"] = "no-store"
                    headers["referrer-policy"] = "no-referrer"
                    headers["x-content-type-options"] = "nosniff"
                    headers["x-frame-options"] = "DENY"
                    if self.production or scope["path"].startswith(("/api/", "/v1/")):
                        headers["content-security-policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
                    if self.production and scope["scheme"] == "https":
                        headers["strict-transport-security"] = "max-age=31536000"
                await original_send(message)

            send = private_send
            if self.production:
                hosts = Headers(scope=scope).getlist("host")
                if len(hosts) != 1 or hosts[0].lower() not in self.production_hosts:
                    error = GatewayError(400, ErrorDetail(
                        type="invalid_request_error", code="invalid_host", message="Invalid host.",
                    ))
                    response = await gateway_error_response(Request(scope), error)
                    await response(scope, receive, send)
                    return
                if scope["path"].startswith("/api/v1/"):
                    error = GatewayError(404, ErrorDetail(
                        type="invalid_request_error", code="not_found", message="Not found.",
                    ))
                    response = await gateway_error_response(Request(scope), error)
                    await response(scope, receive, send)
                    return
        if scope["type"] == "http" and scope["path"].startswith("/api/v1/") and not self.trusted(scope):
            error = GatewayError(403, ErrorDetail(
                type="authentication_error", code="untrusted_console_request",
                message="Untrusted console request.",
            ))
            response = await gateway_error_response(Request(scope), error)
            await response(scope, receive, send)
            return
        try:
            await self.app(scope, receive, send)
        except Exception:
            if not self.production or scope["type"] != "http":
                raise
            if started:
                raise RuntimeError("Response interrupted") from None
            error = GatewayError(500, ErrorDetail(
                type="server_error", code="internal_error", message="Request failed.",
            ))
            response = await gateway_error_response(Request(scope), error)
            await response(scope, receive, send)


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


def docker_console_peer(settings: Settings) -> str | None:
    """Pin one Linux bridge peer at startup for the loopback-published Compose service."""
    if not (
        settings.console_docker_bridge and settings.env == "development"
        and settings.console_local_only and Path("/.dockerenv").is_file()
    ):
        return None
    try:
        routes = Path("/proc/net/route").read_text(encoding="ascii").splitlines()[1:]
        defaults = [row for row in map(str.split, routes) if row[1] == "00000000"]
        if len(defaults) != 1:
            return None
        route = defaults[0]
        # A usable default route must have both RTF_UP and RTF_GATEWAY set.
        if route[7] != "00000000" or (int(route[3], 16) & 3) != 3 or len(route[2]) != 8:
            return None
        peer = ipaddress.IPv4Address(int.from_bytes(bytes.fromhex(route[2]), sys.byteorder))
        if peer.is_private and not (peer.is_reserved or peer.is_link_local or peer.is_unspecified):
            return str(peer)
    except (OSError, IndexError, ValueError):
        pass
    return None


def _is_loopback_client(host: str | None, env: str) -> bool:
    if not host:
        return False
    if env == "test" and host == "testclient":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def require_local_peer(request: Request) -> None:
    if request.headers.getlist("authorization"):
        raise GatewayError(403, ErrorDetail(
            type="authentication_error",
            code="console_auth_rejected",
            message="Gateway credentials cannot access console management endpoints.",
        ))

    settings = request.app.state.settings
    if settings.env == "production" or not settings.console_local_only:
        raise GatewayError(503, ErrorDetail(
            type="server_error",
            code="console_auth_required",
            message="Console authentication is required when local-only mode is disabled.",
        ))

    if any(
        name in ("forwarded", "x-real-ip") or name.startswith("x-forwarded-")
        for name in request.headers
    ):
        raise GatewayError(403, ErrorDetail(
            type="authentication_error",
            code="local_console_only",
            message="Console management endpoints are restricted to local connections.",
        ))

    client_host = request.client.host if request.client else None
    bridge_peer = request.app.state.console_peer
    if not _is_loopback_client(client_host, settings.env) and not (
        bridge_peer and client_host == bridge_peer
    ):
        raise GatewayError(403, ErrorDetail(
            type="authentication_error",
            code="local_console_only",
            message="Console management endpoints are restricted to local connections.",
        ))


def require_local_console_workspace(
    request: Request,
    session: Session = Depends(get_db_session),
) -> UUID:
    """Never fall back to the seed when Google mode is selected."""
    require_local_peer(request)
    settings = request.app.state.settings
    if settings.console_auth != "local":
        raise GatewayError(403, ErrorDetail(
            type="authentication_error", code="console_auth_required",
            message="Member console access unavailable.",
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
