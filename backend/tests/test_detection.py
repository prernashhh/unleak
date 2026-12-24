"""Synthetic detectors only. No model, database or network required."""

import traceback

import pytest
from pydantic import ValidationError

from app.detection.schemas import DetectionInput, Finding
from app.detection.service import DetectionService, DetectorRegistry, InspectionFailed

PRIVATE = "SYNTHETIC_PRIVATE_VALUE"
SOURCE = DetectionInput(direction="request", messages=[PRIVATE, "a🙂b"])
META = dict(detector="stub", category="SYNTHETIC", severity="high", confidence=0.9)


class Stub:
    categories = frozenset({"SYNTHETIC"})

    def __init__(self, name, results):
        self.name = name
        self.results = results

    def detect(self, source):
        return self.results


class Broken(Stub):
    def detect(self, source):
        raise TimeoutError(source.messages[0].get_secret_value())


def service(*detectors):
    registry = DetectorRegistry()
    for detector in detectors:
        registry.register(detector)
    return DetectionService(registry)


def test_empty_success_and_private_input():
    source = DetectionInput(direction="response", messages=[PRIVATE])
    assert service(Stub("stub", [])).inspect(source, required=("stub",)) == ()
    assert source.model_dump() == {"direction": "response"}
    assert PRIVATE not in repr(source) + str(source) + repr(source.messages) + source.model_dump_json()


def test_order_optional_spans_and_unicode_bounds():
    span = Finding(**META, message_index=1, start=1, end=3)
    overall = Finding(**{**META, "detector": "other", "confidence": 0})
    message = Finding(**{**META, "confidence": 1}, message_index=0)
    engine = service(Stub("stub", [span, message]), Stub("other", [overall]))
    results = engine.inspect(SOURCE, required=("other", "stub"))
    assert results == (overall, span, message)
    assert all(PRIVATE not in result.model_dump_json() for result in results)


@pytest.mark.parametrize("changes", [
    {"confidence": value} for value in (-0.1, 1.1, float("nan"), float("inf"), True, "1")
] + [
    {"message_index": -1}, {"message_index": 0, "start": -1, "end": 1},
    {"message_index": 0, "start": 1}, {"message_index": 0, "end": 1},
    {"start": 0, "end": 1}, {"message_index": 0, "start": 2, "end": 2},
    {"message_index": 0, "start": 3, "end": 2}, {"severity": "unknown"},
    {"matched_text": PRIVATE},
])
def test_invalid_finding(changes):
    with pytest.raises(ValidationError) as caught:
        Finding(**{**META, **changes})
    assert PRIVATE not in str(caught.value)


@pytest.mark.parametrize("results", [
    None, {}, [None], [{"text": PRIVATE}],
    [Finding(**META, message_index=2)],
    [Finding(**META, message_index=1, start=0, end=4)],
    [Finding(**{**META, "detector": "other"})],
    [Finding(**{**META, "category": PRIVATE})],
    [Finding(**META).model_copy(update={"confidence": -1})],
])
def test_bad_detector_output_fails_closed(results):
    with pytest.raises(InspectionFailed) as caught:
        service(Stub("stub", results)).inspect(SOURCE, required=("stub",))
    assert PRIVATE not in str(caught.value)


def test_failure_never_returns_partial_results_or_exposes_input(caplog):
    engine = service(Stub("stub", [Finding(**META)]), Broken("broken", []))
    with pytest.raises(InspectionFailed) as caught:
        engine.inspect(SOURCE, required=("stub", "broken"))
    assert caught.value.__context__ is None
    assert PRIVATE not in "".join(traceback.format_exception(caught.value)) + caplog.text


def test_registry_rejects_duplicates_and_incomplete_plans():
    stub = Stub("stub", [])
    with pytest.raises(ValueError):
        service(stub, stub)
    for required in ((), ("stub", "stub"), ("stub", "missing")):
        with pytest.raises(InspectionFailed):
            service(stub).inspect(SOURCE, required=required)
