"""Atomic, metadata-only persistence for security_events and detection_findings."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.audit.schemas import (
    AuditFindingAction,
    AuditFindingRecord,
    AuditStage,
    SecurityEventRecord,
)
from app.db.models import DetectionFinding, SecurityEvent
from app.detection.schemas import Finding
from app.policies.schemas import PolicyDecision, StoredPolicy


class AuditPersistenceError(Exception):
    """Raised when required audit metadata cannot be persisted safely."""


INCOMPLETE = "audit_incomplete"


def ensure_audit_ready(session: Session) -> None:
    """Reject inactive sessions. Only a committed reservation permits forwarding."""
    if not session.is_active:
        raise AuditPersistenceError("Audit session inactive.")


def commit_audit(session: Session) -> None:
    """End the transaction before crossing a provider or response boundary."""
    try:
        session.commit()
    except Exception:
        session.rollback()
        raise AuditPersistenceError("Security audit unavailable.") from None


def _finding_stage(direction: str, detector: str) -> AuditStage:
    if direction == "response":
        return "response_inspection"
    if detector == "credential":
        return "request_credential"
    if detector == "pii":
        return "request_pii"
    if detector == "injection":
        return "request_injection"
    raise ValueError(f"Unsupported detector stage: {direction}/{detector}")


def _action_for_finding(
    finding: Finding,
    direction: str,
    decision: PolicyDecision | None,
    policies: Sequence[StoredPolicy],
) -> AuditFindingAction:
    if decision is None:
        return "flagged"

    if decision.action == "block":
        matched_set = set(decision.matched_policy_ids)
        active = [p for p in policies if p.id in matched_set and p.config.is_enabled]
        if direction == "response":
            active = [p for p in active if p.config.inspect_response]
        for policy in active:
            if finding.detector == "credential" and policy.config.credential.enabled:
                if policy.config.credential.action == "block":
                    return "blocked"
            elif finding.detector == "pii" and policy.config.pii.enabled:
                if policy.config.pii.action == "block":
                    return "blocked"
            elif finding.detector == "injection" and policy.config.injection.enabled:
                if (
                    policy.config.injection.action == "block"
                    and finding.confidence >= policy.config.injection.threshold
                ):
                    return "blocked"
        return "flagged"

    if decision.action == "redact":
        if finding in decision.redaction_findings:
            return "redacted"
        # Spans merged/deduplicated or same detector with redact action in redaction_findings
        redacted_detectors = {item.detector for item in decision.redaction_findings}
        if finding.detector in redacted_detectors:
            return "redacted"

    return "flagged"


def summarize_findings(
    findings: Sequence[Finding],
    *,
    direction: str,
    decision: PolicyDecision | None,
    policies: Sequence[StoredPolicy],
) -> tuple[AuditFindingRecord, ...]:
    """Aggregate findings into normalized metadata rows without spans or raw values."""
    grouped: dict[tuple[AuditStage, str, str, AuditFindingAction], list[float]] = defaultdict(list)
    for finding in findings:
        stage = _finding_stage(direction, finding.detector)
        action = _action_for_finding(finding, direction, decision, policies)
        key = (stage, finding.category, finding.severity, action)
        grouped[key].append(finding.confidence)

    records: list[AuditFindingRecord] = []
    for (stage, category, severity, action), confidences in sorted(grouped.items()):
        records.append(
            AuditFindingRecord(
                stage=stage,
                category=category,
                severity=severity,  # type: ignore[arg-type]
                action_taken=action,
                confidence=max(confidences),
                match_count=len(confidences),
            )
        )
    return tuple(records)


def select_primary_policy_id(
    decision: PolicyDecision | None,
    policies: Sequence[StoredPolicy],
) -> UUID | None:
    """Select the first deciding policy ID in deterministic order when matched."""
    if decision is None or not decision.matched_policy_ids:
        return None
    if not policies:
        return decision.matched_policy_ids[0]
    by_id = {p.id: p for p in policies}
    for policy_id in decision.matched_policy_ids:
        stored = by_id.get(policy_id)
        if stored is None:
            continue
        for rule in (stored.config.credential, stored.config.pii, stored.config.injection):
            if rule.enabled and rule.action == decision.action:
                return policy_id
    return decision.matched_policy_ids[0]


def record_security_event(
    session: Session, entry: SecurityEventRecord, *, finalize: bool = False,
) -> UUID:
    """Insert once or atomically complete a scoped reservation with its findings."""
    try:
        validated = SecurityEventRecord.model_validate(entry)
    except Exception:
        raise AuditPersistenceError("Invalid audit event metadata.") from None

    payload_timings = dict(validated.stage_timings)
    payload_timings["request_id"] = str(validated.request_id)
    payload_timings["reason_codes"] = list(validated.reason_codes)

    now = datetime.now(UTC)
    metadata = dict(
        policy_id=validated.policy_id,
        matched_policy_ids=[str(pid) for pid in validated.matched_policy_ids],
        decision=validated.decision,
        prompt_char_count=validated.prompt_char_count,
        response_char_count=validated.response_char_count,
        injection_score=validated.injection_score,
        failure_reason=validated.failure_reason,
        latency_ms=validated.latency_ms,
        stage_timings=payload_timings,
        status_code=validated.status_code,
    )

    finding_rows = [
        DetectionFinding(
            event_id=validated.request_id,
            workspace_id=validated.workspace_id,
            stage=item.stage,
            category=item.category,
            severity=item.severity,
            action_taken=item.action_taken,
            confidence=item.confidence,
            match_count=item.match_count,
            created_at=now,
        )
        for item in validated.findings
    ]

    try:
        with session.begin_nested():
            if finalize:
                result = session.execute(
                    update(SecurityEvent)
                    .where(
                        SecurityEvent.id == validated.request_id,
                        SecurityEvent.workspace_id == validated.workspace_id,
                        SecurityEvent.api_key_id == validated.api_key_id,
                        SecurityEvent.source == "gateway",
                        SecurityEvent.failure_reason == INCOMPLETE,
                    )
                    .values(**metadata)
                )
                if result.rowcount != 1:
                    raise AuditPersistenceError("Audit reservation unavailable.")
            else:
                session.add(SecurityEvent(
                    id=validated.request_id, workspace_id=validated.workspace_id,
                    api_key_id=validated.api_key_id, source=validated.source,
                    provider_type=validated.provider_type, model=validated.model,
                    created_at=now, **metadata,
                ))
            if finding_rows:
                session.add_all(finding_rows)
            session.flush()
    except (SQLAlchemyError, ValueError):
        raise AuditPersistenceError("Security audit persistence failed.") from None

    return validated.request_id
