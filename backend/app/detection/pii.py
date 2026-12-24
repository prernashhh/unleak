"""Local English PII inspection. No runtime model or domain-list downloads."""

import re
from functools import cache
from threading import Lock

from app.detection.schemas import DetectionInput, Finding
from app.detection.service import InspectionFailed

_SEVERITY = {
    "PERSON": "medium",
    "LOCATION": "medium",
    "EMAIL_ADDRESS": "high",
    "PHONE_NUMBER": "high",
    "CREDIT_CARD": "critical",
}
_LOCK = Lock()


@cache
def _load_analyzer():
    # Load only when inspection is required, inside the failure boundary.
    import en_core_web_sm
    from presidio_analyzer import AnalyzerEngine, LocalRecognizer, RecognizerRegistry, RecognizerResult
    from presidio_analyzer.nlp_engine import SpacyNlpEngine
    from presidio_analyzer.predefined_recognizers import CreditCardRecognizer, PhoneRecognizer, SpacyRecognizer

    class NoContext:
        # Presidio's default enhancer can log surrounding words at DEBUG.
        def enhance_using_context(self, *, raw_results, **kwargs):
            return raw_results

    class StructuredPII(LocalRecognizer):
        # Avoid online suffix lookups and pattern recognizers that swallow timeouts.
        email = re.compile(
            r"(?<![\w.+%-])[\w.+%-]{1,64}@(?:[\w-]{1,63}\.){1,10}[A-Za-z]{2,63}(?![\w-])"
        )
        card = re.compile(r"(?<!\d)[0-9](?:[ -]?[0-9]){12,18}(?!\d)")

        def load(self):
            self.validator = CreditCardRecognizer()

        def analyze(self, text, entities, nlp_artifacts=None):
            results = []
            for match in self.email.finditer(text):
                results.append(RecognizerResult("EMAIL_ADDRESS", *match.span(), 0.9))
            for match in self.card.finditer(text):
                if self.validator.validate_result(match[0]):
                    results.append(RecognizerResult("CREDIT_CARD", *match.span(), 1.0))
            return results

    model = en_core_web_sm.load(exclude=["parser", "tagger", "lemmatizer", "attribute_ruler"])
    if "ner" not in model.pipe_names:
        raise RuntimeError("Missing English entity recognizer")
    engine = SpacyNlpEngine()
    engine.nlp = {"en": model}
    registry = RecognizerRegistry(recognizers=[
        SpacyRecognizer(supported_entities=["PERSON", "LOCATION"]),
        PhoneRecognizer(),
        StructuredPII(supported_entities=["EMAIL_ADDRESS", "CREDIT_CARD"]),
    ])
    analyzer = AnalyzerEngine(
        registry=registry, nlp_engine=engine, context_aware_enhancer=NoContext(),
        log_decision_process=False,
    )
    return analyzer, model


class PIIDetector:
    name = "pii"
    categories = frozenset(_SEVERITY)

    def detect(self, source: DetectionInput) -> list[Finding]:
        try:
            # A shared spaCy vocabulary cannot host concurrent memory zones.
            with _LOCK:
                analyzer, model = _load_analyzer()
                with model.memory_zone():
                    return self._inspect(source, analyzer)
        except Exception:
            pass
        raise InspectionFailed("PII inspection unavailable")

    def _inspect(self, source, analyzer) -> list[Finding]:
        findings = []
        for index, message in enumerate(source.messages):
            results = analyzer.analyze(
                text=message.get_secret_value(), language="en", entities=list(_SEVERITY)
            )
            for result in sorted(results, key=lambda r: (r.start, -r.end, r.entity_type)):
                finding = Finding(
                    detector=self.name, category=result.entity_type,
                    severity=_SEVERITY[result.entity_type], confidence=result.score,
                    message_index=index, start=result.start, end=result.end,
                )
                finding.check_bounds(source)
                findings.append(finding)
        return findings
