"""Train the ViT tampering model on prepared CASIA v2 and measure it honestly.

Reports, on the held-out test split: the ViT and the ELA+EXIF baseline, tampered recall by the
image's original format (TIFF or JPEG, since format was a shortcut before re-encoding), and the
ViT again after re-saving the test images at JPEG quality 75 (as social media recompresses).

Run after `python -m ml.image.prepare_casia`:
    python -m ml.image.train_casia              # add --eval-only to re-measure a trained model
Writes models/image_vit/ and docs/results/image_casia.{json,md}.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import time
from pathlib import Path
from typing import Any

from ml.common.metrics import compute_binary_metrics
from ml.image.prepare_casia import PARQUET
from ml.image.vit_train import (
    ImageSample,
    extract_tabular_image_features,
    load_image_folder_dataset,
    train_ela_baseline,
    train_vit_classifier,
)

DATA = Path("data/interim/casia")
BASE_MODEL = "models/pretrained/vit-base-patch16-224"
VIT_FLAG_THRESHOLD = 0.60  # what the app used until TruFor replaced this model


def predict_tampered_prob(
    model_dir: Path, paths: list[Path], jpeg_quality: int | None = None, batch: int = 64
) -> list[float]:
    """P(tampered) per image; optionally re-save each image as JPEG at `jpeg_quality` first."""
    import torch
    from PIL import Image
    from transformers import AutoImageProcessor, ViTForImageClassification

    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = AutoImageProcessor.from_pretrained(str(model_dir))
    model = ViTForImageClassification.from_pretrained(str(model_dir)).to(device).eval()
    out: list[float] = []
    for start in range(0, len(paths), batch):
        images = []
        for path in paths[start : start + batch]:
            with Image.open(path) as img:
                rgb = img.convert("RGB")
            if jpeg_quality is not None:
                buf = io.BytesIO()
                rgb.save(buf, "JPEG", quality=jpeg_quality)
                rgb = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
            images.append(rgb)
        inputs = processor(images=images, return_tensors="pt").to(device)
        with torch.no_grad():
            probs = torch.softmax(model(**inputs).logits, dim=-1)[:, 1]
        out += [float(p) for p in probs.cpu()]
    return out


def summarise(
    samples: list[ImageSample],
    probs: list[float],
    formats: dict[str, str],
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Metrics at `threshold`, plus tampered recall split by original file format."""
    y_true = [s.label for s in samples]
    y_pred = [int(p >= threshold) for p in probs]
    result: dict[str, Any] = compute_binary_metrics(y_true, y_pred).to_dict()
    by_format: dict[str, list[int]] = {}
    for s, pred in zip(samples, y_pred, strict=True):
        if s.label == 1:
            by_format.setdefault(formats.get(s.path.stem, "unknown"), []).append(pred)
    result["tampered_recall_by_original_format"] = {
        fmt: {"support": len(p), "recall": round(sum(p) / len(p), 4)}
        for fmt, p in sorted(by_format.items())
    }
    authentic = [pred for s, pred in zip(samples, y_pred, strict=True) if s.label == 0]
    result["authentic_flagged_rate"] = round(sum(authentic) / max(1, len(authentic)), 4)
    return result


def _total_images() -> int:
    """Images in the CASIA copy, counted before any were left out of the splits."""
    import pyarrow.parquet as pq

    return int(pq.ParquetFile(PARQUET).metadata.num_rows)


def render(results: dict[str, Any]) -> str:
    """The Markdown table for docs/results/image_casia.md."""

    def row(name: str, m: dict[str, Any]) -> str:
        fmt = m["tampered_recall_by_original_format"]
        tif, jpg = fmt.get("TIFF", {}).get("recall", "-"), fmt.get("JPEG", {}).get("recall", "-")
        return (
            f"| {name} | {m['accuracy']:.3f} | {m['macro_f1']:.3f} | {m['fake_recall']:.3f} | "
            f"{tif} | {jpg} | {m['authentic_flagged_rate']:.3f} |"
        )

    c = results["counts"]
    return "\n".join(
        [
            "# Image tampering model on CASIA v2 (held-out test split)",
            "",
            f"Train {c['train']}, val {c['val']}, test {c['test']} images; split by source photo, "
            "every image re-saved as JPEG quality 90. Threshold 0.5 unless stated. "
            "Rebuild: `python -m ml.image.prepare_casia`, then `python -m ml.image.train_casia`.",
            "",
            "| Model | Accuracy | Macro-F1 | Tampered recall | from TIFF | from JPEG "
            "| Real images flagged |",
            "|---|---|---|---|---|---|---|",
            row("ViT (fine-tuned)", results["vit"]),
            row(
                f"ViT at {results['app_threshold']:.2f} (used by the app until TruFor)",
                results["vit_app"],
            ),
            row("ViT, test re-saved at JPEG 75", results["vit_jpeg75"]),
            row("ELA + EXIF baseline", results["ela_baseline"]),
            "",
            "- Only CASIA v2 is tested. CASIA v1, Columbia and COVER were not available, so how",
            "  this transfers to other images, and to real social-media photos, is not measured.",
            "- Tampered TIFF originals were compressed once, real images twice, so a gap between",
            "  the TIFF and JPEG columns would point to a compression cue rather than tampering.",
            "  With few tampered images from JPEG, this test cannot settle it either way.",
            f"- {c['left_out']} tampered images were left out because their two source photos fell",
            "  into different splits.",
            "",
        ]
    )


def main() -> None:
    """Train, evaluate and write the results."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--out-dir", type=Path, default=Path("models/image_vit"))
    parser.add_argument("--eval-only", action="store_true", help="measure the existing model")
    args = parser.parse_args()

    splits = {
        part: load_image_folder_dataset(DATA / part, part) for part in ("train", "val", "test")
    }
    with (DATA / "manifest.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    formats = {Path(r["name"]).stem: r["original_format"] for r in rows}

    results_path = Path("docs/results/image_casia.json")
    if args.eval_only:
        vit_seconds = json.loads(results_path.read_text(encoding="utf-8"))["vit_train_seconds"]
    else:
        started = time.perf_counter()
        train_vit_classifier(
            splits["train"],
            splits["val"],
            args.out_dir,
            model_name=BASE_MODEL,
            epochs=args.epochs,
            batch_size=args.batch_size,
        )
        vit_seconds = time.perf_counter() - started
    test = splits["test"]
    paths = [s.path for s in test]
    vit_probs = predict_tampered_prob(args.out_dir, paths)
    results: dict[str, Any] = {
        "counts": {
            **{part: len(s) for part, s in splits.items()},
            "left_out": _total_images() - sum(len(s) for s in splits.values()),
        },
        "vit_train_seconds": round(vit_seconds, 1),
        "app_threshold": VIT_FLAG_THRESHOLD,
        "vit": summarise(test, vit_probs, formats),
        "vit_app": summarise(test, vit_probs, formats, VIT_FLAG_THRESHOLD),
        "vit_jpeg75": summarise(test, predict_tampered_prob(args.out_dir, paths, 75), formats),
    }
    ela = train_ela_baseline(splits["train"])
    ela_probs = ela.predict_proba([extract_tabular_image_features(p) for p in paths])[:, 1]
    results["ela_baseline"] = summarise(test, [float(p) for p in ela_probs], formats)

    results_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    Path("docs/results/image_casia.md").write_text(render(results), encoding="utf-8")
    print(render(results))


if __name__ == "__main__":
    main()
