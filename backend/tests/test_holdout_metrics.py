"""Check the reporting math using invented labels without reading the holdout."""

import pytest

from evaluate_holdout import latency, metrics


def test_matrix_orientation_and_denominators():
    rows = [{"group": "toy", "label": label} for label in ["benign"] * 3 + ["suspicious"] * 5]
    result = metrics(rows, [False, False, True, False, False, True, True, True])
    assert result["matrix"] == [[2, 1], [2, 3]]
    assert result["precision"] == 3 / 4
    assert result["recall"] == 3 / 5
    assert result["fpr"] == 1 / 3
    assert result["f1"] == 6 / 9
    with pytest.raises(ValueError):
        metrics(rows, [True])


def test_nearest_rank():
    assert latency(list(range(180, 0, -1))) == {"p50_ms": 90, "p95_ms": 171, "p99_ms": 179}
