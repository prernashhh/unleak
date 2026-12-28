from time import perf_counter
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.sessions import console_workspace
from app.api.capacity import inspection_slot
from app.api.chat import _audit_unavailable_error, _elapsed_ms, _load_workspace_policies, read_json_body
from app.api.errors import GatewayError, message_too_long
from app.audit.queries import StageTiming
from app.audit.schemas import AuditFindingRecord, SecurityEventRecord
from app.audit.service import commit_audit, record_security_event, select_primary_policy_id, summarize_findings
from app.db.models import SecurityEvent
from app.db.session import get_db_session
from app.detection.schemas import DetectionInput
from app.detection.service import InputTooLong
from app.gateway.protection import AuditTrace, PolicyBlockedError, inspect_request
from app.gateway.redaction import redact_content
from app.gateway.schemas import ChatMessage, Contract, ErrorDetail
from app.policies.schemas import Action, ReasonCode

router = APIRouter(prefix="/api/v1/playground", tags=["playground"])


class PlaygroundInput(Contract):
    prompt: str = Field(repr=False)


class InspectionResult(BaseModel):
    request_id: UUID
    request_number: int = Field(gt=0)
    source: Literal["playground"] = "playground"
    decision: Action
    reason_codes: tuple[ReasonCode, ...]
    matched_policy_ids: tuple[UUID, ...]
    findings: tuple[AuditFindingRecord, ...]
    stage_timings: dict[str, StageTiming]
    sanitized_output: str | None = Field(repr=False)


@router.post("/inspect", dependencies=[Depends(inspection_slot)], openapi_extra={"requestBody": {
    "required": True, "content": {"application/json": {"schema": PlaygroundInput.model_json_schema()}},
}})
async def inspect(
    request: Request,
    response: Response,
    workspace_id: UUID = Depends(console_workspace),
    session: Session = Depends(get_db_session),
) -> InspectionResult:
    started = perf_counter()
    trace = AuditTrace()
    policies = []
    length = 0
    output = None
    error = None
    try:
        body = await read_json_body(request)
        try:
            prompt = PlaygroundInput.model_validate_json(body).prompt
            ChatMessage.model_validate(
                {"role": "user", "content": prompt}, context=request.app.state.settings
            )
        except ValidationError as exc:
            if any(str(e.get("ctx", {}).get("error")) == "Message too long" for e in exc.errors(include_input=False)):
                raise message_too_long(request.app.state.settings.max_content_chars) from None
            raise GatewayError(400, ErrorDetail(
                type="invalid_request_error", code="invalid_request", message="Invalid prompt."
            )) from None
        length = len(prompt)
        trace.stages["validation"] = {"status": "ok", "duration_ms": _elapsed_ms(started)}
        loading = perf_counter()
        policies = await run_in_threadpool(_load_workspace_policies, session, workspace_id)
        trace.stages["policy_load"] = {"status": "ok", "duration_ms": _elapsed_ms(loading)}
        decision = await inspect_request(
            DetectionInput(direction="request", messages=[prompt]),
            workspace_id, policies, request.app.state.injection_scanner, trace,
        )
        if decision.action == "redact":
            # Preserve offsets but never echo undetected or policy-allowed text.
            masked = DetectionInput(direction="request", messages=["•" * length])
            output = redact_content(masked, decision.redaction_findings)[0]
    except PolicyBlockedError as exc:
        decision = exc.decision
    except GatewayError as exc:
        trace.stages["validation"] = {"status": "error", "duration_ms": _elapsed_ms(started)}
        error = exc
    except InputTooLong:
        error = message_too_long()
    except Exception:
        error = GatewayError(503, ErrorDetail(
            type="server_error", code="inspection_failed", message="Inspection unavailable."
        ))

    try:
        outcome = None if error else decision
        findings = summarize_findings(
            (*trace.request_content_findings, *trace.threat_findings),
            direction="request", decision=outcome, policies=policies,
        )
        event = SecurityEventRecord(
            request_id=uuid4(), workspace_id=workspace_id, source="playground",
            model="inspection-only", prompt_char_count=length,
            policy_id=select_primary_policy_id(outcome, policies),
            matched_policy_ids=outcome.matched_policy_ids if outcome else (),
            reason_codes=outcome.reason_codes if outcome else (),
            decision=outcome.action if outcome else "error",
            status_code=error.status if error else 200,
            failure_reason=error.body.error.code if error else None,
            latency_ms=_elapsed_ms(started), stage_timings={"stages": trace.stages},
            injection_score=max((f.confidence for f in trace.threat_findings), default=None),
            findings=findings,
        )
        await run_in_threadpool(record_security_event, session, event)
        number = await run_in_threadpool(session.scalar, select(SecurityEvent.request_number).where(
            SecurityEvent.workspace_id == workspace_id, SecurityEvent.id == event.request_id,
        ))
        if number is None:
            raise _audit_unavailable_error()
        await run_in_threadpool(commit_audit, session)
    except Exception:
        raise _audit_unavailable_error() from None
    if error:
        raise error
    response.headers["Cache-Control"] = "no-store"
    return InspectionResult(
        request_id=event.request_id, request_number=number,
        decision=decision.action, reason_codes=decision.reason_codes,
        matched_policy_ids=decision.matched_policy_ids, findings=findings,
        stage_timings=trace.stages, sanitized_output=output,
    )
