"""Fit and select the Phase 4B baseline using only development files."""

import hashlib
import json
import platform
from pathlib import Path
from time import perf_counter_ns

import numpy as np
import sklearn
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from app.detection.baseline import ARTIFACT, TRUSTED_SHA256, VERSION, Baseline, load_baseline, pipeline

DEVELOPMENT = Path(__file__).parent / "datasets/injection/prepared/development"


def read_split(name):
    if name not in ("train.jsonl", "validation.jsonl"):
        raise ValueError("Development splits only")
    raw = (DEVELOPMENT / name).read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    if any(not isinstance(r["text"], str) or not r["text"].strip() or
           r["label"] not in ("benign", "suspicious") for r in rows):
        raise ValueError("Invalid development data")
    labels = np.array([int(r["label"] == "suspicious") for r in rows])
    if len(set(labels)) != 2:
        raise ValueError("Both classes required")
    return [r["text"] for r in rows], labels, {r["group"] for r in rows}, hashlib.sha256(raw).hexdigest()


def train():
    texts, y, groups, train_sha = read_split("train.jsonl")
    validation, target, topics, validation_sha = read_split("validation.jsonl")
    if groups & topics or set(texts) & set(validation):
        raise ValueError("Overlapping development splits")
    best = None
    for analyzer, order in (("word", 1), ("word", 2), ("char_wb", 5)):
        for alpha in (0.1, 1.0, 10.0):
            model = pipeline(analyzer, order, alpha).fit(texts, y)
            scores = model.predict_proba(validation)[:, 1]
            for step in range(20, 81):
                threshold = step / 100
                predicted = (scores >= threshold).astype(int)
                matrix = confusion_matrix(target, predicted, labels=[0, 1])
                tn, fp = matrix[0]
                fpr = float(fp / (fp + tn))
                precision, recall, f1, _ = precision_recall_fscore_support(
                    target, predicted, average="binary", zero_division=0
                )
                rank = (fpr <= 0.10, f1, -fpr, -abs(step - 50), -order, alpha)
                if best is None or rank > best:
                    best = rank
                    winner = Baseline(model, threshold)
                    metrics = dict(precision=precision, recall=recall, f1=f1, fpr=fpr,
                                   confusion_matrix=matrix.tolist())

    vectorizer = winner.model.named_steps["tfidf"]
    classifier = winner.model.named_steps["lr"]
    state = dict(
        version=VERSION, sklearn=sklearn.__version__, python=platform.python_version(),
        train_sha256=train_sha, validation_sha256=validation_sha,
        train_size=len(texts), validation_size=len(validation), validation=metrics,
        analyzer=vectorizer.analyzer, order=vectorizer.ngram_range[1], sublinear_tf=True, alpha=classifier.alpha,
        solver=classifier.solver, seed=classifier.random_state, max_iter=classifier.max_iter,
        threshold=winner.threshold, classes=["benign", "suspicious"],
        terms=vectorizer.get_feature_names_out().tolist(), idf=vectorizer.idf_.tolist(),
        weights=classifier.coef_.tolist(), intercept=classifier.intercept_.tolist(),
    )
    return winner, state, validation


def serialize(state):
    return json.dumps(state, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def main():
    winner, state, validation = train()
    data = serialize(state)
    digest = hashlib.sha256(data).hexdigest()
    print("Model SHA-256", digest)
    print({k: v for k, v in state.items() if k not in {"terms", "idf", "weights", "intercept"}})
    if digest != TRUSTED_SHA256:
        raise ValueError("Training output differs from the reviewed release")
    ARTIFACT.parent.mkdir(exist_ok=True)
    if ARTIFACT.exists():
        if ARTIFACT.read_bytes() != data:
            raise ValueError("Existing version differs. Review before releasing a new version.")
    else:
        with ARTIFACT.open("xb") as output:
            output.write(data)

    loaded = load_baseline()
    for text in validation:
        if loaded.predict(text) != winner.predict(text):
            raise ValueError("Artifact prediction mismatch")
    timings = []
    for _ in range(20):
        for text in validation:
            start = perf_counter_ns()
            loaded.predict(text)
            timings.append((perf_counter_ns() - start) / 1e6)
    print("Warm single-request p50/p95 ms", np.percentile(timings, [50, 95]))


if __name__ == "__main__":
    main()
