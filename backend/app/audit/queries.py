"""Workspace-scoped read models for the local console."""

from datetime import datetime
from typing import Literal, get_args
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.schemas import AuditDecision, AuditFindingRecord, AuditProviderType, AuditSource
from app.audit.service import INCOMPLETE
from app.db.models import DetectionFinding, SecurityEvent, Workspace
from app.policies.schemas import ReasonCode

_REASONS = frozenset(get_args(ReasonCode)) | {
    "invalid_request", "request_timeout", "request_too_large", "unsupported_media_type", "policy_blocked",
    "inspection_failed", "provider_timeout", "provider_error", "provider_unavailable",
    "invalid_provider_response", "provider_rate_limited", "gateway_rate_limited", INCOMPLETE,
}


class Overview(BaseModel):
    total_requests: int
    completed_requests: int
    incomplete_requests: int
    failed_requests: int
    allowed_requests: int
    groq_replies: int
    redacted_requests: int
    blocked_requests: int
    average_latency_ms: float | None


class RequestFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1, le=2_147_483_647)
    page_size: int = Field(default=20, ge=1, le=100)
    decision: AuditDecision | Literal["incomplete"] | None = None
    category: str | None = Field(default=None, pattern=r"^[A-Z][A-Z0-9_]{0,63}$")
    source: AuditSource | None = None
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None


class RequestSummary(BaseModel):
    request_id: UUID = Field(validation_alias="id")
    request_number: int = Field(gt=0)
    created_at: datetime
    source: AuditSource
    provider_type: AuditProviderType
    decision: AuditDecision
    incomplete: bool
    latency_ms: int
    status_code: int


class RequestPage(BaseModel):
    workspace_name: str
    items: list[RequestSummary]
    total: int
    page: int
    page_size: int


class StageTiming(BaseModel):
    status: Literal["ok", "error", "allow", "redact", "block"]
    duration_ms: int = Field(strict=True, ge=0)


class RequestDetail(RequestSummary):
    prompt_char_count: int
    response_char_count: int | None
    injection_score: float | None
    policy_id: UUID | None
    matched_policy_ids: list[UUID]
    reason_codes: list[str]
    stage_timings: dict[str, StageTiming]
    findings: list[AuditFindingRecord]


def overview(session: Session, workspace_id: UUID) -> Overview:
    terminal = SecurityEvent.failure_reason.is_distinct_from(INCOMPLETE)
    total, incomplete, failed, allowed, replies, redacted, blocked, average = session.execute(
        select(
            func.count().filter(terminal),
            func.count().filter(~terminal),
            func.count().filter(terminal, SecurityEvent.decision == "error"),
            func.count().filter(terminal, SecurityEvent.decision == "allow"),
            func.count().filter(
                terminal,
                SecurityEvent.provider_type == "groq",
                SecurityEvent.stage_timings["stages"]["provider"]["status"].as_string() == "ok",
            ),
            func.count().filter(terminal, SecurityEvent.decision == "redact"),
            func.count().filter(terminal, SecurityEvent.decision == "block"),
            func.avg(SecurityEvent.latency_ms).filter(terminal),
        ).where(
            SecurityEvent.workspace_id == workspace_id,
            SecurityEvent.source == "gateway",
        )
    ).one()
    return Overview(
        total_requests=total,
        completed_requests=allowed + redacted,
        incomplete_requests=incomplete,
        failed_requests=failed,
        allowed_requests=allowed,
        groq_replies=replies,
        redacted_requests=redacted,
        blocked_requests=blocked,
        average_latency_ms=average,
    )


def list_requests(session: Session, workspace_id: UUID, filters: RequestFilters) -> RequestPage:
    conditions = [SecurityEvent.workspace_id == workspace_id]
    if filters.decision == "incomplete":
        conditions.append(SecurityEvent.failure_reason == INCOMPLETE)
    elif filters.decision:
        conditions.append(SecurityEvent.decision == filters.decision)
        conditions.append(SecurityEvent.failure_reason.is_distinct_from(INCOMPLETE))
    if filters.category:
        conditions.append(select(DetectionFinding.id).where(
            DetectionFinding.workspace_id == workspace_id,
            DetectionFinding.event_id == SecurityEvent.id,
            DetectionFinding.category == filters.category,
        ).exists())
    if filters.source:
        conditions.append(SecurityEvent.source == filters.source)
    if filters.start:
        conditions.append(SecurityEvent.created_at >= filters.start)
    if filters.end:
        conditions.append(SecurityEvent.created_at < filters.end)

    total = session.scalar(select(func.count()).select_from(SecurityEvent).where(*conditions))
    rows = session.execute(
        select(
            SecurityEvent.id, SecurityEvent.request_number, SecurityEvent.created_at, SecurityEvent.source,
            SecurityEvent.provider_type, SecurityEvent.decision,
            SecurityEvent.failure_reason.is_not_distinct_from(INCOMPLETE).label("incomplete"),
            SecurityEvent.latency_ms, SecurityEvent.status_code,
        )
        .where(*conditions)
        .order_by(SecurityEvent.created_at.desc(), SecurityEvent.id.desc())
        .offset((filters.page - 1) * filters.page_size)
        .limit(filters.page_size)
    )
    return RequestPage(
        workspace_name=session.scalar(select(Workspace.name).where(Workspace.id == workspace_id)),
        items=[RequestSummary.model_validate(row) for row in rows.mappings()],
        total=total,
        page=filters.page,
        page_size=filters.page_size,
    )


def _timings(payload: dict) -> dict[str, StageTiming]:
    # Project known stage metadata only. The JSON column also holds unrelated fields.
    stages = payload.get("stages")
    result = {}
    if isinstance(stages, dict):
        for name in (
            "validation", "provider_resolution", "policy_load", "request_content",
            "request_injection", "request_policy", "provider", "response_inspection",
            "response_policy",
        ):
            if name in stages:
                try:
                    result[name] = StageTiming.model_validate(stages[name])
                except ValidationError:
                    continue
    return result


def request_detail(session: Session, workspace_id: UUID, request_id: UUID) -> RequestDetail | None:
    event = session.scalar(select(SecurityEvent).where(
        SecurityEvent.workspace_id == workspace_id, SecurityEvent.id == request_id,
    ))
    if event is None:
        return None
    findings = session.scalars(
        select(DetectionFinding)
        .where(DetectionFinding.workspace_id == workspace_id, DetectionFinding.event_id == request_id)
        .order_by(DetectionFinding.stage, DetectionFinding.category, DetectionFinding.id)
    )
    stored = event.stage_timings.get("reason_codes")
    codes = [*stored, event.failure_reason] if isinstance(stored, list) else [event.failure_reason]
    return RequestDetail(
        id=event.id,
        request_number=event.request_number,
        created_at=event.created_at,
        source=event.source,
        provider_type=event.provider_type,
        decision=event.decision,
        incomplete=event.failure_reason == INCOMPLETE,
        reason_codes=list(dict.fromkeys(c for c in codes if isinstance(c, str) and c in _REASONS)),
        latency_ms=event.latency_ms,
        status_code=event.status_code,
        prompt_char_count=event.prompt_char_count,
        response_char_count=event.response_char_count,
        injection_score=event.injection_score,
        policy_id=event.policy_id,
        matched_policy_ids=event.matched_policy_ids,
        stage_timings=_timings(event.stage_timings),
        findings=[AuditFindingRecord.model_validate(row, from_attributes=True) for row in findings],
    )
