"""Unit tests for Phase 6 explainability: SHAP, LIME, Grad-CAM, reasons, and faithfulness."""

from __future__ import annotations

import base64
from io import BytesIO

from PIL import Image, ImageDraw

from apps.api.core.lang import SupportedLang
from apps.api.explain.gradcam import generate_gradcam_overlay
from apps.api.explain.reasons import build_reasons
from apps.api.explain.text_lime import explain_text_lime
from apps.api.explain.text_shap import explain_text_shap
from ml.explain.eval_explanations import compare_shap_vs_lime, evaluate_deletion_insertion


def _keyword_credible_prob(text: str) -> float:
    lowered = text.lower()
    score = 0.5
    if "fake" in lowered:
        score -= 0.20
    if "viral" in lowered:
        score -= 0.15
    if "flood" in lowered:
        score -= 0.15
    if "hoax" in lowered:
        score -= 0.15
    if "official" in lowered:
        score += 0.30
    if "confirmed" in lowered:
        score += 0.20
    return max(0.05, min(0.95, score))


def test_shap_lime_and_faithfulness_eval() -> None:
    misleading_text = "Fake viral flood video shared without official source"
    shap_hl = explain_text_shap(misleading_text, _keyword_credible_prob)
    lime_hl = explain_text_lime(misleading_text, _keyword_credible_prob)

    assert len(shap_hl) >= 3
    assert len(lime_hl) >= 3

    shap_map = {h.token.lower(): h for h in shap_hl}
    assert shap_map["fake"].weight < 0
    assert shap_map["official"].weight > 0
    assert misleading_text[shap_map["fake"].start : shap_map["fake"].end].lower() == "fake"

    faith = evaluate_deletion_insertion(misleading_text, _keyword_credible_prob, shap_hl)
    assert faith.deletion_drop > 0.0
    assert faith.insertion_gain >= 0.0

    summary = compare_shap_vs_lime(
        [misleading_text, "Official confirmed metro schedule"],
        _keyword_credible_prob,
    )
    assert set(summary.keys()) == {"shap", "lime"}
    assert summary["shap"]["mean_deletion_drop"] > 0.0


def test_gradcam_overlay_produces_valid_png_and_alt_text() -> None:
    img = Image.new("RGB", (64, 64), color=(35, 65, 95))
    draw = ImageDraw.Draw(img)
    draw.rectangle([4, 4, 24, 24], fill=(245, 245, 245))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=95)

    res = generate_gradcam_overlay(buf.getvalue())
    raw_png = base64.b64decode(res.png_base64)
    with Image.open(BytesIO(raw_png)) as out_img:
        assert out_img.format == "PNG"
        assert out_img.size == (64, 64)
    assert "Visual attention" in res.alt_text
    assert "-" in res.peak_region


def test_localized_reasons_across_all_five_languages() -> None:
    langs: tuple[SupportedLang, ...] = ("en", "mr", "hi", "ta", "bn")
    flags = [
        "STALE_IMAGE",
        "LOW_CLIP_SIM",
        "CONTRADICTING_SOURCES",
        "TEXT_RISK",
        "IMAGE_MANIPULATION",
        "MM_LLM_DISAGREEMENT",
    ]

    for lang in langs:
        items = build_reasons(flags, lang=lang, details={"STALE_IMAGE": "First seen 2021"})
        assert 1 <= len(items) <= 5
        assert items[0].id == "stale_image"
        assert items[0].detail == "First seen 2021"
        assert all(len(item.text) <= 160 for item in items)

    fallback = build_reasons([], lang="mr")
    assert len(fallback) == 1
    assert fallback[0].id == "no_supporting_sources"
