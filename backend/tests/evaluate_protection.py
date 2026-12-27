"""Run with python -m tests.evaluate_protection. Only aggregate output is emitted."""

from collections import Counter, defaultdict
from math import ceil
from time import perf_counter_ns

from app.detection.credentials import CredentialDetector
from app.detection.pii import PIIDetector
from app.detection.schemas import DetectionInput
from app.gateway.protection import inspect_content
from app.gateway.redaction import redact_messages
from app.gateway.schemas import ChatMessage
from tests.protection_dataset import CASES


def evaluate(repeats=5, cases=CASES, threshold=0.0):
    counts = defaultdict(Counter)
    latency = defaultdict(list)
    benign_fp = 0
    inspect_content(DetectionInput(direction="request", messages=["warm up"]))
    for parts in cases:
        text = ""
        expected = Counter()
        for part in parts:
            if isinstance(part, str):
                text += part
            else:
                category, value = part
                expected[category, 0, len(text), len(text) + len(value)] += 1
                text += value
        source = DetectionInput(direction="request", messages=[text])
        labels = {key[0] for key in expected} or {"benign"}
        for _ in range(repeats):
            start = perf_counter_ns()
            findings = inspect_content(source)
            elapsed = (perf_counter_ns() - start) / 1e6
            latency["overall"].append(elapsed)
            for group, categories in (("credentials", CredentialDetector.categories), ("PII", PIIDetector.categories)):
                if labels & categories:
                    latency[group].append(elapsed)
            for label in labels:
                latency[label].append(elapsed)
        findings = tuple(f for f in findings if f.detector != "pii" or f.confidence >= threshold)
        actual = Counter((f.category, f.message_index, f.start, f.end) for f in findings)
        if not expected:
            benign_fp += actual.total()
        output, = redact_messages([ChatMessage(role="user", content=text)], findings)
        for metric, spans in (("tp", expected & actual), ("fp", actual - expected), ("fn", expected - actual)):
            for (category, _, start, end), n in spans.items():
                counts[category][metric] += n
                if metric == "tp" and text[start:end] not in output.content:
                    counts[category]["removed"] += n
    return counts, latency, benign_fp


def report(label, counts, durations=()):
    tp, fp, fn = (counts[key] for key in ("tp", "fp", "fn"))
    def ratio(n, d):
        return f"{n / d:.1%}" if d else "n/a"

    p95 = f"{sorted(durations)[ceil(len(durations) * 0.95) - 1]:.2f}" if durations else "-"
    print(label, tp, fp, fn, ratio(tp, tp + fp), ratio(tp, tp + fn),
          ratio(2 * tp, 2 * tp + fp + fn), counts["removed"], p95)


def benchmark(cases):
    counts, latency, benign_fp = evaluate(cases=cases)
    print("category TP FP FN precision recall F1 removed p95_ms")
    for category in sorted(counts):
        report(category, counts[category], latency[category])
    report("benign_subset", Counter(fp=benign_fp), latency["benign"])
    for group, categories in (("credentials", CredentialDetector.categories), ("PII", PIIDetector.categories)):
        report(group, sum((counts[c] for c in categories), Counter()), latency[group])
    report("overall", sum(counts.values(), Counter()), latency["overall"])


if __name__ == "__main__":
    from tests.pii_context_dev import DEV
    from tests.pii_context_holdout import HOLDOUT as CONTEXT_HOLDOUT
    from tests.protection_holdout import HOLDOUT

    print("Original")
    benchmark(CASES)
    print("Held out")
    benchmark(HOLDOUT)
    print("Technical context development")
    benchmark(DEV)
    print("Technical context held out")
    benchmark(CONTEXT_HOLDOUT)
