from collections import Counter

from app.detection.credentials import CredentialDetector
from app.detection.pii import PIIDetector
from tests.evaluate_protection import evaluate
from tests.protection_holdout import HOLDOUT


def test_synthetic_redaction_coverage():
    counts, timings, benign_fp = evaluate(repeats=1)
    assert timings.keys() == CredentialDetector.categories | PIIDetector.categories | {
        "benign", "overall", "credentials", "PII"
    }
    assert benign_fp <= sum(row["fp"] for row in counts.values())
    total = sum(counts.values(), Counter())
    assert total["tp"] + total["fn"] == 41
    assert sum(counts[c]["fn"] for c in CredentialDetector.categories) == 0
    assert sum(counts[c]["tp"] for c in PIIDetector.categories) / 26 >= 0.95
    assert total["fp"] == 0
    for row in counts.values():
        assert row["tp"] > 0
        assert row["removed"] == row["tp"]


def test_holdout_redaction():
    counts, _, _ = evaluate(repeats=1, cases=HOLDOUT)
    total = sum(counts.values(), Counter())
    assert total["tp"] + total["fn"] == 30
    assert total["removed"] == total["tp"] > 0
