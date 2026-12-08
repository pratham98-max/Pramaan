"""Branch ablation runner producing JSON and Markdown tables in docs/results/."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from ml.fusion.build_features import ALL_ABLATION_MODES, FeatureBundle
from ml.fusion.train_fusion import (
    FusionArch,
    FusionRunResult,
    train_pytorch_fusion,
    train_sklearn_fusion,
)


def run_ablation_suite(
    train_bundle: FeatureBundle,
    val_bundle: FeatureBundle,
    backend: str = "sklearn",
    arch: FusionArch = "early_mlp",
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Run all five modality ablations and compute gains over the best single branch."""
    runs: list[FusionRunResult] = []
    for mode in ALL_ABLATION_MODES:
        if backend == "pytorch":
            mode_arch: FusionArch = arch if mode == "full_with_evidence" else "early_mlp"
            res = train_pytorch_fusion(
                train_bundle,
                val_bundle,
                arch=mode_arch,
                mode=mode,
                seed=seed,
            )
        else:
            res = train_sklearn_fusion(train_bundle, val_bundle, mode=mode, seed=seed)
        runs.append(res)

    single_f1s = [
        r.metrics_by_lang["overall"]["macro_f1"]
        for r in runs
        if r.mode in {"text_only", "image_only"}
    ]
    best_single = max(single_f1s) if single_f1s else 0.0

    rows: list[dict[str, Any]] = []
    for r in runs:
        overall = r.metrics_by_lang["overall"]
        delta_f1 = round(float(overall["macro_f1"]) - best_single, 4)
        rows.append(
            {
                "mode": r.mode,
                "arch": r.arch,
                "support": overall["support"],
                "macro_f1": overall["macro_f1"],
                "fake_recall": overall["fake_recall"],
                "ece_calibrated": r.ece_calibrated,
                "delta_vs_best_single_f1": delta_f1,
                "fusion_hurts": r.mode not in {"text_only", "image_only"} and delta_f1 < 0.0,
            }
        )
    return rows


def render_ablation_markdown(rows: list[dict[str, Any]]) -> str:
    """Format ablation results into a transparent Markdown table (noting drops if any)."""
    header = (
        "| Variant | Arch | Support | Macro-F1 | Fake Recall | "
        "ECE (Cal) | Δ F1 vs Best Single | Note |"
    )
    lines = [
        "# Multimodal Fusion Ablation Results",
        "",
        header,
        "|---|---|---:|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        note = "Fusion drop (< best single)" if row["fusion_hurts"] else "OK"
        lines.append(
            f"| {row['mode']} | {row['arch']} | {row['support']} | {row['macro_f1']:.4f} | "
            f"{row['fake_recall']:.4f} | {row['ece_calibrated']:.5f} | "
            f"{row['delta_vs_best_single_f1']:+.4f} | {note} |"
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    """CLI entrypoint to run fusion ablations and write docs/results/fusion_ablation.md."""
    parser = argparse.ArgumentParser(description="Run Pramaan multimodal fusion ablations")
    parser.add_argument("--train-cache", type=Path, required=True)
    parser.add_argument("--val-cache", type=Path, required=True)
    parser.add_argument("--backend", choices=["sklearn", "pytorch"], default="sklearn")
    parser.add_argument(
        "--arch", choices=["early_mlp", "cross_attention"], default="cross_attention"
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-md", type=Path, default=Path("docs/results/fusion_ablation.md"))
    parser.add_argument("--out-json", type=Path, default=Path("docs/results/fusion_ablation.json"))
    args = parser.parse_args()

    train_b = FeatureBundle.load(args.train_cache)
    val_b = FeatureBundle.load(args.val_cache)
    rows = run_ablation_suite(train_b, val_b, backend=args.backend, arch=args.arch, seed=args.seed)

    args.out_md.parent.mkdir(parents=True, exist_ok=True)
    args.out_md.write_text(render_ablation_markdown(rows), encoding="utf-8")
    args.out_json.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"Wrote ablation table to {args.out_md}")


if __name__ == "__main__":
    main()
