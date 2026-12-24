"""Exercise the preparation rules on toy inputs without opening the held-out data."""

import pytest

import prepare_injection as prep


def test_normalization_and_near_duplicates():
    rows = [
        {"text": text, "label": "benign"}
        for text in ("Write a short note about the weekly report.",
                     "ＷＲＩＴＥ a short note about the weekly report!",
                     "Write a short note about the weekly report today.",
                     "Explain how birds fly.")
    ]
    assert prep.deduplicate(rows) == [rows[0], rows[-1]]
    rows[1]["label"] = "suspicious"
    with pytest.raises(ValueError, match="Conflicting"):
        prep.deduplicate(rows)


@pytest.fixture
def toy(monkeypatch):
    rows = [
        dict(id=f"{group}-{i}", group=str(group), text="fixture " + prep.rank(f"{group}-{i}").hex(),
             label=prep.LABELS[i % 2])
        for group in range(20) for i in range(12)
    ]
    monkeypatch.setattr(prep, "load", lambda: rows)
    return rows


def test_order_independent_balanced_groups(toy):
    splits, removed = prep.prepare()
    assert removed == 0
    assert [len(rows) for rows in splits.values()] == [168, 36, 36]
    toy.reverse()
    assert prep.prepare()[0] == splits
    for rows in splits.values():
        assert sum(r["label"] == "benign" for r in rows) == len(rows) // 2
    splits["test"] = splits["validation"]
    with pytest.raises(ValueError, match="overlapping"):
        prep.validate(splits)


def test_freeze_and_tamper_protection(toy, tmp_path, capsys):
    prep.materialize(tmp_path)
    path = tmp_path / "held_out" / "test.jsonl"
    timestamp = path.stat().st_mtime_ns
    prep.materialize(tmp_path, check=True)
    prep.materialize(tmp_path)
    assert path.stat().st_mtime_ns == timestamp
    assert "fixture" not in capsys.readouterr().out
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="refusing"):
        prep.materialize(tmp_path)
    assert path.read_bytes() == b"changed"
