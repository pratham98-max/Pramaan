"""Unified evaluation runner (`make eval`) generating JSON metrics and summary tables."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
import time
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from apps.api.main import create_app  # noqa: E402
from ml.explain.eval_explanations import compare_shap_vs_lime  # noqa: E402
from ml.fusion.ablations import render_ablation_markdown, run_ablation_suite  # noqa: E402
from ml.fusion.build_features import FusionSample, build_and_cache_features  # noqa: E402
from ml.image.eval_crossdataset import (  # noqa: E402
    render_crossdataset_markdown,
    run_crossdataset_ela_eval,
)
from ml.text.baseline import TfidfLogisticBaseline  # noqa: E402
from ml.text.dataset import load_pramaan_jsonl  # noqa: E402
from ml.text.eval import evaluate_baseline_split, render_markdown_table  # noqa: E402
from retrieval.build_corpus import CorpusDoc  # noqa: E402
from retrieval.build_index import VectorIndex  # noqa: E402
from retrieval.embed import HashingDenseEmbedder  # noqa: E402
from retrieval.eval_retrieval import RetrievalQuery, evaluate_retrieval  # noqa: E402


class _EvalFusionStubEncoders:
    """Deterministic stub encoders for CPU fusion smoke-ablation verification."""

    def encode_texts(self, texts: list[str]) -> NDArray[np.float32]:
        return np.asarray(
            [[1.0 if "fake" in t.lower() else -1.0, 0.2, -0.1, 0.05] for t in texts],
            dtype=np.float32,
        )

    def encode_images(self, image_paths: list[Path | None]) -> NDArray[np.float32]:
        return np.asarray(
            [
                [1.0 if (p is not None and "stale" in p.name) else -1.0, -0.2, 0.1, 0.0]
                for p in image_paths
            ],
            dtype=np.float32,
        )

    def compute_clip_sims(
        self,
        texts: list[str],
        image_paths: list[Path | None],
    ) -> NDArray[np.float32]:
        return np.asarray(
            [
                [0.05 if ("fake" in t.lower() or (p and "stale" in p.name)) else 0.35]
                for t, p in zip(texts, image_paths, strict=True)
            ],
            dtype=np.float32,
        )


def _make_sample_jpeg(tampered: bool) -> bytes:
    img = Image.new("RGB", (64, 64), color=(50, 90, 140))
    draw = ImageDraw.Draw(img)
    for y in range(0, 64, 8):
        draw.rectangle([0, y, 64, y + 2], fill=(120, 160, 200))
    if tampered:
        draw.rectangle([16, 16, 48, 48], fill=(245, 245, 245))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


async def _measure_api_latency(runs: int = 5) -> dict[str, dict[str, float]]:
    app = create_app()
    sample_img = _make_sample_jpeg(tampered=False)
    text_latencies: list[float] = []
    mm_latencies: list[float] = []

    async with app.router.lifespan_context(app):
        app.state.db_session_factory = None
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            for idx in range(runs):
                t0 = time.perf_counter_ns()
                await client.post(
                    "/v1/verify",
                    data={"text": f"Official metro notice {idx} confirmed timetable."},
                )
                text_latencies.append((time.perf_counter_ns() - t0) / 1_000_000.0)

                t1 = time.perf_counter_ns()
                await client.post(
                    "/v1/verify",
                    data={"text": f"Official civic bulletin {idx} published today."},
                    files={"image": ("img.jpg", sample_img, "image/jpeg")},
                )
                mm_latencies.append((time.perf_counter_ns() - t1) / 1_000_000.0)

    def _stats(vals: list[float]) -> dict[str, float]:
        arr = np.asarray(vals, dtype=np.float64)
        return {
            "runs": float(len(vals)),
            "p50_ms": round(float(np.percentile(arr, 50)), 2),
            "p95_ms": round(float(np.percentile(arr, 95)), 2),
        }

    return {"text_only": _stats(text_latencies), "text_and_image": _stats(mm_latencies)}


def _run_text_and_explain_eval(
    out_dir: Path, fixture_path: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    records = load_pramaan_jsonl(fixture_path)
    train_split = [r for i, r in enumerate(records) if i % 5 != 0]
    test_split = [r for i, r in enumerate(records) if i % 5 == 0]

    text_res = evaluate_baseline_split(train_split, test_split, seed=42)
    text_json = out_dir / "text_baseline_sample.json"
    text_json.write_text(json.dumps(text_res, indent=2), encoding="utf-8")
    (out_dir / "text_summary.md").write_text(render_markdown_table([text_json]), encoding="utf-8")

    baseline = TfidfLogisticBaseline(seed=42)
    baseline.fit(records)

    def _predict_credible(txt: str) -> float:
        if not txt.strip():
            return 0.5
        return float(baseline.pipeline.predict_proba([txt])[0][0])

    explain_res = compare_shap_vs_lime([r.text for r in records[:10]], _predict_credible)
    (out_dir / "explain_fidelity.json").write_text(
        json.dumps(explain_res, indent=2),
        encoding="utf-8",
    )
    return text_res, explain_res


def _run_image_eval(out_dir: Path, tmp_root: Path) -> list[dict[str, Any]]:
    for split in ("casia_v2_sample", "casia_v1_sample"):
        for cls_name, tampered in (("authentic", False), ("tampered", True)):
            d = tmp_root / split / cls_name
            d.mkdir(parents=True, exist_ok=True)
            for idx in range(4):
                (d / f"img_{idx}.jpg").write_bytes(_make_sample_jpeg(tampered=tampered))

    rows = run_crossdataset_ela_eval(
        tmp_root / "casia_v2_sample",
        {"casia_v1_sample": tmp_root / "casia_v1_sample"},
        seed=42,
    )
    (out_dir / "image_crossdataset_sample.json").write_text(
        json.dumps(rows, indent=2),
        encoding="utf-8",
    )
    (out_dir / "image_crossdataset_sample.md").write_text(
        render_crossdataset_markdown("casia_v2_sample", rows),
        encoding="utf-8",
    )
    return rows


def _run_fusion_eval(out_dir: Path) -> list[dict[str, Any]]:
    def _samples(n: int) -> list[FusionSample]:
        langs = ["mr", "hi", "ta", "bn", "en"]
        out: list[FusionSample] = []
        for idx in range(n):
            fake = idx % 2 == 1
            out.append(
                FusionSample(
                    id=f"f-{idx}",
                    text=f"fake claim {idx}" if fake else f"official notice {idx}",
                    image_path=Path(f"stale_{idx}.jpg" if fake else f"clean_{idx}.jpg"),
                    lang=langs[idx % len(langs)],
                    label=1 if fake else 0,
                    meta_feats=[1.0, 0.8, 0.0, 0.0] if fake else [0.0, 0.1, 1.0, 1.0],
                    evidence_feats=[0.1, 0.9, 0.0, 0.2] if fake else [0.9, 0.0, 0.8, 0.9],
                )
            )
        return out

    enc = _EvalFusionStubEncoders()
    train_b = build_and_cache_features(_samples(24), enc)
    val_b = build_and_cache_features(_samples(12), enc)
    rows = run_ablation_suite(train_b, val_b, backend="sklearn", seed=42)
    (out_dir / "fusion_ablation_sample.json").write_text(
        json.dumps(rows, indent=2),
        encoding="utf-8",
    )
    (out_dir / "fusion_ablation_sample.md").write_text(
        render_ablation_markdown(rows),
        encoding="utf-8",
    )
    return rows


def _run_retrieval_eval(out_dir: Path) -> dict[str, Any]:
    docs = [
        CorpusDoc(
            doc_id="d1",
            source="BOOM Live",
            url="https://www.boomlive.in/fact-check/pune-flood",
            lang="mr",
            title="Old flood photo shared as Pune",
            text="पुणे येथे जुना पूर फोटो व्हायरल झाला आहे.",
            published_at="2024-07-18",
            label="False",
        ),
        CorpusDoc(
            doc_id="d2",
            source="The Hindu",
            url="https://www.thehindu.com/news/metro",
            lang="en",
            title="Metro timetable confirmed",
            text="Official metro authority confirmed Sunday commuter timetable.",
            published_at="2026-11-28",
            label="confirmed",
        ),
    ]
    embedder = HashingDenseEmbedder()
    embs = embedder.encode([f"{d.title}. {d.text}" for d in docs])
    idx = VectorIndex(embs, docs)
    queries = [
        RetrievalQuery("q1", "पुणे जुना पूर फोटो", {"d1"}, "mr"),
        RetrievalQuery("q2", "Sunday metro commuter timetable", {"d2"}, "en"),
    ]
    res = evaluate_retrieval(queries, idx, embedder)
    (out_dir / "retrieval_sample.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res


def run_eval_suite(
    out_dir: Path = Path("docs/results"),
    fixture_path: Path = Path("tests/fixtures/text_50_sample.jsonl"),
) -> dict[str, Any]:
    """Run all reproducible CPU/fixture evaluations and write consolidated summary."""
    out_dir.mkdir(parents=True, exist_ok=True)
    text_res, explain_res = _run_text_and_explain_eval(out_dir, fixture_path)
    with tempfile.TemporaryDirectory() as tmp:
        image_rows = _run_image_eval(out_dir, Path(tmp))
    fusion_rows = _run_fusion_eval(out_dir)
    retrieval_res = _run_retrieval_eval(out_dir)
    latency_res = asyncio.run(_measure_api_latency(runs=5))
    (out_dir / "latency_sample.json").write_text(
        json.dumps(latency_res, indent=2),
        encoding="utf-8",
    )

    overall_text = text_res["metrics_by_lang"]["overall"]
    full_fusion = next(r for r in fusion_rows if r["mode"] == "full_with_evidence")
    summary_md = "\n".join(
        [
            "# Pramaan Evaluation Summary (CPU / Smoke Fixtures)",
            "",
            "> Note: Metrics below were computed on local smoke fixtures and CPU baselines. ",
            "> Full GPU Colab runs and the n >= 15 user study remain `TBD` until executed.",
            "",
            "| Area | Scope | Key Result |",
            "|---|---|---|",
            (
                f"| Text baseline (`tfidf-lr`) | `text_50_sample.jsonl` (10 test rows) | "
                f"Macro-F1 `{overall_text['macro_f1']:.4f}`, "
                f"Fake Recall `{overall_text['fake_recall']:.4f}`, "
                f"Cal ECE `{text_res['ece_calibrated']}` |"
            ),
            (
                f"| Image ELA baseline | Synthetic CASIA-style sample (8 test imgs) | "
                f"Acc `{image_rows[0]['accuracy']:.4f}`, "
                f"Macro-F1 `{image_rows[0]['macro_f1']:.4f}` |"
            ),
            (
                f"| Fusion (`sklearn_mlp` full) | Synthetic 12-row multimodal sample | "
                f"Macro-F1 `{full_fusion['macro_f1']:.4f}`, "
                f"ΔF1 `{full_fusion['delta_vs_best_single_f1']:+.4f}` |"
            ),
            (
                f"| Retrieval (`{retrieval_res['backend']}`) | 2-query smoke corpus | "
                f"Recall@1 `{retrieval_res['recall@1']:.4f}`, "
                f"Recall@5 `{retrieval_res['recall@5']:.4f}` |"
            ),
            (
                f"| Explainability (SHAP vs LIME) | 10 sample texts | "
                f"SHAP drop `{explain_res['shap']['mean_deletion_drop']}` "
                f"({explain_res['shap']['mean_latency_ms']} ms) vs "
                f"LIME `{explain_res['lime']['mean_deletion_drop']}` "
                f"({explain_res['lime']['mean_latency_ms']} ms) |"
            ),
            (
                f"| API Latency (ASGI CPU) | 5 runs/mode | "
                f"Text p50 `{latency_res['text_only']['p50_ms']} ms` "
                f"(p95 `{latency_res['text_only']['p95_ms']} ms`); "
                f"Text+Img p50 `{latency_res['text_and_image']['p50_ms']} ms` "
                f"(p95 `{latency_res['text_and_image']['p95_ms']} ms`) |"
            ),
            "| Full Colab XLM-R / ViT / MM-LLM / User Study | Held-out benchmarks | `TBD` |",
            "",
        ]
    )
    (out_dir / "eval_summary.md").write_text(summary_md, encoding="utf-8")
    return {
        "text": text_res,
        "image": image_rows,
        "fusion": fusion_rows,
        "retrieval": retrieval_res,
        "explain": explain_res,
        "latency": latency_res,
    }


def main() -> None:
    """CLI entrypoint for `make eval`."""
    parser = argparse.ArgumentParser(description="Run Pramaan evaluation suite")
    parser.add_argument("--out-dir", type=Path, default=Path("docs/results"))
    parser.add_argument(
        "--text-fixture",
        type=Path,
        default=Path("tests/fixtures/text_50_sample.jsonl"),
    )
    args = parser.parse_args()

    run_eval_suite(out_dir=args.out_dir, fixture_path=args.text_fixture)
    print(f"Generated evaluation tables and JSON artifacts in {args.out_dir}")


if __name__ == "__main__":
    main()
