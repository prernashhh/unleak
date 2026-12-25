"""Strict metadata-only schemas for security audit events and findings."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

AuditStage = Literal[
    "request_pii",
    "request_credential",
    "request_injection",
    "response_inspection",
]
AuditSeverity = Literal["low", "medium", "high", "critical"]
AuditFindingAction = Literal["flagged", "redacted", "blocked"]
AuditDecision = Literal["allow", "redact", "block", "error"]
AuditSource = Literal["gateway", "playground"]
AuditProviderType = Literal["mock", "groq"]


class _AuditModel(BaseModel):
    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
        revalidate_instances="always",
    )


class AuditFindingRecord(_AuditModel):
    """Normalized finding metadata without raw text, offsets, or secret values."""

    stage: AuditStage
    category: str = Field(min_length=1, max_length=64, pattern=r"^[A-Z][A-Z0-9_]{0,63}$")
    severity: AuditSeverity
    action_taken: AuditFindingAction
    confidence: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)
    match_count: int = Field(default=1, ge=1)


class SecurityEventRecord(_AuditModel):
    """Metadata-only terminal event payload for security_events and detection_findings."""

    request_id: UUID
    workspace_id: UUID
    api_key_id: UUID | None = None
    policy_id: UUID | None = None
    matched_policy_ids: tuple[UUID, ...] = ()
    reason_codes: tuple[str, ...] = ()
    source: AuditSource = "gateway"
    provider_type: AuditProviderType = "mock"
    model: str = Field(min_length=1, max_length=120)
    decision: AuditDecision
    prompt_char_count: int = Field(default=0, ge=0)
    response_char_count: int | None = Field(default=None, ge=0)
    injection_score: float | None = Field(default=None, ge=0.0, le=1.0, allow_inf_nan=False)
    failure_reason: str | None = Field(default=None, max_length=64)
    latency_ms: int = Field(ge=0)
    stage_timings: dict[str, Any] = Field(default_factory=dict)
    status_code: int = Field(ge=100, le=599)
    findings: tuple[AuditFindingRecord, ...] = ()
