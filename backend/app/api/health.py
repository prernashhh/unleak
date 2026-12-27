"""Health check endpoint for Sieve backend."""

from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from app.config import Settings

router = APIRouter(tags=["health"])


@router.get("/ready", responses={503: {"description": "Detectors unavailable"}})
async def detector_readiness(request: Request, response: Response) -> dict[str, str]:
    """Read lifecycle state without running inference or occupying a worker."""
    response.headers["Cache-Control"] = "no-store"
    if request.app.state.injection_scanner is None:
        response.status_code = 503
        return {"status": "not_ready"}
    return {"status": "ready"}


class HealthResponse(BaseModel):
    """Sanitized service health status payload."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str


@router.get("/health", response_model=HealthResponse)
async def get_health(request: Request) -> HealthResponse:
    """Return service liveness metadata without exposing sensitive config."""
    settings: Settings = request.app.state.settings
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.env,
    )
