"""Exact-span and redaction gates for the frozen synthetic context splits."""

from types import SimpleNamespace

import pytest

from app.detection import pii
from app.detection.schemas import DetectionInput
from app.detection.service import InspectionFailed
from app.gateway.protection import inspect_content
from app.gateway.redaction import redact_content
from tests.pii_context_dev import DEV
from tests.pii_context_holdout import HOLDOUT


def annotated(parts):
    text = ""
    expected = set()
    for part in parts:
        if isinstance(part, str):
            text += part
        else:
            category, value = part
            expected.add((category, len(text), len(text) + len(value)))
            text += value
    return text, expected


def test_disjoint_fixtures():
    messages = [annotated(parts)[0].casefold() for parts in DEV + HOLDOUT]
    assert len(set(messages)) == len(messages) == 80


@pytest.mark.parametrize("direction", ["request", "response"])
def test_development_spans_and_position_specific_redaction(direction):
    for index, parts in enumerate(DEV, 1):
        text, expected = annotated(parts)
        source = DetectionInput(direction=direction, messages=[text])
        findings = inspect_content(source)
        assert {(f.category, f.start, f.end) for f in findings} == expected, index
        masked = "".join(p if isinstance(p, str) else f"[REDACTED:{p[0]}]" for p in parts)
        assert redact_content(source, findings) == [masked], index


def test_holdout_no_new_misses():
    # Existing boundary, missed-name and category errors. Improvements are welcome.
    known = {(21, "PERSON", 5, 12), (27, "PERSON", 0, 10), (37, "PERSON", 25, 37)}
    extras = 0
    for index, parts in enumerate(HOLDOUT, 1):
        text, expected = annotated(parts)
        source = DetectionInput(direction="response", messages=[text])
        findings = inspect_content(source)
        actual = {(f.category, f.start, f.end) for f in findings}
        for span in expected - actual:
            assert (index, *span) in known
            # Boundary and category errors still mask the full sensitive value.
            # Do not let an existing scoring error turn into a disclosure.
            if index in (21, 37):
                _, start, end = span
                assert text[start:end] not in redact_content(source, findings)[0], index
        extras += len(actual - expected)
    assert extras <= 14


@pytest.mark.parametrize("term", ["Docker", "Redis", "PostgreSQL", "Java", "Kafka", "API Gateway", "Jenkins"])
def test_no_suppression_for_bare_terms_or_larger_names(term):
    for text in (term, "Alex " + term, term + " Smith"):
        for category in ("PERSON", "LOCATION"):
            hit = SimpleNamespace(start=0, end=len(text), entity_type=category, score=0.85)
            assert pii._contextual_spans(text, [hit], None) == {(0, len(text), category): 0.85}


def test_context_error_fails_closed(monkeypatch):
    def broken(*args):
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(pii, "_stack_list", broken)
    with pytest.raises(InspectionFailed):
        inspect_content(DetectionInput(direction="request", messages=["Docker image"]))
