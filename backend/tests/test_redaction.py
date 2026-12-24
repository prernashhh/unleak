"""Synthetic span replacement and fail-closed checks."""

import traceback
from itertools import permutations

import pytest

from app.detection.credentials import CredentialDetector
from app.detection.schemas import DetectionInput, Finding
from app.gateway.redaction import RedactionFailed, redact_messages
from app.gateway.schemas import ChatMessage


def span(start, end, category="PERSON", index=0):
    return Finding(
        detector="pii", category=category, severity="high", confidence=0.9,
        message_index=index, start=start, end=end,
    )


def test_chained_partial_and_nested_overlaps_are_order_independent():
    messages = [ChatMessage(role="user", content="(abcdefghijk)")]
    findings = [span(1, 5), span(2, 4), span(4, 9, "LOCATION"), span(8, 12)]
    for order in permutations(findings):
        assert redact_messages(messages, order)[0].content == "([REDACTED:PERSON])"


def test_identical_and_adjacent_spans():
    messages = [ChatMessage(role="assistant", content="abcdefgh")]
    findings = [span(0, 2), span(0, 4), span(0, 4, "LOCATION"), span(0, 4), span(4, 8)]
    assert redact_messages(messages, findings)[0].content == "[REDACTED:LOCATION][REDACTED:PERSON]"


def test_unicode_multiline_and_message_order():
    messages = [
        ChatMessage(role="system", content="  keep\r\n"),
        ChatMessage(role="user", content="🙂 e\u0301\n東京\nend"),
        ChatMessage(role="assistant", content="東京 東京"),
    ]
    original = [m.content for m in messages]
    findings = (span(3, 5, "LOCATION", 2), span(2, 7, index=1), span(0, 2, "LOCATION", 2))
    result = redact_messages(messages, findings)
    assert [m.role for m in result] == ["system", "user", "assistant"]
    assert [m.content for m in result] == [
        "  keep\r\n", "🙂 [REDACTED:PERSON]\nend", "[REDACTED:LOCATION] [REDACTED:LOCATION]",
    ]
    assert [m.content for m in messages] == original
    assert redact_messages(messages, ()) == messages


def test_real_credential_spans_and_no_retained_mapping(caplog):
    token = "ghp_" + "Z" * 36
    text = f'password="Bearer {token}" and Bearer {token}'
    findings = CredentialDetector().detect(DetectionInput(direction="request", messages=[text]))
    result, = redact_messages([ChatMessage(role="user", content=text)], findings)
    assert result.content == 'password="[REDACTED:PASSWORD]" and Bearer [REDACTED:GITHUB_TOKEN]'
    assert token not in result.model_dump_json() + caplog.text


@pytest.mark.parametrize("change", [
    {"start": -1}, {"start": 1.5}, {"end": 500}, {"end": 0}, {"start": 4, "end": 2},
    {"message_index": -1}, {"message_index": 1}, {"message_index": None},
    {"start": None}, {"end": None}, {"start": None, "end": None},
    {"category": "invalid]"}, {"confidence": float("nan")},
])
def test_invalid_span_aborts_entire_operation(change, caplog):
    original = "synthetic-private-value"
    message = ChatMessage(role="user", content=original)
    invalid = span(0, 3).model_copy(update=change)
    with pytest.raises(RedactionFailed) as caught:
        redact_messages([message], [span(0, 2), invalid])
    assert message.content == original
    assert caught.value.__context__ is None
    assert original not in caplog.text + "".join(traceback.format_exception(caught.value))


@pytest.mark.parametrize("findings", [None, {}, "", [None]])
def test_missing_or_malformed_results_are_not_clean(findings):
    with pytest.raises(RedactionFailed):
        redact_messages([ChatMessage(role="user", content="synthetic")], findings)


@pytest.mark.parametrize("messages", [[], [None], [ChatMessage.model_construct(role="user", content="")]])
def test_invalid_messages_fail_closed(messages):
    with pytest.raises(RedactionFailed):
        redact_messages(messages, [])
