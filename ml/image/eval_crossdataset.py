"""Cross-dataset evaluation for image forensics (e.g. CASIA v2 -> CASIA v1/Columbia/COVER)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from ml.image.vit_train import (
    evaluate_ela_baseline,
    load_image_folder_dataset,
    train_ela_baseline,
)


def render_crossdataset_markdown(
    train_name: str,
    rows: list[dict[str, Any]],
) -> str:
    """Format cross-dataset evaluation results as a Markdown table."""
    lines = [
        f"# Cross-Dataset Image Forensics Evaluation (Train: {train_name})",
        "",
        "| Test Dataset | Support | Accuracy | Macro-F1 | Tampered Recall |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['dataset']} | {row['support']} | {row['accuracy']:.4f} | "
            f"{row['macro_f1']:.4f} | {row['fake_recall']:.4f} |"
        )
    return "\n".join(lines) + "\n"


def run_crossdataset_ela_eval(
    train_dir: Path,
    test_dirs: dict[str, Path],
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Train ELA+EXIF baseline on `train_dir` and evaluate across multiple `test_dirs`."""
    train_samples = load_image_folder_dataset(train_dir, dataset_name=train_dir.name)
    model = train_ela_baseline(train_samples, seed=seed)
    results: list[dict[str, Any]] = []
    for name, path in test_dirs.items():
        test_samples = load_image_folder_dataset(path, dataset_name=name)
        results.append(evaluate_ela_baseline(model, test_samples))
    return results


def main() -> None:
    """CLI entrypoint for cross-dataset image forensics evaluation."""
    parser = argparse.ArgumentParser(description="Evaluate image forensics cross-dataset drop")
    parser.add_argument("--train-dir", type=Path, required=True)
    parser.add_argument("--test-dirs", nargs="+", type=Path, required=True)
    parser.add_argument(
        "--out-json", type=Path, default=Path("docs/results/image_crossdataset.json")
    )
    parser.add_argument("--out-md", type=Path, default=Path("docs/results/image_crossdataset.md"))
    args = parser.parse_args()

    test_map = {p.name: p for p in args.test_dirs}
    results = run_crossdataset_ela_eval(args.train_dir, test_map)
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(results, indent=2), encoding="utf-8")
    args.out_md.write_text(
        render_crossdataset_markdown(args.train_dir.name, results),
        encoding="utf-8",
    )
    print(f"Wrote cross-dataset report to {args.out_md}")


if __name__ == "__main__":
    main()
