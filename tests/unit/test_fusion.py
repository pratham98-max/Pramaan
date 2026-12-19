"""Unit tests for Phase 4 multimodal fusion: feature cache, calibration, and ablations."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from apps.api.branches.base import BranchResult
from apps.api.evidence.reverse_image import StaleImageResult
from apps.api.fusion.calibrate import score_to_band
from apps.api.fusion.early import combine_branch_results
from apps.api.llm.mm_verifier import MMVerifierOutput
from apps.api.schemas.verify import EvidenceItem
from ml.fusion.ablations import render_ablation_markdown, run_ablation_suite
from ml.fusion.build_features import (
    FeatureBundle,
    FusionSample,
    build_and_cache_features,
    slice_ablation_features,
)
from ml.fusion.train_fusion import (
    calibrate_prob_to_score,
    train_pytorch_fusion,
    train_sklearn_fusion,
)


class _StubFrozenEncoders:
    """Deterministic frozen-encoder stub producing 4D text/image embeddings."""

    def encode_texts(self, texts: list[str]) -> NDArray[np.float32]:
        rows = []
        for text in texts:
            is_fake = 1.0 if "fake" in text.lower() else -1.0
            rows.append([is_fake, 0.2 * is_fake, 0.1, -0.1])
        return np.asarray(rows, dtype=np.float32)

    def encode_images(self, image_paths: list[Path | None]) -> NDArray[np.float32]:
        rows = []
        for path in image_paths:
            tag = 1.0 if (path is not None and "stale" in path.name) else -1.0
            rows.append([tag, -0.3 * tag, 0.05, 0.05])
        return np.asarray(rows, dtype=np.float32)

    def compute_clip_sims(
        self,
        texts: list[str],
        image_paths: list[Path | None],
    ) -> NDArray[np.float32]:
        sims = []
        for text, path in zip(texts, image_paths, strict=True):
            mismatch = "fake" in text.lower() or (path is not None and "stale" in path.name)
            sims.append([0.05 if mismatch else 0.35])
        return np.asarray(sims, dtype=np.float32)


def _make_samples(n: int = 24) -> list[FusionSample]:
    samples: list[FusionSample] = []
    langs = ["mr", "hi", "ta", "bn", "en"]
    for idx in range(n):
        is_fake = idx % 2 == 1
        text = f"fake viral post {idx}" if is_fake else f"verified civic bulletin {idx}"
        img = Path(f"stale_{idx}.jpg" if is_fake else f"clean_{idx}.jpg")
        meta = [1.0, 0.8, 0.0, 0.0] if is_fake else [0.0, 0.1, 1.0, 1.0]
        ev = [0.1, 0.9, 0.0, 0.2] if is_fake else [0.9, 0.0, 0.8, 0.9]
        samples.append(
            FusionSample(
                id=f"s-{idx}",
                text=text,
                image_path=img,
                lang=langs[idx % len(langs)],
                label=1 if is_fake else 0,
                meta_feats=meta,
                evidence_feats=ev,
            )
        )
    return samples


def test_feature_cache_roundtrip_and_slicing(tmp_path: Path) -> None:
    samples = _make_samples(10)
    cache_path = tmp_path / "fusion_cache.npz"
    bundle = build_and_cache_features(samples, _StubFrozenEncoders(), cache_path=cache_path)

    loaded = FeatureBundle.load(cache_path)
    assert loaded.ids == bundle.ids
    assert loaded.langs == bundle.langs
    assert np.array_equal(loaded.labels, bundle.labels)

    assert slice_ablation_features(loaded, "text_only").shape == (10, 4)
    assert slice_ablation_features(loaded, "image_only").shape == (10, 4)
    assert slice_ablation_features(loaded, "text_image").shape == (10, 9)
    assert slice_ablation_features(loaded, "text_image_meta").shape == (10, 13)
    assert slice_ablation_features(loaded, "full_with_evidence").shape == (10, 17)


def test_score_calibration_and_evidence_gate() -> None:
    assert calibrate_prob_to_score(0.90) == (90, "credible")
    assert calibrate_prob_to_score(0.68) == (68, "likely_credible")
    assert calibrate_prob_to_score(0.50) == (50, "uncertain")
    assert calibrate_prob_to_score(0.24) == (24, "likely_false")
    assert calibrate_prob_to_score(0.10) == (10, "false")
    assert calibrate_prob_to_score(0.95, insufficient_evidence=True) == (59, "uncertain")

    assert score_to_band(0.84) == (84, "credible")
    assert score_to_band(0.92, insufficient_evidence=True) == (59, "uncertain")
    # Without a rating the number must not read as "misleading" either.
    assert score_to_band(0.29, insufficient_evidence=True) == (40, "uncertain")


def test_sklearn_fusion_and_ablation_runner() -> None:
    train_b = build_and_cache_features(_make_samples(24), _StubFrozenEncoders())
    val_b = build_and_cache_features(_make_samples(12), _StubFrozenEncoders())

    res = train_sklearn_fusion(train_b, val_b, mode="full_with_evidence", seed=42)
    assert res.metrics_by_lang["overall"]["macro_f1"] >= 0.80
    assert 0.0 <= res.ece_calibrated <= 1.0

    rows = run_ablation_suite(train_b, val_b, backend="sklearn", seed=42)
    assert [row["mode"] for row in rows] == [
        "text_only",
        "image_only",
        "text_image",
        "text_image_meta",
        "full_with_evidence",
    ]
    md = render_ablation_markdown(rows)
    assert "| full_with_evidence |" in md


def test_pytorch_fusion_when_torch_installed() -> None:
    pytest.importorskip("torch")
    train_b = build_and_cache_features(_make_samples(16), _StubFrozenEncoders())
    val_b = build_and_cache_features(_make_samples(8), _StubFrozenEncoders())

    early_res = train_pytorch_fusion(
        train_b,
        val_b,
        arch="early_mlp",
        mode="full_with_evidence",
        epochs=2,
        batch_size=8,
        seed=42,
    )
    cross_res = train_pytorch_fusion(
        train_b,
        val_b,
        arch="cross_attention",
        mode="full_with_evidence",
        epochs=2,
        batch_size=8,
        seed=42,
    )
    assert early_res.arch == "early_mlp"
    assert cross_res.arch == "cross_attention"


def test_early_fusion_neutral_no_evidence_and_mm_llm_support() -> None:
    empty_verdict = combine_branch_results(
        text_res=BranchResult(score=0.47, status="ok", summary="Neutral"),
        image_res=BranchResult(score=0.0, status="skipped", summary="No image"),
        consistency_res=BranchResult(score=0.0, status="skipped", summary="No image"),
        metadata_res=BranchResult(score=0.85, status="ok", summary="Allowlisted"),
        evidence=[],
        stale_result=StaleImageResult(
            stale_image_flag=False,
            reason_code=None,
            days_older=None,
            earliest_seen_date=None,
            earliest_match=None,
        ),
    )
    assert empty_verdict.retrieval_score == 0.5
    assert empty_verdict.insufficient_evidence is True
    assert empty_verdict.score >= 50

    ev = [
        EvidenceItem(
            title="The Hindu confirms satellite launch",
            url="https://www.thehindu.com/sci-tech/test",
            publisher="The Hindu",
            date="2026-12-01",
            stance="supports",
            similarity=0.8,
        )
    ]
    supported_verdict = combine_branch_results(
        text_res=BranchResult(score=0.47, status="ok", summary="Uncertain baseline"),
        image_res=BranchResult(score=0.0, status="skipped", summary="No image"),
        consistency_res=BranchResult(score=0.0, status="skipped", summary="No image"),
        metadata_res=BranchResult(score=0.85, status="ok", summary="Allowlisted"),
        evidence=ev,
        stale_result=StaleImageResult(
            stale_image_flag=False,
            reason_code=None,
            days_older=None,
            earliest_seen_date=None,
            earliest_match=None,
        ),
        mm_output=MMVerifierOutput(
            claim="Satellite launched",
            supported="supported",
            confidence=0.95,
            rationale="Confirmed by The Hindu.",
            cited_doc_ids=["ev-0"],
        ),
    )
    assert supported_verdict.band in {"likely_credible", "credible"}
    assert "MM_LLM_VERIFIED" in supported_verdict.reason_flags
    assert "TEXT_RISK" not in supported_verdict.reason_flags

    # A rating the AI found to be about another story reaches fusion as "related".
    allowlisted_cleared = combine_branch_results(
        text_res=BranchResult(score=0.41, status="ok", summary="Baseline"),
        image_res=BranchResult(score=0.0, status="skipped", summary="No image"),
        consistency_res=BranchResult(score=0.0, status="skipped", summary="No image"),
        metadata_res=BranchResult(
            score=0.85,
            status="ok",
            summary="Allowlisted",
            features={"allowlisted_source": True},
        ),
        evidence=[
            EvidenceItem(
                title="Unrelated Bihar video debunk",
                url="https://www.altnews.in/test",
                publisher="Alt News",
                date="2026-01-01",
                stance="related",
                similarity=0.55,
            )
        ],
        stale_result=StaleImageResult(
            stale_image_flag=False,
            reason_code=None,
            days_older=None,
            earliest_seen_date=None,
            earliest_match=None,
        ),
        mm_output=MMVerifierOutput(
            claim="Pune fort news",
            supported="insufficient",
            confidence=0.95,
            rationale="Snippet discusses Bihar and does not refute the Pune fort story.",
            cited_doc_ids=[],
        ),
    )
    assert allowlisted_cleared.band == "uncertain"
    assert allowlisted_cleared.score >= 50
    assert "ALLOWLISTED_PUBLISHER" in allowlisted_cleared.reason_flags
    assert "MM_LLM_VERIFIED" in allowlisted_cleared.reason_flags
    assert "CONTRADICTING_SOURCES" not in allowlisted_cleared.reason_flags
    assert "TEXT_RISK" not in allowlisted_cleared.reason_flags

    ai_image_verdict = combine_branch_results(
        text_res=BranchResult(score=0.70, status="ok", summary="Normal caption"),
        image_res=BranchResult(score=0.85, status="ok", summary="No EXIF"),
        consistency_res=BranchResult(score=0.72, status="ok", summary="Nominal"),
        metadata_res=BranchResult(score=0.55, status="ok", summary="Standard"),
        evidence=[],
        stale_result=StaleImageResult(
            stale_image_flag=False,
            reason_code=None,
            days_older=None,
            earliest_seen_date=None,
            earliest_match=None,
        ),
        mm_output=MMVerifierOutput(
            claim="Street flood scene",
            supported="insufficient",
            confidence=0.9,
            rationale="Image appears AI-generated with synthetic distorted street signs.",
            cited_doc_ids=[],
            image_assessment="ai_generated",
            image_finding="Synthetic distorted text and unnatural lighting indicate AI generation.",
        ),
    )
    assert ai_image_verdict.score <= 32
    assert ai_image_verdict.band in {"false", "likely_false"}
    assert "AI_IMAGE" in ai_image_verdict.reason_flags
    assert "AI generation" in (ai_image_verdict.reason_details.get("AI_IMAGE") or "")
