"""ViT image manipulation trainer and CPU-friendly ELA+EXIF baseline."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.common.metrics import compute_binary_metrics
from ml.common.seed import set_seed
from ml.image.ela import compute_ela_features, extract_exif_metadata

IMAGE_EXTS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"})
CLASS_DIR_MAP = {
    "authentic": 0,
    "au": 0,
    "real": 0,
    "pristine": 0,
    "tampered": 1,
    "tp": 1,
    "forged": 1,
    "fake": 1,
}


@dataclass(frozen=True)
class ImageSample:
    """Single image forensics dataset sample (0=authentic, 1=tampered)."""

    path: Path
    label: int
    dataset: str


def load_image_folder_dataset(root_dir: Path, dataset_name: str = "casia") -> list[ImageSample]:
    """Load authentic/tampered image paths from a dataset directory."""
    if not root_dir.exists():
        raise FileNotFoundError(f"Dataset directory not found: {root_dir}")

    samples: list[ImageSample] = []
    for subdir in sorted(root_dir.iterdir()):
        if not subdir.is_dir():
            continue
        label = CLASS_DIR_MAP.get(subdir.name.lower())
        if label is None:
            continue
        for file_path in sorted(subdir.rglob("*")):
            if file_path.is_file() and file_path.suffix.lower() in IMAGE_EXTS:
                samples.append(ImageSample(path=file_path, label=label, dataset=dataset_name))
    return samples


def extract_tabular_image_features(image_path: Path) -> list[float]:
    """Extract ELA summary statistics and EXIF presence indicators for an image."""
    raw = image_path.read_bytes()
    ela = compute_ela_features(raw)
    exif = extract_exif_metadata(raw)
    has_editor = float(
        exif.software is not None
        and any(tool in exif.software.lower() for tool in ("photoshop", "gimp", "snapseed"))
    )
    return [
        ela["ela_mean"],
        ela["ela_std"],
        ela["ela_max"],
        ela["ela_p95"],
        float(exif.date_taken is not None),
        has_editor,
    ]


def train_ela_baseline(
    train_samples: list[ImageSample],
    seed: int = 42,
) -> Pipeline:
    """Train a StandardScaler + LogisticRegression baseline on ELA+EXIF features."""
    set_seed(seed)
    x_train = np.asarray(
        [extract_tabular_image_features(s.path) for s in train_samples],
        dtype=np.float64,
    )
    y_train = np.asarray([s.label for s in train_samples], dtype=np.int64)
    clf = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("lr", LogisticRegression(class_weight="balanced", max_iter=500, random_state=seed)),
        ]
    )
    clf.fit(x_train, y_train)
    return clf


def evaluate_ela_baseline(model: Pipeline, samples: list[ImageSample]) -> dict[str, Any]:
    """Evaluate ELA+EXIF baseline on a list of ImageSample items."""
    x_eval = np.asarray(
        [extract_tabular_image_features(s.path) for s in samples],
        dtype=np.float64,
    )
    y_true = [s.label for s in samples]
    y_pred = [int(p) for p in model.predict(x_eval).tolist()]
    metrics = compute_binary_metrics(y_true, y_pred).to_dict()
    metrics["dataset"] = samples[0].dataset if samples else "unknown"
    return metrics


def train_vit_classifier(
    train_samples: list[ImageSample],
    val_samples: list[ImageSample],
    output_dir: Path,
    model_name: str = "google/vit-base-patch16-224",
    epochs: int = 3,
    batch_size: int = 16,
    seed: int = 42,
    use_wandb: bool = False,
) -> dict[str, Any]:
    """Fine-tune ViT image manipulation classifier via HuggingFace Trainer (GPU/Colab)."""
    import torch
    from datasets import Dataset
    from PIL import Image
    from transformers import (
        AutoImageProcessor,
        Trainer,
        TrainingArguments,
        ViTForImageClassification,
    )

    set_seed(seed)
    processor = AutoImageProcessor.from_pretrained(model_name)

    def _transform(batch: dict[str, Any]) -> dict[str, Any]:
        imgs = [Image.open(p).convert("RGB") for p in batch["path"]]
        inputs = processor(imgs, return_tensors="pt")
        inputs["labels"] = batch["label"]
        return dict(inputs)

    train_ds = Dataset.from_dict(
        {"path": [str(s.path) for s in train_samples], "label": [s.label for s in train_samples]}
    ).with_transform(_transform)
    val_ds = Dataset.from_dict(
        {"path": [str(s.path) for s in val_samples], "label": [s.label for s in val_samples]}
    ).with_transform(_transform)

    model = ViTForImageClassification.from_pretrained(
        model_name,
        num_labels=2,
        ignore_mismatched_sizes=True,
    )
    args = TrainingArguments(
        output_dir=str(output_dir),
        per_device_train_batch_size=batch_size,
        per_device_eval_batch_size=batch_size,
        num_train_epochs=epochs,
        fp16=torch.cuda.is_available(),
        remove_unused_columns=False,
        eval_strategy="epoch",
        save_strategy="epoch",
        load_best_model_at_end=True,
        seed=seed,
        report_to=["wandb"] if use_wandb else [],
    )
    trainer = Trainer(model=model, args=args, train_dataset=train_ds, eval_dataset=val_ds)
    trainer.train()
    trainer.save_model(str(output_dir))
    processor.save_pretrained(str(output_dir))

    preds_out = trainer.predict(val_ds)
    y_pred = np.argmax(preds_out.predictions, axis=1).tolist()
    y_true = [s.label for s in val_samples]
    return compute_binary_metrics(y_true, y_pred).to_dict()


def main() -> None:
    """CLI entrypoint for training ELA baseline or ViT forensics classifier."""
    parser = argparse.ArgumentParser(description="Train Pramaan image forensics model")
    parser.add_argument("--train-dir", type=Path, required=True)
    parser.add_argument("--val-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=Path("models/image_vit"))
    parser.add_argument("--ela-only", action="store_true", help="Run CPU ELA+EXIF baseline only")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    train_samples = load_image_folder_dataset(args.train_dir, dataset_name="train")
    val_samples = load_image_folder_dataset(args.val_dir, dataset_name="val")

    if args.ela_only:
        clf = train_ela_baseline(train_samples, seed=args.seed)
        metrics = evaluate_ela_baseline(clf, val_samples)
    else:
        metrics = train_vit_classifier(train_samples, val_samples, args.out_dir, seed=args.seed)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
