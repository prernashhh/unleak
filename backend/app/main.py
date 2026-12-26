"""FastAPI application factory for Sieve."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.auth import ConsoleBoundary, docker_console_peer
from app.api.api_keys import router as api_keys_router
from app.api.chat import router as chat_router
from app.api.errors import GatewayError, gateway_error_response
from app.api.health import router as health_router
from app.api.google import google_router
from app.api.password import password_router
from app.api.playground import router as playground_router
from app.api.policies import router as policies_router
from app.api.requests import router as requests_router
from app.api.sessions import router as sessions_router
from app.config import Settings, get_settings
from app.db.session import create_engine_from_settings, create_session_factory
from app.detection.injection import InjectionScanner
from app.mail import create_mailer


class ConsoleCORS(CORSMiddleware):
    """Credentialed CORS is restricted to console routes in Google mode."""

    def __init__(self, app: ASGIApp, settings: Settings):
        methods = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
        super().__init__(
            app, allow_origins=settings.cors_origins, allow_methods=methods,
            allow_headers=["Authorization", "Content-Type"],
        )
        self.google = settings.console_auth == "google"
        self.console = CORSMiddleware(
            app, allow_origins=[settings.console_origin], allow_credentials=True,
            allow_methods=methods,
            allow_headers=["Content-Type", "X-Sieve-CSRF"],
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if self.google and scope["type"] == "http" and scope["path"].startswith("/api/v1/"):
            return await self.console(scope, receive, send)
        return await super().__call__(scope, receive, send)


@asynccontextmanager
async def _lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Require a verified offline classifier before serving requests."""
    settings: Settings = application.state.settings
    engine = create_engine_from_settings(settings)
    application.state.db_engine = engine
    application.state.db_session_factory = create_session_factory(engine)
    try:
        scanner = await asyncio.to_thread(
            InjectionScanner, settings.injection_concurrency, settings.injection_timeout_seconds
        )
        application.state.injection_scanner = scanner
        try:
            yield
        finally:
            application.state.injection_scanner = None
            await asyncio.to_thread(scanner.close)
    finally:
        engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the Sieve FastAPI application."""
    resolved_settings = settings or get_settings()

    application = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        debug=resolved_settings.debug,
        lifespan=_lifespan,
    )
    application.state.settings = resolved_settings
    application.state.console_peer = docker_console_peer(resolved_settings)
    application.state.injection_scanner = None
    application.add_exception_handler(GatewayError, gateway_error_response)

    google = resolved_settings.console_auth == "google"
    if google:
        application.include_router(google_router(resolved_settings))
        application.include_router(sessions_router)
        application.include_router(api_keys_router)
        if resolved_settings.password_auth_enabled:
            application.include_router(password_router(resolved_settings))
            application.state.mailer = create_mailer(resolved_settings)

    application.add_middleware(ConsoleCORS, settings=resolved_settings)
    application.add_middleware(ConsoleBoundary, settings=resolved_settings)

    application.include_router(health_router)
    application.include_router(chat_router)
    application.include_router(policies_router)
    application.include_router(requests_router)
    application.include_router(playground_router)
    return application


app = create_app()
