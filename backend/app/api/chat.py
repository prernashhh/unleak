"""Authenticated chat completions with deterministic policy enforcement."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.auth import require_gateway_key
from app.api.errors import GatewayError
from app.db.session import get_db_session
from app.detection.service import InspectionFailed
from app.gateway.protection import PolicyBlockedError, protected_chat
from app.gateway.redaction import RedactionFailed
from app.gateway.schemas import ChatCompletionRequest, ChatCompletionResponse, ErrorDetail, ErrorResponse
from app.gateway.service import resolve_provider
from app.policies.configuration import list_policies
from app.policies.schemas import PolicyDecision, StoredPolicy
from app.providers.errors import (
    InvalidProviderResponse,
    ProviderError,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.workspaces.keys import GatewayIdentity

router = APIRouter()


def _load_workspace_policies(session: Session, workspace_id: UUID) -> list[StoredPolicy]:
    """Load enabled workspace policies, failing closed on stored configuration errors."""
    try:
        return list_policies(session, workspace_id, enabled_only=True)
    except (ValidationError, ValueError):
        raise PolicyBlockedError(
            "request", PolicyDecision(action="block", reason_codes=("invalid_policy",))
        ) from None


async def parse_chat_request(
    request: Request,
    identity: GatewayIdentity = Depends(require_gateway_key),
) -> ChatCompletionRequest:
    settings = request.app.state.settings
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise GatewayError(415, ErrorDetail(
            type="invalid_request_error", code="unsupported_media_type", message="Expected application/json."
        ))

    # Count actual bytes, including whitespace, even without Content-Length.
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > settings.max_request_bytes:
            raise GatewayError(413, ErrorDetail(
                type="invalid_request_error", code="request_too_large", message="Request body too large."
            ))
        body.extend(chunk)
    try:
        return ChatCompletionRequest.model_validate_json(body, context=settings)
    except ValidationError:
        raise GatewayError(400, ErrorDetail(
            type="invalid_request_error",
            code="invalid_request",
            message="Expected non-streaming text chat with supported fields and limits only.",
        )) from None


@router.post(
    "/v1/chat/completions",
    response_model_exclude_none=True,
    responses={status: {"model": ErrorResponse} for status in (400, 401, 403, 413, 415, 429, 502, 503, 504)},
    openapi_extra={"requestBody": {
        "required": True,
        "content": {"application/json": {"schema": ChatCompletionRequest.model_json_schema(
            ref_template="#/paths/~1v1~1chat~1completions/post/requestBody/content/application~1json/schema/$defs/{model}"
        )}},
    }},
)
async def chat_completions(
    request: Request,
    body: ChatCompletionRequest = Depends(parse_chat_request),
    identity: GatewayIdentity = Depends(require_gateway_key),
    session: Session = Depends(get_db_session),
) -> ChatCompletionResponse:
    try:
        provider = await run_in_threadpool(resolve_provider, session, identity.workspace_id, body.model)
        policies = await run_in_threadpool(_load_workspace_policies, session, identity.workspace_id)
        result = await protected_chat(
            provider,
            body,
            request.app.state.settings.provider_timeout_seconds,
            request.app.state.injection_scanner,
            workspace_id=identity.workspace_id,
            policies=policies,
        )
        request.state.threat_findings = result.threat_findings
        request.state.request_decision = result.request_decision
        request.state.response_decision = result.response_decision
        return result.response
    except PolicyBlockedError as exc:
        request.state.policy_decision = exc.decision
        message = (
            "Response blocked by security policy."
            if exc.direction == "response"
            else "Request blocked by security policy."
        )
        raise GatewayError(403, ErrorDetail(
            type="policy_error",
            code="policy_blocked",
            message=message,
        )) from None
    except (InspectionFailed, RedactionFailed):
        raise GatewayError(503, ErrorDetail(
            type="server_error", code="inspection_failed", message="Data protection unavailable."
        )) from None
    except ProviderError as exc:
        raise provider_error_response(exc) from None


def provider_error_response(exc: ProviderError) -> GatewayError:
    if isinstance(exc, ProviderRateLimited):
        return GatewayError(429, ErrorDetail(
            type="rate_limit_error", code="provider_rate_limited", message="Provider rate limit reached."
        ))
    if isinstance(exc, ProviderTimeout):
        status, code, message = 504, "provider_timeout", "Provider request timed out."
    elif isinstance(exc, ProviderUnavailable):
        status, code, message = 503, "provider_unavailable", "Provider unavailable."
    elif isinstance(exc, InvalidProviderResponse):
        status, code, message = 502, "invalid_provider_response", "Invalid provider response."
    else:
        status, code, message = 502, "provider_error", "Provider request failed."
    return GatewayError(status, ErrorDetail(type="server_error", code=code, message=message))
