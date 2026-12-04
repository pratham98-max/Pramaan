"""Per-language classification metrics, fake-class recall, and confusion matrices."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from sklearn.metrics import confusion_matrix, precision_recall_fscore_support


@dataclass(frozen=True)
class ClassificationMetrics:
    """Summary classification metrics for binary (0=credible, 1=misleading) evaluation."""

    support: int
    macro_f1: float
    fake_precision: float
    fake_recall: float
    fake_f1: float
    accuracy: float
    confusion_matrix: list[list[int]]

    def to_dict(self) -> dict[str, Any]:
        """Return JSON-serializable dictionary representation."""
        return asdict(self)


def compute_binary_metrics(
    y_true: list[int],
    y_pred: list[int],
) -> ClassificationMetrics:
    """Compute macro-F1, fake-class (label=1) precision/recall/F1, accuracy, and confusion matrix.

    Args:
        y_true: Ground-truth labels in {0, 1}.
        y_pred: Predicted labels in {0, 1}.

    Returns:
        ClassificationMetrics instance.
    """
    if not y_true or len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must be non-empty and equal length.")

    prec, rec, f1, _ = precision_recall_fscore_support(
        y_true,
        y_pred,
        labels=[0, 1],
        zero_division=0,
    )
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    acc = sum(1 for yt, yp in zip(y_true, y_pred, strict=True) if yt == yp) / len(y_true)
    macro_f1 = float((f1[0] + f1[1]) / 2.0)

    return ClassificationMetrics(
        support=len(y_true),
        macro_f1=round(macro_f1, 4),
        fake_precision=round(float(prec[1]), 4),
        fake_recall=round(float(rec[1]), 4),
        fake_f1=round(float(f1[1]), 4),
        accuracy=round(float(acc), 4),
        confusion_matrix=[[int(v) for v in row] for row in cm.tolist()],
    )


def compute_per_language_metrics(
    y_true: list[int],
    y_pred: list[int],
    langs: list[str],
) -> dict[str, dict[str, Any]]:
    """Compute overall and per-language metrics grouped by ISO language code.

    Args:
        y_true: Ground-truth labels in {0, 1}.
        y_pred: Predicted labels in {0, 1}.
        langs: Language code per item (same length as y_true).

    Returns:
        Dict mapping 'overall' and each language code to metrics dicts.
    """
    if len(langs) != len(y_true):
        raise ValueError("langs must match length of y_true.")

    results: dict[str, dict[str, Any]] = {
        "overall": compute_binary_metrics(y_true, y_pred).to_dict(),
    }
    for lang in sorted(set(langs)):
        idx = [i for i, code in enumerate(langs) if code == lang]
        sub_true = [y_true[i] for i in idx]
        sub_pred = [y_pred[i] for i in idx]
        results[lang] = compute_binary_metrics(sub_true, sub_pred).to_dict()
    return results
