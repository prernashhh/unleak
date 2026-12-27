"""Opt-in localhost Google sign-in."""

from collections import deque
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import monotonic, time
from urllib.parse import parse_qsl

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import update

from app.api.auth import require_local_peer
from app.api.sessions import LIFETIME, SESSION, issue_session, set_session_cookie
from app.config import Settings
from app.console_identity import (
    GOOGLE_ISSUER, PasswordAccountExists, new_console_token, provision_google_identity,
    token_digest, verify_console_token,
)
from app.db.models import ConsoleSession, OAuthAttempt
from app.rate_limits import hit

FLOW = "sieve_local_flow"
HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
AUTHORIZATION = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
KEYS = "https://www.googleapis.com/oauth2/v3/certs"


def oauth_client(settings, *, transport=None):
    from authlib.integrations.httpx_client import OAuth2Client

    if settings.env == "test" and transport is None:
        raise RuntimeError("Test OAuth requires an explicit transport")
    return OAuth2Client(
        settings.google_client_id, settings.google_client_secret.get_secret_value(),
        redirect_uri=settings.google_redirect_uri, scope="openid email",
        code_challenge_method="S256", token_endpoint_auth_method="client_secret_post",
        trust_env=False, follow_redirects=False, timeout=5, transport=transport,
    )


def verify_id_token(settings, encoded, jwks, nonce_digest):
    from joserfc import jwt
    from joserfc.jwk import KeySet

    token = jwt.decode(encoded, KeySet.import_key_set(jwks), algorithms=["RS256"])
    claims = token.claims
    audience = claims["aud"]
    if isinstance(audience, str):
        audience = [audience]
    now = time()
    if (
        not token.header.get("kid")
        or claims["iss"] not in (GOOGLE_ISSUER, "accounts.google.com")
        or not isinstance(audience, list)
        or settings.google_client_id not in audience
        or ((len(audience) > 1 or "azp" in claims)
            and claims.get("azp") != settings.google_client_id)
        or type(claims["iat"]) is not int or type(claims["exp"]) is not int
        or not 0 < claims["iat"] <= now < claims["exp"]
        or not claims.get("nbf", 0) <= now
        or not verify_console_token(settings, "nonce", claims["nonce"], nonce_digest)
    ):
        raise ValueError("Invalid identity")
    return claims


def failure(request: Request, status=400, reason="oauth"):
    if request.headers.get("sec-fetch-mode") == "navigate":
        origin = request.app.state.settings.console_origin
        response = RedirectResponse(origin + "/sign-in?error=" + reason, 303, headers=HEADERS)
    else:
        response = JSONResponse({"error": "sign_in_failed"}, status_code=status, headers=HEADERS)
    response.delete_cookie(FLOW, httponly=True, samesite="lax")
    return response


def google_router(settings: Settings) -> APIRouter:
    if (
        settings.env == "production" or settings.debug or settings.db_echo
        or not settings.console_local_only or settings.port != 8000
        or settings.console_origin != "http://localhost:5173"
        or settings.google_redirect_uri != "http://localhost:8000/api/v1/auth/google/callback"
        or settings.console_origin not in settings.cors_origins
        or not settings.google_client_id.strip()
        or not settings.google_client_secret.get_secret_value().strip()
    ):
        raise RuntimeError("Invalid localhost Google configuration")
    token_digest(settings, "session", new_console_token())
    router = APIRouter(prefix="/api/v1/auth/google", include_in_schema=False)
    starts = deque()
    lock = Lock()

    @router.post("/start")
    def start(request: Request):
        require_local_peer(request)
        if request.headers.get("origin") != settings.console_origin:
            return failure(request, 403)
        # Keep the rolling local guard across shared fixed-window boundaries.
        with lock:
            now = monotonic()
            while starts and starts[0] <= now - 900:
                starts.popleft()
            if len(starts) >= 30:
                return failure(request, 429)
            starts.append(now)
        try:
            if not hit(request.app.state.db_session_factory, settings, "oauth:start", "server",
                       30, timedelta(minutes=15)):
                return failure(request, 429)
            state, nonce, verifier = (new_console_token() for _ in range(3))
            with oauth_client(settings) as client:
                url, _ = client.create_authorization_url(
                    AUTHORIZATION, state=state, nonce=nonce, code_verifier=verifier,
                )
            issued = datetime.now(UTC)
            with request.app.state.db_session_factory.begin() as db:
                db.add(OAuthAttempt(
                    state_digest=token_digest(settings, "state", state),
                    nonce_digest=token_digest(settings, "nonce", nonce),
                    binding_digest=token_digest(settings, "binding", verifier),
                    issued_at=issued, expires_at=issued + timedelta(minutes=5),
                ))
            response = RedirectResponse(url, status_code=303, headers=HEADERS)
            response.set_cookie(FLOW, verifier, max_age=300, httponly=True, samesite="lax")
            return response
        except Exception:
            return failure(request, 503)

    @router.get("/callback")
    def callback(request: Request):
        require_local_peer(request)
        try:
            raw = request.scope["state"].pop("oauth_query")
            if len(raw) > 8192:
                return failure(request)
            pairs = parse_qsl(raw.decode("ascii"), keep_blank_values=True,
                              strict_parsing=True, max_num_fields=16)
            params = dict(pairs)
            if len(params) != len(pairs) or params.get("iss", GOOGLE_ISSUER) != GOOGLE_ISSUER:
                return failure(request)
            verifier = request.cookies[FLOW]
            state = token_digest(settings, "state", params["state"])
            binding = token_digest(settings, "binding", verifier)
        except (KeyError, ValueError):
            return failure(request)

        factory = request.app.state.db_session_factory
        try:
            with factory.begin() as db:
                now = datetime.now(UTC)
                nonce = db.scalar(update(OAuthAttempt).where(
                    OAuthAttempt.state_digest == state, OAuthAttempt.binding_digest == binding,
                    OAuthAttempt.consumed_at.is_(None), OAuthAttempt.issued_at <= now,
                    OAuthAttempt.expires_at > now,
                ).values(consumed_at=now).returning(OAuthAttempt.nonce_digest))
            if nonce is None or "error" in params or not params.get("code"):
                return failure(request)
            with oauth_client(settings) as client:
                tokens = client.fetch_token(
                    TOKEN, grant_type="authorization_code", code=params["code"],
                    code_verifier=verifier,
                )
                keys = client.request("GET", KEYS, withhold_token=True)
                keys.raise_for_status()
                try:
                    claims = verify_id_token(settings, tokens["id_token"], keys.json(), nonce)
                except Exception:
                    return failure(request)
        except (ValueError, KeyError):
            return failure(request)
        except Exception:
            return failure(request, 503)

        try:
            with factory.begin() as db:
                member = provision_google_identity(
                    db, issuer=claims["iss"], subject=claims["sub"], email=claims["email"],
                    email_verified=claims["email_verified"],
                )
                issued = datetime.now(UTC)
                previous = request.cookies.get(SESSION)
                if previous:
                    db.execute(update(ConsoleSession).where(
                        ConsoleSession.token_digest == token_digest(settings, "session", previous),
                        ConsoleSession.revoked_at.is_(None),
                    ).values(revoked_at=issued))
                session_token = issue_session(db, settings, member.user_id, member.workspace_id,
                                              issued, google_verified=True)
            response = RedirectResponse(settings.console_origin + "/overview", 303, headers=HEADERS)
            response.delete_cookie(FLOW, httponly=True, samesite="lax")
            set_session_cookie(response, session_token, int(LIFETIME.total_seconds()))
            return response
        except PasswordAccountExists:
            return failure(request, reason="password_account")
        except (PermissionError, ValueError, KeyError):
            return failure(request)
        except Exception:
            return failure(request, 503)

    return router
