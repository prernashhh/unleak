"""Pure evaluation of an already-loaded workspace policy snapshot."""

from typing import Literal
from uuid import UUID

from app.detection.credentials import CredentialDetector
from app.detection.injection import InjectionDetector
from app.detection.pii import PIIDetector
from app.detection.schemas import Finding
from app.policies.schemas import ACTION_PRECEDENCE, PolicyDecision, StoredPolicy

_CATEGORIES = {
    detector.name: detector.categories
    for detector in (CredentialDetector, PIIDetector, InjectionDetector)
}


def evaluate_policies(
    workspace_id: UUID,
    policies: list[StoredPolicy] | tuple[StoredPolicy, ...],
    findings: list[Finding] | tuple[Finding, ...],
    *,
    direction: Literal["request", "response"] = "request",
) -> PolicyDecision:
    """Evaluate all matches. Priority orders attribution, never action strength."""
    try:
        if not isinstance(workspace_id, UUID) or not isinstance(policies, (list, tuple)):
            raise ValueError
        snapshot = [StoredPolicy.model_validate(p) for p in policies]
        if len({p.id for p in snapshot}) != len(snapshot):
            raise ValueError
        if any(p.workspace_id != workspace_id or p.created_at.utcoffset() is None for p in snapshot):
            raise ValueError
        active = [p for p in snapshot if p.config.is_enabled]
        if direction == "response":
            active = [
                p for p in active if p.config.inspect_response
                and (p.config.credential.enabled or p.config.pii.enabled)
            ]
        elif direction != "request":
            raise ValueError
        active.sort(key=lambda p: (p.config.priority, p.created_at, p.id))
    except (ValueError, TypeError):
        return PolicyDecision(action="block", reason_codes=("invalid_policy",))
    if not active:
        return PolicyDecision(action="block", reason_codes=("no_enabled_policy",))

    grouped: dict[str, set[Finding]] = {key: set() for key in _CATEGORIES}
    try:
        if not isinstance(findings, (list, tuple)):
            raise ValueError
        for raw in findings:
            finding = Finding.model_validate(raw)
            if finding.category not in _CATEGORIES.get(finding.detector, ()):
                raise ValueError
            if finding.detector == "injection":
                if direction != "request":
                    raise ValueError
            elif finding.start is None:
                raise ValueError
            grouped[finding.detector].add(finding)
    except (ValueError, TypeError):
        return PolicyDecision(action="block", reason_codes=("invalid_findings",))

    highest_score = max((f.confidence for f in grouped["injection"]), default=-1)
    matched = []
    reasons = {}
    actions = set()
    redact = set()
    for policy in active:
        config = policy.config
        for key, rule in (("credential", config.credential), ("pii", config.pii),
                          ("injection", config.injection)):
            if not rule.enabled or not grouped[key]:
                continue
            if key == "injection" and highest_score < config.injection.threshold:
                continue
            if not matched or matched[-1] != policy.id:
                matched.append(policy.id)
            actions.add(rule.action)
            reasons[f"{key}_{rule.action}"] = None
            if rule.action == "redact":
                redact.add(key)

    winner = next((action for action in ACTION_PRECEDENCE if action in actions), "allow")
    spans = ()
    if winner == "redact":
        spans = tuple(sorted(
            (f for key in redact for f in grouped[key]),
            key=lambda f: (f.message_index, f.start, -f.end, f.category, f.detector, f.severity, f.confidence),
        ))
    return PolicyDecision(
        action=winner, matched_policy_ids=tuple(matched),
        reason_codes=tuple(reasons) or ("no_match",), redaction_findings=spans,
    )
