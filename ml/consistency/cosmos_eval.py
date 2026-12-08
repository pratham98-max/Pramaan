"""Evaluate mCLIP image-text consistency on COSMOS or regional out-of-context pairs."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from sklearn.metrics import f1_score, roc_auc_score

from ml.consistency.clip_score import MClipScorer, SentenceTransformerMClipBackend


@dataclass(frozen=True)
class ConsistencyRecord:
    """Pair record where label=1 means out-of-context mismatch and 0 means consistent."""

    caption: str
    image_path: Path
    label: int
    lang: str = "en"


def load_consistency_jsonl(path: Path) -> list[ConsistencyRecord]:
    """Load caption-image consistency records from a JSONL file."""
    records: list[ConsistencyRecord] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if not stripped:
                continue
            row = json.loads(stripped)
            records.append(
                ConsistencyRecord(
                    caption=str(row["text"] if "text" in row else row["caption"]),
                    image_path=Path(row["image_path"]),
                    label=int(row["label"]),
                    lang=str(row.get("lang", "en")),
                )
            )
    return records


def evaluate_consistency_scores(
    similarities: list[float],
    labels: list[int],
) -> dict[str, Any]:
    """Compute ROC-AUC and best F1 threshold using (1 - cosine_similarity) as OOC risk.

    Args:
        similarities: Cosine similarities in [-1, 1] (lower = more likely out-of-context).
        labels: Ground-truth binary labels (0=consistent, 1=out-of-context).

    Returns:
        Dictionary with support, roc_auc, best_threshold, and best_f1.
    """
    if not similarities or len(similarities) != len(labels):
        raise ValueError("similarities and labels must be non-empty and equal length.")

    ooc_scores = np.asarray([1.0 - s for s in similarities], dtype=np.float64)
    y_true = np.asarray(labels, dtype=np.int64)
    auc = float(roc_auc_score(y_true, ooc_scores)) if len(set(labels)) == 2 else 0.5

    best_f1 = 0.0
    best_thresh = 0.2
    for sim_thresh in np.linspace(-0.1, 0.6, 36):
        preds = (np.asarray(similarities) < sim_thresh).astype(np.int64)
        score = float(f1_score(y_true, preds, zero_division=0))
        if score >= best_f1:
            best_f1 = score
            best_thresh = float(sim_thresh)

    return {
        "support": len(labels),
        "roc_auc": round(auc, 4),
        "best_sim_threshold": round(best_thresh, 4),
        "best_f1": round(best_f1, 4),
    }


def evaluate_cosmos(
    records: list[ConsistencyRecord],
    scorer: MClipScorer,
) -> dict[str, Any]:
    """Score all ConsistencyRecords with MClipScorer and return AUC/threshold metrics."""
    texts = [r.caption for r in records]
    images = [Image.open(r.image_path).convert("RGB") for r in records]
    try:
        sims = scorer.score_batch(texts, images)
    finally:
        for img in images:
            img.close()
    return evaluate_consistency_scores(sims, [r.label for r in records])


def main() -> None:
    """CLI entrypoint for COSMOS / regional consistency evaluation."""
    parser = argparse.ArgumentParser(description="Evaluate mCLIP consistency on JSONL pairs")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("docs/results/cosmos_eval.json"))
    args = parser.parse_args()

    records = load_consistency_jsonl(args.data)
    scorer = MClipScorer(SentenceTransformerMClipBackend())
    metrics = evaluate_cosmos(records, scorer)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
