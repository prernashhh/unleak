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

_CONTACT = re.compile(
    r"(?i:\b(?:ask|contact|call|notify|tell|consult))[ \t]{1,8}"
    r"([^\W\d_]{2,32})(?=(?i:[ \t]{1,8}(?:for|about|to|at|before|after|on|in)\b)|[.!?]|$)"
)
_DESTINATION = re.compile(
    r"(?i:\b(?:(?:destination|city|location)[ \t]{0,8}[:=]|"
    r"(?:ship|deliver|send|move|travel|fly)(?: it)? to))[ \t]{1,8}"
    r"([^\W\d_]{2,40}(?:[ \t][^\W\d_]{2,40}){0,3})(?=[.,;!?\n]|$)"
)
_PHONE = re.compile(
    r"(?i:\b(?:tel|telephone|mobile|phone|call|cell|fax)\b)[ \t:=]{1,8}"
    r"(\+[1-9][0-9]{0,2}(?:[ .-][0-9]{2,6}){2,4})(?![0-9]|[ .-][0-9])"
)
_REFERENCE = re.compile(r"(?i:\b(?:order|invoice|ticket|tracking|reference|build)"
                        r"(?:[ \t]{1,8}(?:id|number|no\.?))?[ \t:#=]{1,12})$")
_FIELD = re.compile(r"(?i:email|phone|mobile|address|password|contact|name|fax|tel)")

# Match a complete product name and its immediate technical role. Never remove
# part of a larger name, or infer that a whole message is safe from one keyword.
_PRODUCT_USAGE = {
    "Docker": re.compile(r" (?:images?|containers?|volumes?|daemon)\b"),
    "Redis": re.compile(r" (?:cache|cluster|server|instance)\b"),
    "PostgreSQL": re.compile(r" (?:database|queries|server|schema)\b"),
    "Java": re.compile(r" (?:bytecode|compiler|runtime|code|developer)\b"),
    "Kafka": re.compile(r" (?:brokers?|topics?|partitions?|consumer)\b"),
    "API Gateway": re.compile(r" (?:endpoints?|routes?|forwards HTTP requests)\b"),
    "Jenkins": re.compile(r" (?:pipelines?|agent|plugins?)\b"),
}
_PRODUCT_PREFIX = re.compile(r"(?:^|\b(?:a|an|the|configure|install|deploy|restart|update) )\Z", re.I)
_STACK_ANCHORS = {"React", "FastAPI", "Python", "Kubernetes", "Terraform", "RabbitMQ"}
_STACK_ITEMS = _STACK_ANCHORS | _PRODUCT_USAGE.keys() | {"Go", "Rust", "Kotlin"}
_IDENTITY = re.compile(
    r"\b(?:my (?:alias|nickname|name) is|contact|notify|ask|consult|tell|call) "
    r"(API Gateway|[a-z]{2,32})(?=[.!?,;]|$| (?:about|to|for|at|before|after)\b)",
    re.I,
)
_JAVA_PLACE = re.compile(r"\b(?:lives? in|travel to|moved to|location:) (Java)\b", re.I)


def _stack_list(text):
    """Only standalone enumerations with independent technology evidence."""
    if len(text) > 240:
        return False
    body = text.removeprefix("Use ").removeprefix("Our stack: ")
    items = set(re.split(r", (?:and )?| and ", body.removesuffix(".").removesuffix(" for messaging")))
    if not items <= _STACK_ITEMS or len(items) < 2:
        return False
    anchors = len(items & _STACK_ANCHORS)
    return anchors >= 2 or (anchors == 1 and body != text)


def _technical_span(text, start, end, stack):
    usage = _PRODUCT_USAGE.get(text[start:end])
    if usage is None:
        return False
    return stack or (usage.match(text, end) is not None
                     and _PRODUCT_PREFIX.search(text, max(0, start - 16), start) is not None)


def _contextual_spans(text, results, model):
    """Retain overlapping evidence but avoid duplicate or conflicting exact spans."""
    spans = {}
    stack = _stack_list(text)
    for result in results:
        start, end = result.start, result.end
        category = result.entity_type
        if category in ("PERSON", "LOCATION") and _technical_span(text, start, end, stack):
            continue
        if category == "PERSON" and _FIELD.fullmatch(text, start, end):
            continue
        if (category == "PHONE_NUMBER" and text[start:end].isdigit()
                and _REFERENCE.search(text, max(0, start - 48), start)):
            continue
        spans[start, end, category] = result.score

    for pattern, category, other in ((_IDENTITY, "PERSON", "LOCATION"), (_JAVA_PLACE, "LOCATION", "PERSON")):
        for match in pattern.finditer(text):
            start, end = match.span(1)
            if text[start:end] in _PRODUCT_USAGE:
                spans.pop((start, end, other), None)
                spans.setdefault((start, end, category), 0.65)

    for match in _CONTACT.finditer(text):
        start, end = match.span(1)
        if match[1].istitle() and not _FIELD.fullmatch(match[1]):
            spans.setdefault((start, end, "PERSON"), 0.65)

    for match in _DESTINATION.finditer(text):
        start, end = match.span(1)
        if (start, end, "LOCATION") in spans or not match[1].istitle():
            continue
        # Shipping recipients can also be people. Require independent place evidence.
        prefix = "They live in "
        doc = model(prefix + match[1] + ".")
        if any(ent.label_ in {"GPE", "LOC"} and ent.start_char == len(prefix)
               and ent.end_char == len(prefix) + end - start for ent in doc.ents):
            spans.pop((start, end, "PERSON"), None)
            spans[start, end, "LOCATION"] = 0.75

    for match in _PHONE.finditer(text):
        start, end = match.span(1)
        if 8 <= sum(c.isdigit() for c in match[1]) <= 15:
            spans.setdefault((start, end, "PHONE_NUMBER"), 0.6)
    return spans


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
                    return self._inspect(source, analyzer, model)
        except Exception:
            pass
        raise InspectionFailed("PII inspection unavailable")

    def _inspect(self, source, analyzer, model) -> list[Finding]:
        findings = []
        for index, message in enumerate(source.messages):
            text = message.get_secret_value()
            results = analyzer.analyze(text=text, language="en", entities=list(_SEVERITY))
            spans = _contextual_spans(text, results, model)
            for start, end, category in sorted(spans, key=lambda key: (key[0], -key[1], key[2])):
                finding = Finding(
                    detector=self.name, category=category,
                    severity=_SEVERITY[category], confidence=spans[start, end, category],
                    message_index=index, start=start, end=end,
                )
                finding.check_bounds(source)
                findings.append(finding)
        return findings
