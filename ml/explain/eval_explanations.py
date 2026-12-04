"""Deletion/insertion faithfulness evaluation comparing SHAP and LIME text explanations."""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from apps.api.explain.text_lime import explain_text_lime
from apps.api.explain.text_shap import explain_text_shap, tokenize_with_spans
from apps.api.schemas.verify import TokenHighlight
from ml.text.baseline import TfidfLogisticBaseline
from ml.text.dataset import load_pramaan_jsonl


@dataclass(frozen=True)
class FaithfulnessResult:
    """Deletion and insertion fidelity metrics for one text explanation."""

    deletion_drop: float
    insertion_gain: float
    latency_ms: float

    def to_dict(self) -> dict[str, float]:
        """Return dictionary representation."""
        return asdict(self)


def evaluate_deletion_insertion(
    text: str,
    predict_credible_prob: Callable[[str], float],
    highlights: list[TokenHighlight],
    *,
    steps: int = 5,
    latency_ms: float = 0.0,
) -> FaithfulnessResult:
    """Measure deletion probability drop and insertion probability gain for top attributions.

    Targets whichever class (`credible` vs `misleading`) the full text favours.
    """
    spans = tokenize_with_spans(text)
    if not spans or not highlights:
        return FaithfulnessResult(deletion_drop=0.0, insertion_gain=0.0, latency_ms=latency_ms)

    full_cred = float(predict_credible_prob(text))
    target_credible = full_cred >= 0.5
    target_full = full_cred if target_credible else (1.0 - full_cred)
    empty_cred = float(predict_credible_prob(""))
    target_empty = empty_cred if target_credible else (1.0 - empty_cred)

    # Select tokens pushing toward the predicted class first
    directional = sorted(
        highlights,
        key=lambda h: h.weight if target_credible else -h.weight,
        reverse=True,
    )
    ordered_indices: list[int] = []
    for h in directional:
        for idx, (_, start, end) in enumerate(spans):
            if start == h.start and end == h.end and idx not in ordered_indices:
                ordered_indices.append(idx)

    if not ordered_indices:
        ordered_indices = list(range(min(steps, len(spans))))

    n_steps = min(steps, len(ordered_indices))
    del_scores: list[float] = []
    ins_scores: list[float] = []

    for k in range(1, n_steps + 1):
        drop_set = set(ordered_indices[:k])
        del_text = " ".join(tok for idx, (tok, _, _) in enumerate(spans) if idx not in drop_set)
        ins_text = " ".join(tok for idx, (tok, _, _) in enumerate(spans) if idx in drop_set)

        p_del = float(predict_credible_prob(del_text))
        p_ins = float(predict_credible_prob(ins_text))
        del_scores.append(p_del if target_credible else (1.0 - p_del))
        ins_scores.append(p_ins if target_credible else (1.0 - p_ins))

    deletion_drop = round(target_full - (sum(del_scores) / len(del_scores)), 4)
    insertion_gain = round((sum(ins_scores) / len(ins_scores)) - target_empty, 4)
    return FaithfulnessResult(
        deletion_drop=deletion_drop,
        insertion_gain=insertion_gain,
        latency_ms=round(latency_ms, 3),
    )


def compare_shap_vs_lime(
    texts: list[str],
    predict_credible_prob: Callable[[str], float],
) -> dict[str, dict[str, float]]:
    """Benchmark SHAP occlusion vs LIME surrogate across a batch of texts."""
    metrics: dict[str, list[FaithfulnessResult]] = {"shap": [], "lime": []}
    for text in texts:
        t0 = time.perf_counter_ns()
        shap_hl = explain_text_shap(text, predict_credible_prob)
        shap_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
        metrics["shap"].append(
            evaluate_deletion_insertion(
                text,
                predict_credible_prob,
                shap_hl,
                latency_ms=shap_ms,
            )
        )

        t1 = time.perf_counter_ns()
        lime_hl = explain_text_lime(text, predict_credible_prob)
        lime_ms = (time.perf_counter_ns() - t1) / 1_000_000.0
        metrics["lime"].append(
            evaluate_deletion_insertion(
                text,
                predict_credible_prob,
                lime_hl,
                latency_ms=lime_ms,
            )
        )

    summary: dict[str, dict[str, float]] = {}
    for method, items in metrics.items():
        n = max(1, len(items))
        summary[method] = {
            "support": float(len(items)),
            "mean_deletion_drop": round(sum(x.deletion_drop for x in items) / n, 4),
            "mean_insertion_gain": round(sum(x.insertion_gain for x in items) / n, 4),
            "mean_latency_ms": round(sum(x.latency_ms for x in items) / n, 3),
        }
    return summary


def main() -> None:
    """CLI entrypoint to evaluate SHAP vs LIME on sample fixture data."""
    parser = argparse.ArgumentParser(description="Evaluate SHAP vs LIME explanation faithfulness")
    parser.add_argument("--data", type=Path, default=Path("tests/fixtures/text_50_sample.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("docs/results/explain_fidelity.json"))
    args = parser.parse_args()

    records = load_pramaan_jsonl(args.data)
    baseline = TfidfLogisticBaseline(seed=42)
    baseline.fit(records)

    def _predict_credible(txt: str) -> float:
        if not txt.strip():
            return 0.5
        probs = baseline.pipeline.predict_proba([txt])[0]
        return float(probs[0])

    sample_texts = [r.text for r in records[:10]]
    summary: dict[str, Any] = compare_shap_vs_lime(sample_texts, _predict_credible)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
