"""CASIA report: the app's row is measured at the app's own threshold."""

from __future__ import annotations

from pathlib import Path

from ml.image.train_casia import VIT_FLAG_THRESHOLD, render, summarise
from ml.image.vit_train import ImageSample

SAMPLES = [
    ImageSample(Path("Tp_a.jpg"), 1, "casia"),
    ImageSample(Path("Tp_b.jpg"), 1, "casia"),
    ImageSample(Path("Au_c.jpg"), 0, "casia"),
    ImageSample(Path("Au_d.jpg"), 0, "casia"),
]
PROBS = [0.55, 0.90, 0.55, 0.10]  # 0.55 flags at 0.5 but not at the app's 0.60
FORMATS = {"Tp_a": "TIFF", "Tp_b": "JPEG"}


def test_the_app_threshold_changes_what_is_flagged() -> None:
    assert 0.5 < 0.55 < VIT_FLAG_THRESHOLD
    default = summarise(SAMPLES, PROBS, FORMATS)
    app = summarise(SAMPLES, PROBS, FORMATS, VIT_FLAG_THRESHOLD)
    assert (default["fake_recall"], default["authentic_flagged_rate"]) == (1.0, 0.5)
    assert (app["fake_recall"], app["authentic_flagged_rate"]) == (0.5, 0.0)
    assert app["tampered_recall_by_original_format"]["TIFF"]["recall"] == 0.0


def test_the_report_row_for_the_app_uses_the_app_metrics() -> None:
    default = summarise(SAMPLES, PROBS, FORMATS)
    app = summarise(SAMPLES, PROBS, FORMATS, VIT_FLAG_THRESHOLD)
    results = {
        "counts": {"train": 1, "val": 1, "test": 4, "left_out": 0},
        "app_threshold": VIT_FLAG_THRESHOLD,
        "vit": default,
        "vit_app": app,
        "vit_jpeg75": default,
        "ela_baseline": default,
    }
    app_row = next(line for line in render(results).splitlines() if "used by the app" in line)
    assert "| 0.500 |" in app_row and "| 0.000 |" in app_row  # recall 0.5, nothing real flagged
