"""LIME-based text token attribution for faithfulness comparison against SHAP."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from sklearn.linear_model import Ridge

from apps.api.explain.text_shap import tokenize_with_spans
from apps.api.schemas.verify import TokenHighlight


def explain_text_lime(
    text: str,
    predict_credible_prob: Callable[[str], float],
    *,
    top_k: int = 8,
    num_samples: int = 64,
    seed: int = 42,
) -> list[TokenHighlight]:
    """Estimate local linear token attributions using LIME-style binary token masking.

    Positive weights indicate tokens pushing toward `credible`; negative weights indicate
    tokens pushing toward `misleading`.
    """
    spans = tokenize_with_spans(text)
    if not spans:
        return []

    n_tokens = len(spans)
    rng = np.random.default_rng(seed)

    # Row 0 = original unmasked text; remaining rows = random token subsets.
    masks = np.ones((num_samples, n_tokens), dtype=np.float64)
    for row_idx in range(1, num_samples):
        keep_prob = rng.uniform(0.35, 0.9)
        mask = (rng.random(n_tokens) < keep_prob).astype(np.float64)
        if not mask.any():
            mask[int(rng.integers(0, n_tokens))] = 1.0
        masks[row_idx] = mask

    perturbed_texts = [
        " ".join(spans[j][0] for j in range(n_tokens) if masks[row_idx, j] > 0.5)
        for row_idx in range(num_samples)
    ]
    preds = np.asarray([float(predict_credible_prob(t)) for t in perturbed_texts], dtype=np.float64)

    # Cosine kernel distance to original all-ones vector
    row_norms = np.linalg.norm(masks, axis=1) * np.sqrt(float(n_tokens))
    cos_sim = np.sum(masks, axis=1) / np.where(row_norms == 0.0, 1.0, row_norms)
    weights = np.exp(-((1.0 - cos_sim) ** 2) / 0.25)

    surrogate = Ridge(alpha=1.0, random_state=seed)
    surrogate.fit(masks, preds, sample_weight=weights)
    coefs = np.asarray(surrogate.coef_, dtype=np.float64)

    max_abs = float(np.max(np.abs(coefs))) if coefs.size else 0.0
    if max_abs <= 1e-9:
        return []

    indexed = [
        (spans[i][0], spans[i][1], spans[i][2], float(coefs[i] / max_abs)) for i in range(n_tokens)
    ]
    indexed.sort(key=lambda item: abs(item[3]), reverse=True)
    return [
        TokenHighlight(
            token=tok,
            weight=round(max(-1.0, min(1.0, w)), 4),
            start=start,
            end=end,
        )
        for tok, start, end, w in indexed[:top_k]
        if abs(w) > 1e-4
    ]
