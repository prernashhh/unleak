from typing import Protocol

from app.detection.schemas import DetectionInput, Finding


class Detector(Protocol):
    name: str
    categories: frozenset[str]

    def detect(self, source: DetectionInput) -> list[Finding]: ...


class InspectionFailed(Exception):
    """Inspection did not complete. Callers must stop processing."""


class InputTooLong(InspectionFailed, ValueError):
    """A message exceeds what the classifier can inspect. It is refused, never truncated."""


class DetectorRegistry:
    def __init__(self) -> None:
        self._detectors: dict[str, Detector] = {}

    def register(self, detector: Detector) -> None:
        if not detector.name or detector.name in self._detectors or not detector.categories:
            raise ValueError("Detector must have a unique name and declared categories")
        self._detectors[detector.name] = detector

    def resolve(self, name: str) -> Detector:
        detector = self._detectors.get(name)
        if detector is None:
            raise InspectionFailed("Required detector unavailable")
        return detector


class DetectionService:
    def __init__(self, registry: DetectorRegistry) -> None:
        self._registry = registry

    def inspect(self, source: DetectionInput, *, required: tuple[str, ...]) -> tuple[Finding, ...]:
        if not required or len(set(required)) != len(required):
            raise InspectionFailed("Expected a nonempty list of unique detectors")
        findings = []
        for name in required:
            detector = self._registry.resolve(name)
            try:
                results = detector.detect(source)
                if not isinstance(results, list):
                    raise ValueError("Invalid detector result")
                for result in results:
                    finding = Finding.model_validate(result)
                    if finding.detector != name or finding.category not in detector.categories:
                        raise ValueError("Undeclared finding metadata")
                    finding.check_bounds(source)
                    findings.append(finding)
            except Exception as exc:
                # Do not retain a detector exception containing input or model diagnostics.
                failure = (InputTooLong("Input too long") if isinstance(exc, InputTooLong)
                           else InspectionFailed("Required detector failed"))
            else:
                continue
            raise failure
        return tuple(findings)
