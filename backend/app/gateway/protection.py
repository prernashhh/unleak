"""Required local inspection on both sides of the mock provider call."""

import asyncio

from app.detection.credentials import CredentialDetector
from app.detection.injection import InjectionScanner
from app.detection.pii import PIIDetector
from app.detection.schemas import DetectionInput, Finding
from app.detection.service import DetectionService, DetectorRegistry, InspectionFailed
from app.gateway.redaction import redact_content, redact_messages
from app.gateway.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.gateway.service import complete_chat
from app.providers.base import LLMProvider

_registry = DetectorRegistry()
_registry.register(CredentialDetector())
_registry.register(PIIDetector())
_service = DetectionService(_registry)


def inspect_content(source: DetectionInput) -> tuple[Finding, ...]:
    return _service.inspect(source, required=("credential", "pii"))


def _protect_request(request: ChatCompletionRequest, source: DetectionInput) -> ChatCompletionRequest:
    messages = redact_messages(request.messages, inspect_content(source))
    return request.model_copy(update={"messages": messages})


def _protect_response(response: ChatCompletionResponse) -> ChatCompletionResponse:
    source = DetectionInput(direction="response", messages=[c.message.content for c in response.choices])
    contents = redact_content(source, inspect_content(source))
    for choice, content in zip(response.choices, contents, strict=True):
        choice.message.content = content
    return response


async def protected_chat(
    provider: LLMProvider, request: ChatCompletionRequest, timeout_seconds: float,
    scanner: InjectionScanner | None,
) -> tuple[ChatCompletionResponse, tuple[Finding, ...]]:
    if scanner is None:
        raise InspectionFailed("Required classifier unavailable")
    source = DetectionInput(direction="request", messages=[m.content for m in request.messages])
    sanitized = await asyncio.to_thread(_protect_request, request, source)
    threats = await scanner.inspect(source)
    response = await complete_chat(provider, sanitized, timeout_seconds)
    return await asyncio.to_thread(_protect_response, response), threats
