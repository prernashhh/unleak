"""Policy-enforced local inspection on both sides of the provider call."""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any, Literal
from uuid import UUID

from app.detection.credentials import CredentialDetector
from app.detection.injection import InjectionScanner
from app.detection.pii import PIIDetector
from app.detection.schemas import DetectionInput, Finding
from app.detection.service import DetectionService, DetectorRegistry, InspectionFailed
from app.gateway.redaction import redact_content, redact_messages
from app.gateway.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.gateway.service import complete_chat
from app.policies.evaluation import evaluate_policies
from app.policies.schemas import PolicyDecision, StoredPolicy
from app.providers.base import LLMProvider
from app.providers.errors import ProviderUnavailable
from app.providers.groq import GroqProvider

_registry = DetectorRegistry()
_registry.register(CredentialDetector())
_registry.register(PIIDetector())
_service = DetectionService(_registry)


class PolicyBlockedError(Exception):
    """Raised when workspace security policies block a request or response."""

    def __init__(self, direction: Literal["request", "response"], decision: PolicyDecision) -> None:
        self.direction = direction
        self.decision = decision


@dataclass
class AuditTrace:
    """In-memory metadata-only trace collected across checkpoint stages."""

    stages: dict[str, dict[str, Any]] = field(default_factory=dict)
    request_content_findings: tuple[Finding, ...] = ()
    threat_findings: tuple[Finding, ...] = ()
    response_findings: tuple[Finding, ...] = ()
    request_decision: PolicyDecision | None = None
    response_decision: PolicyDecision | None = None


@dataclass(frozen=True)
class ProtectionResult:
    """Enforced completion response alongside metadata-only findings and decisions."""

    response: ChatCompletionResponse
    threat_findings: tuple[Finding, ...]
    request_decision: PolicyDecision | None = None
    response_decision: PolicyDecision | None = None


def inspect_content(
    source: DetectionInput,
    required: tuple[str, ...] = ("credential", "pii"),
) -> tuple[Finding, ...]:
    """Run required content detectors in deterministic order."""
    return _service.inspect(source, required=required)


def _required_content_detectors(policies: Sequence[StoredPolicy]) -> tuple[str, ...]:
    detectors: list[str] = []
    if any(p.config.credential.enabled for p in policies):
        detectors.append("credential")
    if any(p.config.pii.enabled for p in policies):
        detectors.append("pii")
    return tuple(detectors)


def _apply_request_redactions(
    request: ChatCompletionRequest,
    findings: tuple[Finding, ...],
) -> ChatCompletionRequest:
    if not findings:
        return request
    messages = redact_messages(request.messages, findings)
    return request.model_copy(update={"messages": messages})


def _apply_response_redactions(
    response: ChatCompletionResponse,
    source: DetectionInput,
    findings: tuple[Finding, ...],
) -> ChatCompletionResponse:
    if not findings:
        return response
    contents = redact_content(source, findings)
    for choice, content in zip(response.choices, contents, strict=True):
        choice.message.content = content
    return response


def _elapsed_ms(started: float) -> int:
    return max(0, int((perf_counter() - started) * 1000))


def _external_coverage(policies: Sequence[StoredPolicy]) -> bool:
    # Response rules also apply on requests. A marker alone cannot redact a private key body.
    active = [p.config for p in policies if p.config.is_enabled]
    both = [p for p in active if p.inspect_response]
    return (
        any(p.credential.enabled and p.credential.action == "block" for p in both)
        and any(p.pii.enabled and p.pii.action in ("redact", "block") for p in both)
        and any(p.injection.enabled and p.injection.action == "block" for p in active)
    )


async def protected_chat(
    provider: LLMProvider,
    request: ChatCompletionRequest,
    timeout_seconds: float,
    scanner: InjectionScanner | None,
    *,
    workspace_id: UUID | None = None,
    policies: Sequence[StoredPolicy] | None = None,
    audit_trace: AuditTrace | None = None,
    pre_forward_check: Callable[[], None] | None = None,
) -> ProtectionResult:
    """Inspect, evaluate workspace policies, forward to provider, and enforce response rules."""
    trace = audit_trace if audit_trace is not None else AuditTrace()
    source = DetectionInput(direction="request", messages=[m.content for m in request.messages])

    if isinstance(provider, GroqProvider) and (
        workspace_id is None or policies is None or pre_forward_check is None
        or not _external_coverage(policies)
    ):
        raise ProviderUnavailable

    if workspace_id is None and policies is None:
        # Legacy compatibility path for direct unit tests without workspace policies.
        if scanner is None:
            raise InspectionFailed("Required classifier unavailable")
        req_findings = await asyncio.to_thread(inspect_content, source)
        sanitized = await asyncio.to_thread(_apply_request_redactions, request, req_findings)
        threats = await scanner.inspect(source)
        response = await complete_chat(provider, sanitized, timeout_seconds)
        resp_source = DetectionInput(
            direction="response",
            messages=[c.message.content for c in response.choices],
        )
        resp_findings = await asyncio.to_thread(inspect_content, resp_source)
        protected_response = await asyncio.to_thread(
            _apply_response_redactions, response, resp_source, resp_findings
        )
        return ProtectionResult(response=protected_response, threat_findings=threats)

    if workspace_id is None or policies is None:
        decision = PolicyDecision(action="block", reason_codes=("invalid_policy",))
        trace.request_decision = decision
        raise PolicyBlockedError("request", decision)

    request_decision = await inspect_request(source, workspace_id, policies, scanner, trace)
    sanitized_request = (
        await asyncio.to_thread(_apply_request_redactions, request, request_decision.redaction_findings)
        if request_decision.action == "redact"
        else request
    )

    return await _forward_and_inspect(
        provider, sanitized_request, timeout_seconds, workspace_id, policies, trace,
        request_decision, pre_forward_check,
    )


async def inspect_request(
    source: DetectionInput,
    workspace_id: UUID,
    policies: Sequence[StoredPolicy],
    scanner: InjectionScanner | None,
    trace: AuditTrace,
) -> PolicyDecision:
    """Run the shared request checkpoint without resolving or invoking a provider."""
    # Fail closed before running detectors or provider calls if policy sets are unusable.
    policy_preflight_start = perf_counter()
    preflight_req = evaluate_policies(workspace_id, policies, [], direction="request")
    if preflight_req.action == "block":
        trace.request_decision = preflight_req
        trace.stages["request_policy"] = {
            "status": "block",
            "duration_ms": _elapsed_ms(policy_preflight_start),
        }
        raise PolicyBlockedError("request", preflight_req)
    preflight_resp = evaluate_policies(workspace_id, policies, [], direction="response")
    if preflight_resp.action == "block":
        trace.response_decision = preflight_resp
        trace.stages["response_policy"] = {
            "status": "block",
            "duration_ms": _elapsed_ms(policy_preflight_start),
        }
        raise PolicyBlockedError("response", preflight_resp)

    enabled_policies = [p for p in policies if p.config.is_enabled]
    req_detectors = _required_content_detectors(enabled_policies)
    req_inspect_start = perf_counter()
    try:
        req_content_findings = (
            await asyncio.to_thread(inspect_content, source, req_detectors)
            if req_detectors
            else ()
        )
        trace.request_content_findings = req_content_findings
        trace.stages["request_content"] = {
            "status": "ok",
            "duration_ms": _elapsed_ms(req_inspect_start),
        }
    except Exception:
        trace.stages["request_content"] = {
            "status": "error",
            "duration_ms": _elapsed_ms(req_inspect_start),
        }
        raise

    scores: tuple[Finding, ...] = ()
    thresholds = [
        p.config.injection.threshold for p in enabled_policies if p.config.injection.enabled
    ]
    if thresholds:
        inj_start = perf_counter()
        if scanner is None:
            trace.stages["request_injection"] = {"status": "error", "duration_ms": 0}
            raise InspectionFailed("Required classifier unavailable")
        try:
            scores = await scanner.score_request(source)
            # Only report messages matching at least one active rule as threats.
            minimum = min(thresholds)
            trace.threat_findings = tuple(f for f in scores if f.confidence >= minimum)
            trace.stages["request_injection"] = {
                "status": "ok",
                "duration_ms": _elapsed_ms(inj_start),
            }
        except Exception:
            trace.stages["request_injection"] = {
                "status": "error",
                "duration_ms": _elapsed_ms(inj_start),
            }
            raise

    req_policy_start = perf_counter()
    request_decision = evaluate_policies(
        workspace_id, policies, (*req_content_findings, *scores), direction="request"
    )
    trace.request_decision = request_decision
    trace.stages["request_policy"] = {
        "status": request_decision.action,
        "duration_ms": _elapsed_ms(req_policy_start),
    }
    if request_decision.action == "block":
        raise PolicyBlockedError("request", request_decision)

    return request_decision


async def _forward_and_inspect(
    provider: LLMProvider,
    sanitized_request: ChatCompletionRequest,
    timeout_seconds: float,
    workspace_id: UUID,
    policies: Sequence[StoredPolicy],
    trace: AuditTrace,
    request_decision: PolicyDecision,
    pre_forward_check: Callable[[], None] | None,
) -> ProtectionResult:
    if pre_forward_check is not None:
        await asyncio.to_thread(pre_forward_check)

    provider_start = perf_counter()
    try:
        response = await complete_chat(provider, sanitized_request, timeout_seconds)
        trace.stages["provider"] = {
            "status": "ok",
            "duration_ms": _elapsed_ms(provider_start),
        }
    except Exception:
        trace.stages["provider"] = {
            "status": "error",
            "duration_ms": _elapsed_ms(provider_start),
        }
        raise

    resp_policies = [p for p in policies if p.config.is_enabled and p.config.inspect_response]
    resp_detectors = _required_content_detectors(resp_policies)
    resp_source = DetectionInput(
        direction="response",
        messages=[c.message.content for c in response.choices],
    )
    resp_inspect_start = perf_counter()
    try:
        resp_findings = (
            await asyncio.to_thread(inspect_content, resp_source, resp_detectors)
            if resp_detectors
            else ()
        )
        trace.response_findings = resp_findings
        trace.stages["response_inspection"] = {
            "status": "ok",
            "duration_ms": _elapsed_ms(resp_inspect_start),
        }
    except Exception:
        trace.stages["response_inspection"] = {
            "status": "error",
            "duration_ms": _elapsed_ms(resp_inspect_start),
        }
        raise

    resp_policy_start = perf_counter()
    response_decision = evaluate_policies(workspace_id, policies, resp_findings, direction="response")
    trace.response_decision = response_decision
    trace.stages["response_policy"] = {
        "status": response_decision.action,
        "duration_ms": _elapsed_ms(resp_policy_start),
    }
    if response_decision.action == "block":
        raise PolicyBlockedError("response", response_decision)

    protected_response = (
        await asyncio.to_thread(
            _apply_response_redactions,
            response,
            resp_source,
            response_decision.redaction_findings,
        )
        if response_decision.action == "redact"
        else response
    )

    return ProtectionResult(
        response=protected_response,
        threat_findings=trace.threat_findings,
        request_decision=request_decision,
        response_decision=response_decision,
    )
