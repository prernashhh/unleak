import asyncio
from time import perf_counter
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.auth import require_gateway_key
from app.api.capacity import inspection_slot
from app.api.errors import GatewayError, message_too_long, too_many_messages
from app.audit.schemas import AuditDecision, AuditFindingRecord, SecurityEventRecord
from app.audit.service import (
    INCOMPLETE,
    AuditPersistenceError,
    commit_audit,
    ensure_audit_ready,
    record_security_event,
    select_primary_policy_id,
    summarize_findings,
)
from app.db.session import get_db_session
from app.detection.service import InputTooLong, InspectionFailed
from app.gateway.protection import AuditTrace, PolicyBlockedError, protected_chat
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
from app.providers.groq import GroqProvider
from app.providers.mock import MockProvider
from app.rate_limits import reserve_groq_budget
from app.workspaces.keys import GatewayIdentity

router = APIRouter()
BODY_TIMEOUT_SECONDS = 10


def _load_workspace_policies(session: Session, workspace_id: UUID) -> list[StoredPolicy]:
    try:
        return list_policies(session, workspace_id, enabled_only=True)
    except (ValidationError, ValueError):
        raise PolicyBlockedError(
            "request", PolicyDecision(action="block", reason_codes=("invalid_policy",))
        ) from None


async def read_json_body(request: Request) -> bytearray:
    settings = request.app.state.settings
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        raise GatewayError(415, ErrorDetail(
            type="invalid_request_error", code="unsupported_media_type", message="Expected application/json."
        ))

    # Count actual bytes, including whitespace, even without Content-Length.
    body = bytearray()
    try:
        async with asyncio.timeout(BODY_TIMEOUT_SECONDS):
            async for chunk in request.stream():
                if len(body) + len(chunk) > settings.max_request_bytes:
                    raise GatewayError(413, ErrorDetail(
                        type="invalid_request_error", code="request_too_large",
                        message="Request body too large. Send fewer or shorter messages."
                    ))
                body.extend(chunk)
    except TimeoutError:
        raise GatewayError(408, ErrorDetail(
            type="invalid_request_error", code="request_timeout", message="Request body timed out."
        )) from None
    return body


async def parse_chat_request(request: Request) -> ChatCompletionRequest:
    body = await read_json_body(request)
    settings = request.app.state.settings
    try:
        return ChatCompletionRequest.model_validate_json(body, context=settings)
    except ValidationError as exc:
        # Only fixed validator reasons are read. Submitted values never reach the response.
        reasons = {str(e.get("ctx", {}).get("error")) for e in exc.errors(include_input=False)}
        if "Too many messages" in reasons:
            raise too_many_messages(settings.max_messages) from None
        if "Message too long" in reasons:
            raise message_too_long(settings.max_content_chars) from None
        raise GatewayError(400, ErrorDetail(
            type="invalid_request_error",
            code="invalid_request",
            message="Expected non-streaming text chat with supported fields and limits only.",
        )) from None


def _elapsed_ms(started: float) -> int:
    return max(0, int((perf_counter() - started) * 1000))


def _combine_decisions(
    req_decision: PolicyDecision | None,
    resp_decision: PolicyDecision | None,
    policies: list[StoredPolicy],
) -> tuple[AuditDecision, UUID | None, tuple[UUID, ...], tuple[str, ...]]:
    matched_ids: list[UUID] = []
    reason_codes: list[str] = []
    for decision in (req_decision, resp_decision):
        if decision is None:
            continue
        for pid in decision.matched_policy_ids:
            if pid not in matched_ids:
                matched_ids.append(pid)
        for code in decision.reason_codes:
            if code not in reason_codes:
                reason_codes.append(code)

    if (req_decision and req_decision.action == "block") or (
        resp_decision and resp_decision.action == "block"
    ):
        action: AuditDecision = "block"
        deciding = resp_decision if (resp_decision and resp_decision.action == "block") else req_decision
    elif (req_decision and req_decision.action == "redact") or (
        resp_decision and resp_decision.action == "redact"
    ):
        action = "redact"
        deciding = resp_decision if (resp_decision and resp_decision.action == "redact") else req_decision
    else:
        action = "allow"
        deciding = req_decision or resp_decision

    primary_policy_id = select_primary_policy_id(deciding, policies)
    return action, primary_policy_id, tuple(matched_ids), tuple(reason_codes)


def _collect_audit_findings(
    trace: AuditTrace,
    policies: list[StoredPolicy],
) -> tuple[AuditFindingRecord, ...]:
    req_findings = summarize_findings(
        (*trace.request_content_findings, *trace.threat_findings),
        direction="request",
        decision=trace.request_decision,
        policies=policies,
    )
    resp_findings = summarize_findings(
        trace.response_findings,
        direction="response",
        decision=trace.response_decision,
        policies=policies,
    )
    return (*req_findings, *resp_findings)


def _persist_terminal_event(
    session: Session,
    *,
    request_id: UUID,
    reserved: bool,
    identity: GatewayIdentity,
    provider_type: str,
    model: str,
    decision: AuditDecision,
    status_code: int,
    prompt_char_count: int,
    response_char_count: int | None,
    failure_reason: str | None,
    latency_ms: int,
    trace: AuditTrace,
    policies: list[StoredPolicy],
) -> None:
    _, policy_id, matched_policy_ids, reason_codes = _combine_decisions(
        trace.request_decision, trace.response_decision, policies
    )
    all_reason_codes = list(reason_codes)
    if failure_reason and failure_reason not in all_reason_codes:
        all_reason_codes.append(failure_reason)

    injection_score = max(
        (f.confidence for f in trace.threat_findings),
        default=None,
    )
    findings = _collect_audit_findings(trace, policies)
    entry = SecurityEventRecord(
        request_id=request_id,
        workspace_id=identity.workspace_id,
        api_key_id=identity.api_key_id,
        policy_id=policy_id,
        matched_policy_ids=matched_policy_ids,
        reason_codes=tuple(all_reason_codes),
        source="gateway",
        provider_type="mock" if provider_type == "mock" else "groq",
        model=model[:120],
        decision=decision,
        prompt_char_count=prompt_char_count,
        response_char_count=response_char_count,
        injection_score=injection_score,
        failure_reason=failure_reason[:64] if failure_reason else None,
        latency_ms=latency_ms,
        stage_timings={"stages": dict(trace.stages)},
        status_code=status_code,
        findings=findings,
    )
    record_security_event(session, entry, finalize=reserved)
    commit_audit(session)


def _audit_unavailable_error() -> GatewayError:
    return GatewayError(
        503,
        ErrorDetail(
            type="server_error",
            code="audit_unavailable",
            message="Security audit unavailable.",
        ),
    )


@router.post(
    "/v1/chat/completions",
    dependencies=[Depends(inspection_slot)],
    response_model_exclude_none=True,
    responses={status: {"model": ErrorResponse} for status in (400, 401, 403, 408, 413, 415, 429, 502, 503, 504)},
    openapi_extra={"requestBody": {
        "required": True,
        "content": {"application/json": {"schema": ChatCompletionRequest.model_json_schema(
            ref_template="#/paths/~1v1~1chat~1completions/post/requestBody/content/application~1json/schema/$defs/{model}"
        )}},
    }},
)
async def chat_completions(
    request: Request,
    identity: GatewayIdentity = Depends(require_gateway_key),
    session: Session = Depends(get_db_session),
) -> ChatCompletionResponse:
    request_started = perf_counter()
    request_id = uuid4()
    settings = request.app.state.settings
    trace = AuditTrace()
    policies: list[StoredPolicy] = []
    provider_type = settings.default_provider
    model = "unknown"
    prompt_char_count = 0
    reserved = False

    def reserve() -> None:
        nonlocal reserved
        ensure_audit_ready(session)
        if isinstance(provider, GroqProvider):
            try:
                permitted = reserve_groq_budget(session, settings, identity.workspace_id)
            except Exception:
                session.rollback()
                raise AuditPersistenceError("Dispatch budget unavailable.") from None
            if not permitted:
                session.rollback()
                raise GatewayError(429, ErrorDetail(
                    type="rate_limit_error", code="gateway_rate_limited",
                    message="Gateway forwarding limit reached.",
                ))
        # A crash or ambiguous commit must leave a fail-closed record, never a retry job.
        record_security_event(session, SecurityEventRecord(
            request_id=request_id, workspace_id=identity.workspace_id,
            api_key_id=identity.api_key_id, provider_type=provider_type, model=model,
            decision="error", status_code=503, failure_reason=INCOMPLETE,
            prompt_char_count=prompt_char_count, latency_ms=_elapsed_ms(request_started),
            stage_timings={"stages": dict(trace.stages)},
        ))
        commit_audit(session)
        reserved = True
        if isinstance(provider, GroqProvider):
            provider.mark_reserved()

    def record_and_raise(
        exc: GatewayError,
        *,
        decision: AuditDecision,
        failure_reason: str,
    ) -> GatewayError:
        try:
            _persist_terminal_event(
                session,
                request_id=request_id,
                reserved=reserved,
                identity=identity,
                provider_type=provider_type,
                model=model,
                decision=decision,
                status_code=exc.status,
                prompt_char_count=prompt_char_count,
                response_char_count=None,
                failure_reason=failure_reason,
                latency_ms=_elapsed_ms(request_started),
                trace=trace,
                policies=policies,
            )
        except AuditPersistenceError:
            return _audit_unavailable_error()
        return exc

    validation_start = perf_counter()
    try:
        body = await parse_chat_request(request)
        trace.stages["validation"] = {"status": "ok", "duration_ms": _elapsed_ms(validation_start)}
    except GatewayError as exc:
        trace.stages["validation"] = {"status": "error", "duration_ms": _elapsed_ms(validation_start)}
        raise await run_in_threadpool(
            record_and_raise,
            exc,
            decision="error",
            failure_reason=exc.body.error.code,
        ) from None

    prompt_char_count = sum(len(m.content) for m in body.messages)

    try:
        provider_resolve_start = perf_counter()
        provider = await run_in_threadpool(
            resolve_provider, session, identity.workspace_id, body.model, settings
        )
        model = body.model
        provider_type = "mock" if isinstance(provider, MockProvider) else "groq"
        trace.stages["provider_resolution"] = {
            "status": "ok",
            "duration_ms": _elapsed_ms(provider_resolve_start),
        }

        policy_load_start = perf_counter()
        policies = await run_in_threadpool(_load_workspace_policies, session, identity.workspace_id)
        trace.stages["policy_load"] = {
            "status": "ok",
            "duration_ms": _elapsed_ms(policy_load_start),
        }

        result = await protected_chat(
            provider,
            body,
            settings.provider_timeout_seconds,
            request.app.state.injection_scanner,
            workspace_id=identity.workspace_id,
            policies=policies,
            audit_trace=trace,
            pre_forward_check=reserve,
        )
        request.state.threat_findings = result.threat_findings
        request.state.request_decision = result.request_decision
        request.state.response_decision = result.response_decision

        final_decision, _, _, _ = _combine_decisions(
            result.request_decision, result.response_decision, policies
        )
        response_char_count = sum(len(c.message.content) for c in result.response.choices)
        await run_in_threadpool(
            _persist_terminal_event,
            session,
            request_id=request_id,
            reserved=reserved,
            identity=identity,
            provider_type=provider_type,
            model=model,
            decision=final_decision,
            status_code=200,
            prompt_char_count=prompt_char_count,
            response_char_count=response_char_count,
            failure_reason=None,
            latency_ms=_elapsed_ms(request_started),
            trace=trace,
            policies=policies,
        )
        request.state.audit_event_id = request_id
        return result.response
    except AuditPersistenceError:
        raise _audit_unavailable_error() from None
    except GatewayError as exc:
        raise await run_in_threadpool(
            record_and_raise, exc, decision="error", failure_reason=exc.body.error.code,
        ) from None
    except PolicyBlockedError as exc:
        request.state.policy_decision = exc.decision
        message = (
            "Response blocked by security policy."
            if exc.direction == "response"
            else "Request blocked by security policy."
        )
        reason = exc.decision.reason_codes[0] if exc.decision.reason_codes else "policy_blocked"
        raise await run_in_threadpool(
            record_and_raise,
            GatewayError(403, ErrorDetail(type="policy_error", code="policy_blocked", message=message)),
            decision="block",
            failure_reason=reason,
        ) from None
    except (InspectionFailed, RedactionFailed) as exc:
        # Without a request decision the oversized text came from the caller, not the provider.
        if isinstance(exc, InputTooLong) and trace.request_decision is None:
            refusal = message_too_long()
            raise await run_in_threadpool(
                record_and_raise, refusal, decision="error", failure_reason=refusal.body.error.code,
            ) from None
        raise await run_in_threadpool(
            record_and_raise,
            GatewayError(503, ErrorDetail(
                type="server_error", code="inspection_failed", message="Data protection unavailable."
            )),
            decision="error",
            failure_reason="inspection_failed",
        ) from None
    except ProviderError as exc:
        gw_error = provider_error_response(exc)
        raise await run_in_threadpool(
            record_and_raise,
            gw_error,
            decision="error",
            failure_reason=gw_error.body.error.code,
        ) from None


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
