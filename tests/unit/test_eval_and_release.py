"""Unit tests for Phase 9 unified eval runner and extension release packager."""

from __future__ import annotations

import zipfile
from pathlib import Path

from scripts.package_extension import package_extension_dist
from scripts.run_eval_suite import run_eval_suite


def test_run_eval_suite_generates_all_reports(tmp_path: Path) -> None:
    out_dir = tmp_path / "results"
    summary = run_eval_suite(out_dir=out_dir)

    assert "text" in summary
    assert "image" in summary
    assert "fusion" in summary
    assert "retrieval" in summary
    assert "explain" in summary
    assert "latency" in summary

    expected_files = (
        "text_baseline_sample.json",
        "text_summary.md",
        "image_crossdataset_sample.json",
        "image_crossdataset_sample.md",
        "fusion_ablation_sample.json",
        "fusion_ablation_sample.md",
        "retrieval_sample.json",
        "explain_fidelity.json",
        "latency_sample.json",
        "eval_summary.md",
    )
    for fname in expected_files:
        assert (out_dir / fname).exists(), f"Missing {fname}"


def test_package_extension_dist_creates_valid_zip(tmp_path: Path) -> None:
    dist_dir = tmp_path / "dist"
    (dist_dir / "assets").mkdir(parents=True)
    (dist_dir / "manifest.json").write_text('{"manifest_version": 3}', encoding="utf-8")
    (dist_dir / "popup.html").write_text("<html></html>", encoding="utf-8")
    (dist_dir / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")

    out_zip = tmp_path / "release" / "pramaan.zip"
    package_extension_dist(dist_dir, out_zip)
    assert out_zip.exists()

    with zipfile.ZipFile(out_zip, "r") as zf:
        names = set(zf.namelist())
    assert {"manifest.json", "popup.html", "assets/app.js"} <= names
