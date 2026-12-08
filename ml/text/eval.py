"""Evaluate text models and render per-language comparison tables."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from ml.text.baseline import TfidfLogisticBaseline
from ml.text.dataset import TextRecord, load_pramaan_jsonl


def evaluate_baseline_split(
    train_records: list[TextRecord],
    test_records: list[TextRecord],
    seed: int = 42,
) -> dict[str, Any]:
    """Fit TF-IDF+LR on train_records and evaluate on held-out test_records."""
    model = TfidfLogisticBaseline(seed=seed)
    model.fit(train_records)
    res = model.evaluate(test_records, calibrate=True)
    return {
        "model": "tfidf-lr",
        "support": len(test_records),
        "temperature": res.temperature,
        "ece_uncalibrated": res.ece_uncalibrated,
        "ece_calibrated": res.ece_calibrated,
        "metrics_by_lang": res.metrics_by_lang,
    }


def render_markdown_table(result_files: list[Path]) -> str:
    """Render a Markdown summary table from docs/results/text_*.json files."""
    lines = [
        "# Text Branch Evaluation Summary",
        "",
        "| Model | Lang | Support | Macro-F1 | Fake Recall | ECE (Cal) |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for path in sorted(result_files):
        data = json.loads(path.read_text(encoding="utf-8"))
        model = str(data.get("model", "unknown"))
        by_lang = data.get("metrics_by_lang", {})
        ece_cal = data.get("ece_calibrated", "TBD")
        for lang_code, m in by_lang.items():
            lines.append(
                f"| {model} | {lang_code} | {m['support']} | {m['macro_f1']:.4f} | "
                f"{m['fake_recall']:.4f} | {ece_cal} |"
            )
    return "\n".join(lines) + "\n"


def main() -> None:
    """CLI entrypoint to evaluate TF-IDF baseline on sample/gold splits and write summary."""
    parser = argparse.ArgumentParser(description="Evaluate Pramaan text branch")
    parser.add_argument("--data", type=Path, default=Path("data/samples/text_sample.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("docs/results/text_baseline_sample.json"))
    parser.add_argument(
        "--summary-md",
        type=Path,
        default=Path("docs/results/text_summary.md"),
    )
    args = parser.parse_args()

    records = load_pramaan_jsonl(args.data)
    train_split = [r for idx, r in enumerate(records) if idx % 5 != 0]
    test_split = [r for idx, r in enumerate(records) if idx % 5 == 0]
    if not test_split:
        test_split = records

    result = evaluate_baseline_split(train_split, test_split)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")

    json_files = list(args.out.parent.glob("text_*.json"))
    args.summary_md.write_text(render_markdown_table(json_files), encoding="utf-8")
    print(f"Wrote evaluation JSON to {args.out} and table to {args.summary_md}")


if __name__ == "__main__":
    main()
