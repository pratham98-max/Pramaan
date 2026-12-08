"""Probability calibration (temperature scaling) and Expected Calibration Error (ECE)."""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import minimize_scalar


def softmax_logits(logits: NDArray[np.float64], temperature: float = 1.0) -> NDArray[np.float64]:
    """Compute temperature-scaled softmax probabilities for 2D logits [N, C]."""
    if temperature <= 0:
        raise ValueError("Temperature must be positive.")
    scaled = logits / temperature
    shifted = scaled - np.max(scaled, axis=1, keepdims=True)
    exps = np.exp(shifted)
    probs: NDArray[np.float64] = exps / np.sum(exps, axis=1, keepdims=True)
    return probs


def compute_ece(
    probs_positive: list[float] | NDArray[np.float64],
    y_true: list[int] | NDArray[np.int64],
    n_bins: int = 10,
) -> float:
    """Compute Expected Calibration Error (ECE) over binary positive-class probabilities.

    Args:
        probs_positive: Predicted probabilities P(label=1) in [0, 1].
        y_true: Binary labels in {0, 1}.
        n_bins: Number of uniform confidence bins.

    Returns:
        Scalar ECE in [0, 1].
    """
    probs_arr = np.asarray(probs_positive, dtype=np.float64)
    labels_arr = np.asarray(y_true, dtype=np.int64)
    if probs_arr.size == 0 or probs_arr.shape[0] != labels_arr.shape[0]:
        raise ValueError("probs_positive and y_true must be non-empty and equal length.")

    preds = (probs_arr >= 0.5).astype(np.int64)
    confidences = np.where(preds == 1, probs_arr, 1.0 - probs_arr)
    accuracies = (preds == labels_arr).astype(np.float64)

    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = float(probs_arr.shape[0])
    for i in range(n_bins):
        low, high = bin_edges[i], bin_edges[i + 1]
        upper_mask = confidences <= high if i == n_bins - 1 else confidences < high
        mask = (confidences >= low) & upper_mask
        count = int(np.sum(mask))
        if count > 0:
            bin_acc = float(np.mean(accuracies[mask]))
            bin_conf = float(np.mean(confidences[mask]))
            ece += (count / n) * abs(bin_acc - bin_conf)
    return round(float(ece), 5)


class TemperatureScaler:
    """Post-hoc temperature scaling calibrator fitted on validation logits."""

    def __init__(self, temperature: float = 1.0) -> None:
        self.temperature = temperature

    def fit(self, logits: NDArray[np.float64], y_true: list[int] | NDArray[np.int64]) -> float:
        """Fit scalar temperature T > 0 minimizing validation negative log-likelihood."""
        labels = np.asarray(y_true, dtype=np.int64)
        if logits.ndim != 2 or logits.shape[0] != labels.shape[0]:
            raise ValueError("logits must have shape [N, C] matching y_true length.")

        def _nll(temp: float) -> float:
            probs = softmax_logits(logits, temperature=temp)
            eps = 1e-12
            picked = np.clip(probs[np.arange(labels.shape[0]), labels], eps, 1.0)
            return float(-np.mean(np.log(picked)))

        res = minimize_scalar(_nll, bounds=(0.1, 10.0), method="bounded")
        self.temperature = float(res.x) if math.isfinite(float(res.x)) else 1.0
        return self.temperature

    def predict_proba(self, logits: NDArray[np.float64]) -> NDArray[np.float64]:
        """Return calibrated class probabilities for logits [N, C]."""
        return softmax_logits(logits, temperature=self.temperature)
