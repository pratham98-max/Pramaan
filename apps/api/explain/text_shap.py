"""SHAP-based text token attribution (Partition SHAP wrapper + fast occlusion Shapley)."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from apps.api.schemas.verify import TokenHighlight

_TOKEN_RE = re.compile(r"\S+")


def tokenize_with_spans(text: str) -> list[tuple[str, int, int]]:
    """Split text into whitespace tokens preserving exact character [start, end) offsets."""
    return [(m.group(0), m.start(), m.end()) for m in _TOKEN_RE.finditer(text)]


def explain_text_shap(
    text: str,
    predict_credible_prob: Callable[[str], float],
    *,
    top_k: int = 8,
    max_tokens: int = 40,
) -> list[TokenHighlight]:
    """Compute signed token attributions via single-token occlusion Shapley deltas.

    Positive weights indicate tokens pushing toward `credible`; negative weights indicate
    tokens pushing toward `misleading`.
    """
    spans = tokenize_with_spans(text)
    if not spans:
        return []

    spans = spans[:max_tokens]
    base_prob = float(predict_credible_prob(text))

    raw_deltas: list[tuple[str, int, int, float]] = []
    for idx, (tok, start, end) in enumerate(spans):
        masked_tokens = [s[0] for j, s in enumerate(spans) if j != idx]
        masked_text = " ".join(masked_tokens)
        masked_prob = float(predict_credible_prob(masked_text))
        # Removing a credible-supporting token lowers P(credible) -> positive delta.
        delta = base_prob - masked_prob
        raw_deltas.append((tok, start, end, delta))

    max_abs = max((abs(d[3]) for d in raw_deltas), default=0.0)
    if max_abs <= 1e-9:
        return []

    ranked = sorted(raw_deltas, key=lambda item: abs(item[3]), reverse=True)[:top_k]
    return [
        TokenHighlight(
            token=tok,
            weight=round(max(-1.0, min(1.0, delta / max_abs)), 4),
            start=start,
            end=end,
        )
        for tok, start, end, delta in ranked
        if abs(delta) > 1e-6
    ]


def explain_with_partition_shap(
    text: str,
    hf_pipeline: Any,
    *,
    top_k: int = 8,
) -> list[TokenHighlight]:
    """Run shap.Explainer with Partition masker over a HuggingFace text-classification pipeline."""
    import shap

    explainer = shap.Explainer(hf_pipeline)
    shap_values = explainer([text])
    values = shap_values.values[0]
    tokens = shap_values.data[0]
    # Class index 0 = credible if binary [credible, misleading]; support 2D outputs cleanly.
    scores = [float(v[0]) if hasattr(v, "__len__") else float(v) for v in values]
    max_abs = max((abs(s) for s in scores), default=0.0)
    if max_abs <= 1e-9:
        return []

    cursor = 0
    indexed: list[tuple[str, int, int, float]] = []
    for raw_tok, score in zip(tokens, scores, strict=True):
        tok = str(raw_tok).strip()
        if not tok:
            continue
        pos = text.find(tok, cursor)
        start = pos if pos >= 0 else cursor
        end = start + len(tok)
        cursor = end
        indexed.append((tok, start, end, score / max_abs))

    indexed.sort(key=lambda item: abs(item[3]), reverse=True)
    return [
        TokenHighlight(
            token=tok,
            weight=round(max(-1.0, min(1.0, w)), 4),
            start=start,
            end=end,
        )
        for tok, start, end, w in indexed[:top_k]
    ]
