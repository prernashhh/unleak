"""FastAPI application factory for Sieve."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.chat import router as chat_router
from app.api.errors import GatewayError, gateway_error_response
from app.api.health import router as health_router
from app.config import Settings, get_settings
from app.db.session import create_engine_from_settings, create_session_factory


@asynccontextmanager
async def _lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Initialize and dispose database engine resources for the app lifecycle."""
    settings: Settings = application.state.settings
    engine = create_engine_from_settings(settings)
    application.state.db_engine = engine
    application.state.db_session_factory = create_session_factory(engine)
    try:
        yield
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
    application.add_exception_handler(GatewayError, gateway_error_response)

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    application.include_router(health_router)
    application.include_router(chat_router)
    return application


app = create_app()
