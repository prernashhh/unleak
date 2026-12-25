"""Policy-enforced local inspection on both sides of the mock provider call."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal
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

_registry = DetectorRegistry()
_registry.register(CredentialDetector())
_registry.register(PIIDetector())
_service = DetectionService(_registry)


class PolicyBlockedError(Exception):
    """Raised when workspace security policies block a request or response."""

    def __init__(self, direction: Literal["request", "response"], decision: PolicyDecision) -> None:
        self.direction = direction
        self.decision = decision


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


async def protected_chat(
    provider: LLMProvider,
    request: ChatCompletionRequest,
    timeout_seconds: float,
    scanner: InjectionScanner | None,
    *,
    workspace_id: UUID | None = None,
    policies: Sequence[StoredPolicy] | None = None,
) -> ProtectionResult:
    """Inspect, evaluate workspace policies, forward to provider, and enforce response rules."""
    source = DetectionInput(direction="request", messages=[m.content for m in request.messages])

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
        raise PolicyBlockedError("request", PolicyDecision(action="block", reason_codes=("invalid_policy",)))

    # Fail closed before running detectors or provider calls if policy sets are unusable.
    preflight_req = evaluate_policies(workspace_id, policies, [], direction="request")
    if preflight_req.action == "block":
        raise PolicyBlockedError("request", preflight_req)
    preflight_resp = evaluate_policies(workspace_id, policies, [], direction="response")
    if preflight_resp.action == "block":
        raise PolicyBlockedError("response", preflight_resp)

    enabled_policies = [p for p in policies if p.config.is_enabled]
    req_detectors = _required_content_detectors(enabled_policies)
    req_content_findings = (
        await asyncio.to_thread(inspect_content, source, req_detectors)
        if req_detectors
        else ()
    )

    threats: tuple[Finding, ...] = ()
    if any(p.config.injection.enabled for p in enabled_policies):
        if scanner is None:
            raise InspectionFailed("Required classifier unavailable")
        threats = await scanner.inspect(source)

    request_decision = evaluate_policies(
        workspace_id, policies, (*req_content_findings, *threats), direction="request"
    )
    if request_decision.action == "block":
        raise PolicyBlockedError("request", request_decision)

    sanitized_request = (
        await asyncio.to_thread(_apply_request_redactions, request, request_decision.redaction_findings)
        if request_decision.action == "redact"
        else request
    )

    response = await complete_chat(provider, sanitized_request, timeout_seconds)

    resp_policies = [p for p in enabled_policies if p.config.inspect_response]
    resp_detectors = _required_content_detectors(resp_policies)
    resp_source = DetectionInput(
        direction="response",
        messages=[c.message.content for c in response.choices],
    )
    resp_findings = (
        await asyncio.to_thread(inspect_content, resp_source, resp_detectors)
        if resp_detectors
        else ()
    )

    response_decision = evaluate_policies(workspace_id, policies, resp_findings, direction="response")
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
        threat_findings=threats,
        request_decision=request_decision,
        response_decision=response_decision,
    )
