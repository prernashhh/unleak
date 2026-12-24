from collections import Counter

from app.detection.credentials import CredentialDetector
from app.detection.pii import PIIDetector
from tests.evaluate_protection import evaluate


def test_synthetic_redaction_coverage():
    counts, timings, benign_fp = evaluate(repeats=1)
    assert timings.keys() == CredentialDetector.categories | PIIDetector.categories | {"benign"}
    assert benign_fp <= sum(row["fp"] for row in counts.values())
    total = sum(counts.values(), Counter())
    assert total["tp"] + total["fn"] == 41
    for row in counts.values():
        assert row["tp"] > 0
        assert row["removed"] == row["tp"]
