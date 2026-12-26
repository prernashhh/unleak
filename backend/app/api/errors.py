"""Fixed gateway errors. Never serialize exceptions, field paths or submitted values."""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import ValidationError

from app.gateway.schemas import ErrorDetail, ErrorResponse


class GatewayError(Exception):
    def __init__(self, status: int, detail: ErrorDetail):
        self.status = status
        self.body = ErrorResponse(error=detail)


async def gateway_error_response(request: Request, exc: GatewayError) -> JSONResponse:
    return JSONResponse(
        exc.body.model_dump(),
        status_code=exc.status,
        headers={"WWW-Authenticate": "Bearer"}
        if exc.status == 401 and exc.body.error.code == "invalid_api_key" else None,
    )


def invalid_parameters() -> GatewayError:
    return GatewayError(422, ErrorDetail(
        type="invalid_request_error", code="invalid_parameters", message="Invalid request parameters."
    ))


class ConsoleValidationRoute(APIRoute):
    """Suppress request diagnostics, including errors from merged policy patches."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def sanitized(request: Request):
            try:
                return await handler(request)
            except (RequestValidationError, ValidationError):
                raise invalid_parameters() from None

        return sanitized
