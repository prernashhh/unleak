"""One-way replacement of validated, message-relative detection spans."""

from app.detection.schemas import DetectionInput, Finding
from app.gateway.schemas import ChatMessage


class RedactionFailed(Exception):
    """No output may be forwarded when redaction fails."""


def _replace(text: str, spans: list[tuple[int, int, str]]) -> str:
    # Earliest start, then longest span, then category for identical bounds.
    spans.sort(key=lambda span: (span[0], -span[1], span[2]))
    parts = []
    cursor = 0
    for start, end, category in spans:
        if start >= cursor:
            parts.append(text[cursor:start])
            parts.append(f"[REDACTED:{category}]")
        # Extend coverage even if this match began inside the preceding match.
        cursor = max(cursor, end)
    parts.append(text[cursor:])
    return "".join(parts)


def redact_messages(
    messages: list[ChatMessage] | tuple[ChatMessage, ...],
    findings: list[Finding] | tuple[Finding, ...],
) -> list[ChatMessage]:
    """Apply findings to the exact messages inspected, without mutating them."""
    try:
        if not isinstance(messages, (list, tuple)) or not isinstance(findings, (list, tuple)):
            raise ValueError
        if any(not isinstance(m, ChatMessage) for m in messages):
            raise ValueError
        messages = [ChatMessage(role=m.role, content=m.content) for m in messages]
        source = DetectionInput(direction="request", messages=[m.content for m in messages])
        contents = redact_content(source, findings)
        return [
            ChatMessage(role=message.role, content=content)
            for message, content in zip(messages, contents, strict=True)
        ]
    except (AttributeError, TypeError, ValueError):
        # Discard validation diagnostics that may contain input values.
        pass
    raise RedactionFailed("Invalid redaction input")


def redact_content(source: DetectionInput, findings: list[Finding] | tuple[Finding, ...]) -> list[str]:
    """Apply the same bounds checks to requests and provider output."""
    try:
        spans = [[] for _ in source.messages]
        for item in findings:
            finding = Finding.model_validate(item)
            if finding.message_index is None or finding.start is None or finding.end is None:
                raise ValueError
            finding.check_bounds(source)
            spans[finding.message_index].append((finding.start, finding.end, finding.category))
        return [
            _replace(message.get_secret_value(), matches)
            for message, matches in zip(source.messages, spans, strict=True)
        ]
    except (AttributeError, TypeError, ValueError):
        pass
    raise RedactionFailed("Invalid redaction input")
