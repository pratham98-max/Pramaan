"""TF-IDF + Logistic Regression multilingual text misinformation baseline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import FeatureUnion, Pipeline

from ml.common.calibration import TemperatureScaler, compute_ece
from ml.common.metrics import compute_per_language_metrics
from ml.common.seed import set_seed
from ml.text.dataset import TextRecord


@dataclass
class BaselineRunResult:
    """Output metrics and fitted temperature from a TF-IDF+LR baseline run."""

    metrics_by_lang: dict[str, dict[str, Any]]
    ece_uncalibrated: float
    ece_calibrated: float
    temperature: float


class TfidfLogisticBaseline:
    """Character + word n-gram TF-IDF with class-balanced Logistic Regression."""

    def __init__(self, seed: int = 42, max_features: int = 20000) -> None:
        self.seed = seed
        features = FeatureUnion(
            [
                (
                    "char_wb",
                    TfidfVectorizer(
                        analyzer="char_wb",
                        ngram_range=(3, 5),
                        max_features=max_features,
                        sublinear_tf=True,
                    ),
                ),
                (
                    "word",
                    TfidfVectorizer(
                        analyzer="word",
                        ngram_range=(1, 2),
                        max_features=max_features,
                        sublinear_tf=True,
                    ),
                ),
            ]
        )
        self.pipeline = Pipeline(
            [
                ("features", features),
                (
                    "clf",
                    LogisticRegression(
                        class_weight="balanced",
                        max_iter=1000,
                        random_state=seed,
                    ),
                ),
            ]
        )
        self.scaler = TemperatureScaler()

    def fit(self, records: list[TextRecord]) -> None:
        """Fit the TF-IDF + LogisticRegression pipeline on unified TextRecords."""
        set_seed(self.seed)
        texts = [r.text for r in records]
        labels = [r.label for r in records]
        self.pipeline.fit(texts, labels)

    def predict_logits(self, texts: list[str]) -> NDArray[np.float64]:
        """Return 2-class pseudo-logits [N, 2] suitable for temperature scaling."""
        scores = np.asarray(self.pipeline.decision_function(texts), dtype=np.float64)
        if scores.ndim == 1:
            return np.stack([-0.5 * scores, 0.5 * scores], axis=1)
        return scores

    def evaluate(self, records: list[TextRecord], calibrate: bool = True) -> BaselineRunResult:
        """Evaluate on records and optionally fit temperature scaling on logits."""
        texts = [r.text for r in records]
        y_true = [r.label for r in records]
        langs = [r.lang for r in records]

        logits = self.predict_logits(texts)
        raw_probs = TemperatureScaler(temperature=1.0).predict_proba(logits)[:, 1]
        ece_raw = compute_ece(raw_probs, y_true)

        if calibrate:
            self.scaler.fit(logits, y_true)
        cal_probs = self.scaler.predict_proba(logits)[:, 1]
        ece_cal = compute_ece(cal_probs, y_true)
        preds = [int(p >= 0.5) for p in cal_probs]

        return BaselineRunResult(
            metrics_by_lang=compute_per_language_metrics(y_true, preds, langs),
            ece_uncalibrated=ece_raw,
            ece_calibrated=ece_cal,
            temperature=round(self.scaler.temperature, 4),
        )
