"""Unit tests for Phase 2 text branch: loaders, baseline, metrics, calibration, and eval."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from ml.common.calibration import TemperatureScaler, compute_ece
from ml.common.metrics import compute_binary_metrics, compute_per_language_metrics
from ml.common.seed import set_seed
from ml.text.baseline import TfidfLogisticBaseline
from ml.text.dataset import (
    compute_class_weights,
    load_hinfakenews,
    load_ieee_indic,
    load_pramaan_jsonl,
    load_unified_datasets,
    load_xfact,
)
from ml.text.eval import evaluate_baseline_split, render_markdown_table
from ml.text.train import TrainConfig, run_baseline_experiment

FIXTURE_50 = Path(__file__).resolve().parents[1] / "fixtures" / "text_50_sample.jsonl"


def test_set_seed_deterministic() -> None:
    set_seed(123)
    a = float(np.random.rand())
    set_seed(123)
    b = float(np.random.rand())
    assert a == b


def test_metrics_and_calibration_ece() -> None:
    y_true = [0, 0, 1, 1, 1]
    y_pred = [0, 1, 1, 1, 0]
    m = compute_binary_metrics(y_true, y_pred)
    assert m.support == 5
    assert m.fake_recall == 0.6667
    assert m.confusion_matrix == [[1, 1], [1, 2]]

    by_lang = compute_per_language_metrics(y_true, y_pred, ["en", "en", "hi", "hi", "mr"])
    assert set(by_lang.keys()) == {"overall", "en", "hi", "mr"}

    logits = np.array([[2.0, -2.0], [1.5, -1.5], [-2.5, 2.5], [-1.8, 1.8], [0.2, -0.2]])
    scaler = TemperatureScaler()
    temp = scaler.fit(logits, y_true)
    assert 0.1 <= temp <= 10.0
    cal_probs = scaler.predict_proba(logits)[:, 1]
    ece = compute_ece(cal_probs, y_true, n_bins=5)
    assert 0.0 <= ece <= 1.0


def test_dataset_loaders_and_class_weights(tmp_path: Path) -> None:
    hin_csv = tmp_path / "hin.csv"
    hin_csv.write_text(
        "text,label\nयह खबर झूठी है,fake\nआधिकारिक सूचना जारी हुई,real\n",
        encoding="utf-8",
    )

    indic_csv = tmp_path / "indic.csv"
    indic_csv.write_text(
        "statement,class,language\nपुणे बातमी खोटी,misleading,mr\n",
        encoding="utf-8",
    )

    xfact_tsv = tmp_path / "xfact.tsv"
    xfact_tsv.write_text(
        "claim\tlabel\tlanguage\n"
        "Claim one\tfalse\thi\n"
        "Claim two\tunverifiable\thi\n"
        "Claim three\ttrue\ten\n",
        encoding="utf-8",
    )

    hin = load_hinfakenews(hin_csv)
    indic = load_ieee_indic(indic_csv)
    xfact = load_xfact(xfact_tsv)
    assert len(hin) == 2 and hin[0].label == 1 and hin[1].label == 0
    assert len(indic) == 1 and indic[0].lang == "mr" and indic[0].label == 1
    assert len(xfact) == 2  # unverifiable excluded

    combined = load_unified_datasets(
        [("hinfakenews", hin_csv), ("ieee_indic", indic_csv), ("xfact", xfact_tsv)]
    )
    assert len(combined) == 5
    w0, w1 = compute_class_weights(combined)
    assert w0 > 0 and w1 > 0


def test_50_row_baseline_and_eval_pipeline(tmp_path: Path) -> None:
    records = load_pramaan_jsonl(FIXTURE_50)
    assert len(records) == 50

    train_split = [r for idx, r in enumerate(records) if idx % 5 != 0]
    val_split = [r for idx, r in enumerate(records) if idx % 5 == 0]
    assert len(train_split) == 40
    assert len(val_split) == 10

    baseline = TfidfLogisticBaseline(seed=42)
    baseline.fit(train_split)
    res = baseline.evaluate(val_split, calibrate=True)
    assert set(res.metrics_by_lang.keys()) == {"overall", "bn", "en", "hi", "mr", "ta"}
    assert 0.0 <= res.ece_calibrated <= 1.0

    cfg_path = Path("ml/text/configs/text_hi.yaml")
    cfg = TrainConfig.from_yaml(cfg_path)
    payload = run_baseline_experiment(cfg, train_split, val_split)
    assert payload["model"] == "tfidf-lr"

    eval_out = evaluate_baseline_split(train_split, val_split)
    json_path = tmp_path / "text_sample_res.json"
    import json

    json_path.write_text(json.dumps(eval_out), encoding="utf-8")
    md = render_markdown_table([json_path])
    assert "| tfidf-lr | overall |" in md
