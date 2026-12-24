"""Fixed gateway errors. Never serialize exceptions, field paths or submitted values."""

from fastapi import Request
from fastapi.responses import JSONResponse

from app.gateway.schemas import ErrorDetail, ErrorResponse


class GatewayError(Exception):
    def __init__(self, status: int, detail: ErrorDetail):
        self.status = status
        self.body = ErrorResponse(error=detail)


async def gateway_error_response(request: Request, exc: GatewayError) -> JSONResponse:
    return JSONResponse(
        exc.body.model_dump(),
        status_code=exc.status,
        headers={"WWW-Authenticate": "Bearer"} if exc.status == 401 else None,
    )
