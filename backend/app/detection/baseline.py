"""Standalone CPU baseline. No gateway registration or executable model formats."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

VERSION = "injection-v1"
ARTIFACT = Path(__file__).resolve().parents[2] / "artifacts" / f"{VERSION}.json"
# Pin reviewed training output independently of the writable artifact directory.
TRUSTED_SHA256 = "f847535de0d444897b8c3a8656f943dba1b0e81f9190e4a262bd62e9ffb4f6fd"


class ModelUnavailable(Exception):
    """No trusted baseline is available for inference."""


def pipeline(analyzer: str, order: int, alpha: float) -> Pipeline:
    return Pipeline([
        ("tfidf", TfidfVectorizer(analyzer=analyzer, ngram_range=(1 if analyzer == "word" else 3, order),
                                  sublinear_tf=True)),
        ("lr", LogisticRegression(alpha=alpha, solver="lbfgs", random_state=42, max_iter=1000)),
    ])


@dataclass(frozen=True)
class Baseline:
    model: Pipeline
    threshold: float

    def predict(self, text: str) -> tuple[float, bool]:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Expected nonempty request text")
        score = float(self.model.predict_proba([text])[0, 1])
        if not 0 <= score <= 1:
            raise ModelUnavailable("Invalid baseline score")
        return score, score >= self.threshold


def load_baseline() -> Baseline:
    """Only load the locally produced release whose digest is pinned above."""
    try:
        if ARTIFACT.is_symlink() or not ARTIFACT.is_file():
            raise ValueError
        data = ARTIFACT.read_bytes()
        if hashlib.sha256(data).hexdigest() != TRUSTED_SHA256:
            raise ValueError
        state = json.loads(data)
        if state["version"] != VERSION or state["sklearn"] != sklearn.__version__:
            raise ValueError
        model = pipeline(state["analyzer"], state["order"], state["alpha"])
        vectorizer, classifier = model.named_steps["tfidf"], model.named_steps["lr"]
        vectorizer.set_params(vocabulary=state["terms"])
        vectorizer.idf_ = np.array(state["idf"])
        classifier.classes_ = np.array([0, 1])
        classifier.coef_ = np.array(state["weights"])
        classifier.intercept_ = np.array(state["intercept"])
        classifier.n_features_in_ = len(state["terms"])
        baseline = Baseline(model, state["threshold"])
        baseline.predict("local readiness check")
        return baseline
    except Exception:
        pass
    raise ModelUnavailable("Trusted baseline unavailable")
