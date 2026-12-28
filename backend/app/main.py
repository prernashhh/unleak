import asyncio
import ctypes
import gc
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.auth import ConsoleBoundary, docker_console_peer
from app.api.api_keys import router as api_keys_router
from app.api.capacity import InspectionCapacity
from app.api.chat import router as chat_router
from app.api.errors import GatewayError, gateway_error_response
from app.api.health import router as health_router
from app.api.google import google_router
from app.api.password import password_router
from app.api.playground import router as playground_router
from app.api.policies import router as policies_router
from app.api.requests import router as requests_router
from app.api.sessions import router as sessions_router
from app.config import Settings, get_settings, validate_database
from app.db.session import create_engine_from_settings, create_session_factory
from app.detection.injection import InjectionScanner
from app.detection.schemas import DetectionInput
from app.detection.service import InspectionFailed
from app.gateway.protection import inspect_content
from app.mail import create_mailer


class ConsoleCORS(CORSMiddleware):
    """Credentialed CORS is restricted to console routes in Google mode."""

    def __init__(self, app: ASGIApp, settings: Settings):
        methods = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
        super().__init__(
            app, allow_origins=[o for o in settings.cors_origins if o not in ("*", "null")], allow_methods=methods,
            allow_headers=["Authorization", "Content-Type"],
        )
        self.google = settings.console_auth == "google"
        self.console = CORSMiddleware(
            app, allow_origins=[settings.console_origin], allow_credentials=True,
            allow_methods=methods,
            allow_headers=["Content-Type", "X-Unleak-CSRF"],
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if self.google and scope["type"] == "http" and scope["path"].startswith("/api/v1/"):
            return await self.console(scope, receive, send)
        return await super().__call__(scope, receive, send)


def _release_free_memory() -> None:
    """Return memory freed by model loading. glibc otherwise keeps it for the process."""
    gc.collect()
    if sys.platform == "linux":
        trim = getattr(ctypes.CDLL(None), "malloc_trim", None)
        if trim:
            trim(0)


@asynccontextmanager
async def _lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Publish the scanner only after both production inspection paths succeed."""
    settings: Settings = application.state.settings
    engine = create_engine_from_settings(settings)
    application.state.db_engine = engine
    application.state.db_session_factory = create_session_factory(engine)
    try:
        scanner = await asyncio.to_thread(
            InjectionScanner, settings.injection_concurrency, settings.injection_timeout_seconds
        )
        try:
            probe = DetectionInput(direction="request", messages=["Contact probe@example.org."])
            findings = await asyncio.to_thread(inspect_content, probe)
            if not any(f.detector == "pii" and f.category == "EMAIL_ADDRESS" for f in findings):
                raise InspectionFailed("PII startup check failed")
            await scanner.score_all(probe)
            _release_free_memory()
            application.state.injection_scanner = scanner
            yield
        finally:
            application.state.injection_scanner = None
            await asyncio.to_thread(scanner.close)
    finally:
        await asyncio.to_thread(engine.dispose)


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    validate_database(resolved_settings)
    production = resolved_settings.env == "production"
    if production and (
        resolved_settings.debug or resolved_settings.db_echo or resolved_settings.console_docker_bridge
        or resolved_settings.console_auth != "local" or resolved_settings.password_auth_enabled
        or resolved_settings.email_enabled or resolved_settings.external_forwarding_enabled
        or resolved_settings.default_provider != "mock"
        or resolved_settings.log_level.upper() in ("DEBUG", "TRACE")
        or len(resolved_settings.gateway_key_pepper.get_secret_value().strip()) < 32
        or not resolved_settings.production_hosts
        or any(not host or any(c.isspace() or c in "*/?#@" for c in host)
               for host in resolved_settings.production_hosts)
    ):
        raise RuntimeError("Unsafe or incomplete production gateway configuration")

    application = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        debug=resolved_settings.debug,
        openapi_url=None if production else "/openapi.json",
        lifespan=_lifespan,
    )
    application.state.settings = resolved_settings
    application.state.console_peer = docker_console_peer(resolved_settings)
    application.state.injection_scanner = None
    application.state.inspection_capacity = InspectionCapacity()
    application.add_exception_handler(GatewayError, gateway_error_response)

    google = resolved_settings.console_auth == "google"
    if google:
        application.include_router(google_router(resolved_settings))
        application.include_router(sessions_router)
        application.include_router(api_keys_router)
        if resolved_settings.password_auth_enabled:
            application.include_router(password_router(resolved_settings))
            application.state.mailer = create_mailer(resolved_settings)

    if not production:
        application.add_middleware(ConsoleCORS, settings=resolved_settings)
    application.add_middleware(ConsoleBoundary, settings=resolved_settings)

    application.include_router(health_router)
    application.include_router(chat_router)
    if not production:
        application.include_router(policies_router)
        application.include_router(requests_router)
        application.include_router(playground_router)
    return application


app = create_app()
