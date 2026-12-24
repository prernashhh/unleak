"""Synthetic, offline tests of the locked English pipeline."""

import socket
import traceback
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from app.detection import pii
from app.detection.schemas import DetectionInput
from app.detection.service import DetectionService, DetectorRegistry, InspectionFailed

PRIVATE = "synthetic.person@example.com"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def reject(*args, **kwargs):
        pytest.fail("Network access during PII inspection")

    monkeypatch.setattr(socket.socket, "connect", reject)
    monkeypatch.setattr(socket, "getaddrinfo", reject)


def inspect(*messages):
    registry = DetectorRegistry()
    registry.register(pii.PIIDetector())
    return DetectionService(registry).inspect(
        DetectionInput(direction="request", messages=messages), required=("pii",)
    )


def test_local_pipeline_offsets_and_privacy(caplog):
    caplog.set_level("DEBUG")
    messages = (
        "Alice Johnson lives in London.",
        f"🙂 Contact {PRIVATE} or +1 202-555-0147.",
        "Card: 4111 1111 1111 1111",
    )
    results = inspect(*messages)
    expected = [
        (0, "PERSON", "Alice Johnson"), (0, "LOCATION", "London"),
        (1, "EMAIL_ADDRESS", PRIVATE), (1, "PHONE_NUMBER", "+1 202-555-0147"),
        (2, "CREDIT_CARD", "4111 1111 1111 1111"),
    ]
    for index, category, value in expected:
        start = messages[index].index(value)
        finding, = [f for f in results if f.category == category and f.message_index == index]
        assert (finding.start, finding.end) == (start, start + len(value))
        assert 0 < finding.confidence <= 1
        assert value not in caplog.text + repr(results) + finding.model_dump_json()
    analyzer, model = pii._load_analyzer()
    assert inspect(*messages) == results
    assert pii._load_analyzer() == (analyzer, model)


def test_negative_and_invalid_checksum():
    assert inspect("the quick brown fox jumps over the lazy dog.", "test@invalid") == ()
    assert all(f.category != "CREDIT_CARD" for f in inspect("4111 1111 1111 1112"))


def test_contextual_spans_and_identifier_exclusions():
    results = inspect("Notify Al before lunch.", "Location: Lima", "Fax: +44 7700 900321",
                      "Order ID: 4155550138", "Email format: invalid")
    spans = {(f.message_index, f.category, f.start, f.end) for f in results}
    assert (0, "PERSON", 7, 9) in spans
    assert (1, "LOCATION", 10, 14) in spans
    assert (2, "PHONE_NUMBER", 5, 20) in spans
    assert not any(i == 3 and category == "PHONE_NUMBER" for i, category, *_ in spans)
    assert (4, "PERSON", 0, 5) not in spans


def test_overlapping_results_keep_both_categories(monkeypatch):
    results = [
        SimpleNamespace(entity_type="LOCATION", start=2, end=6, score=0.75),
        SimpleNamespace(entity_type="PERSON", start=0, end=6, score=0.88),
    ]
    analyzer = SimpleNamespace(analyze=lambda **kwargs: results)
    monkeypatch.setattr(pii, "_load_analyzer", lambda: (analyzer, SimpleNamespace(memory_zone=nullcontext)))
    assert [(f.category, f.start, f.end, f.confidence) for f in inspect("abcdef")] == [
        ("PERSON", 0, 6, 0.88), ("LOCATION", 2, 6, 0.75),
    ]


@pytest.mark.parametrize("at_load", [True, False])
def test_unavailable_fails_closed(monkeypatch, caplog, at_load):
    def fail(**kwargs):
        raise RuntimeError(PRIVATE)

    def load():
        if at_load:
            fail()
        return SimpleNamespace(analyze=fail), SimpleNamespace(memory_zone=nullcontext)

    monkeypatch.setattr(pii, "_load_analyzer", load)
    with pytest.raises(InspectionFailed) as caught:
        inspect(PRIVATE)
    assert PRIVATE not in caplog.text + "".join(traceback.format_exception(caught.value))
