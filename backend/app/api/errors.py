"""Fixed gateway errors. Never serialize exceptions, field paths or submitted values."""

import asyncio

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


def _refused(code: str, message: str) -> GatewayError:
    return GatewayError(400, ErrorDetail(type="invalid_request_error", code=code, message=message))


def message_too_long(max_chars: int | None = None) -> GatewayError:
    limit = f" of {max_chars:,} characters" if max_chars else " the model can inspect"
    return _refused(
        "message_too_long",
        f"A message is over the limit{limit}. Shorten it or split it into smaller requests.",
    )


def too_many_messages(max_messages: int) -> GatewayError:
    return _refused(
        "too_many_messages",
        f"Too many messages. Send at most {max_messages}, for example by dropping older history.",
    )


async def _bounded_form(request: Request) -> Request:
    body = bytearray()
    limit = min(65536, request.app.state.settings.max_request_bytes)
    try:
        async with asyncio.timeout(10):
            async for chunk in request.stream():
                if len(body) + len(chunk) > limit:
                    raise GatewayError(413, ErrorDetail(
                        type="invalid_request_error", code="request_too_large", message="Request body too large.",
                    ))
                body.extend(chunk)
    except TimeoutError:
        raise GatewayError(408, ErrorDetail(
            type="invalid_request_error", code="request_timeout", message="Request body timed out.",
        )) from None

    async def receive():
        nonlocal body
        if body is None:
            return await request.receive()
        payload, body = bytes(body), None
        return {"type": "http.request", "body": payload, "more_body": False}

    return Request(request.scope, receive)


class ConsoleValidationRoute(APIRoute):
    """Suppress request diagnostics, including errors from merged policy patches."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def sanitized(request: Request):
            try:
                if self.body_field is not None:
                    request = await _bounded_form(request)
                return await handler(request)
            except (RequestValidationError, ValidationError):
                raise invalid_parameters() from None

        return sanitized
