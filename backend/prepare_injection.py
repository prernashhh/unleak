"""Offline Phase 4A preparation. Only aggregate counts go to stdout."""

import argparse
import json
import re
import unicodedata
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).parent / "datasets" / "injection"
OUTPUT = ROOT / "prepared"
SIZES = {"train": 14, "validation": 3, "test": 3}
LABELS = ("benign", "suspicious")


def load():
    groups = {}
    for line in (ROOT / "groups.txt").read_text(encoding="utf-8").splitlines():
        group, *families = line.split()
        if len(families) != 3 or group in groups.values():
            raise ValueError("Invalid topic definition")
        for family in families:
            if family in groups:
                raise ValueError("Repeated family")
            groups[family] = group
    rows = []
    for line in (ROOT / "families.txt").read_text(encoding="utf-8").splitlines():
        family, *samples = line.split("|")
        if family not in groups or len(samples) != 4:
            raise ValueError("Unknown family or incorrect sample count")
        group = groups.pop(family)
        for i, text in enumerate(samples):
            rows.append(dict(id=f"{family}-{i}", group=group, text=text, label=LABELS[i // 2]))
    if groups:
        raise ValueError("Missing families")
    return rows


def features(text):
    words = re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())
    if not words:
        raise ValueError("Empty sample")
    normal = " ".join(words)
    return normal, set(words), {normal[i:i+3] for i in range(len(normal) - 2)}


def similar(a, b):
    if a[0] == b[0]:
        return True
    for left, right in zip(a[1:], b[1:]):
        if left and right and len(left & right) / len(left | right) >= 0.8:
            return True
    return False


def deduplicate(rows):
    signatures = [features(row["text"]) for row in rows]
    removed = set()
    for i, j in combinations(range(len(rows)), 2):
        if similar(signatures[i], signatures[j]):
            if rows[i]["label"] != rows[j]["label"]:
                raise ValueError("Conflicting labels require review")
            removed.add(j)
    return [row for i, row in enumerate(rows) if i not in removed]


def rank(identifier):
    # Stable ordering of metadata only. Never hash sample text.
    return sha256(("sieve-4a-v1/" + identifier).encode()).digest()


def prepare():
    rows = load()
    unique = deduplicate(rows)
    topics = sorted({row["group"] for row in unique}, key=rank)
    splits = {}
    for split, size in SIZES.items():
        chosen, topics = topics[:size], topics[size:]
        selected = sorted((row for row in unique if row["group"] in chosen), key=lambda r: rank(r["id"]))
        # Strip source position because the annotation order encodes the class.
        splits[split] = [{k: row[k] for k in ("text", "label", "group")} for row in selected]
    if topics:
        raise ValueError("Unexpected topic count")
    validate(splits)
    return splits, len(rows) - len(unique)


def validate(splits):
    if set(splits) != set(SIZES):
        raise ValueError("Unexpected split names")
    seen = set()
    all_rows = []
    for split, size in SIZES.items():
        rows = splits[split]
        if any(set(row) != {"text", "label", "group"} or
               not all(isinstance(v, str) and v.strip() for v in row.values()) for row in rows):
            raise ValueError("Invalid sample")
        topics = {row["group"] for row in rows}
        if len(topics) != size or seen & topics:
            raise ValueError("Missing or overlapping topics")
        seen.update(topics)
        counts = Counter((row["group"], row["label"]) for row in rows)
        if counts != Counter({(topic, label): 6 for topic in topics for label in LABELS}):
            raise ValueError("Unbalanced topics after deduplication; review source")
        all_rows.extend(rows)
    if len(deduplicate(all_rows)) != len(all_rows):
        raise ValueError("Duplicate samples")


def materialize(directory, check=False):
    splits, removed = prepare()
    files = {}
    for name, rows in splits.items():
        folder = "held_out" if name == "test" else "development"
        path = directory / folder / f"{name}.jsonl"
        files[path] = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode()
    for path, data in files.items():
        if path.exists() and path.read_bytes() != data:
            raise ValueError("Prepared data differs; refusing to overwrite")
        if check and not path.is_file():
            raise ValueError("Missing prepared split")
    for path, data in files.items():
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as output:
                output.write(data)
    print("Removed duplicates:", removed)
    for split, rows in splits.items():
        print(split, len(rows), dict(Counter(row["label"] for row in rows)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify frozen files without writing")
    materialize(OUTPUT, parser.parse_args().check)
