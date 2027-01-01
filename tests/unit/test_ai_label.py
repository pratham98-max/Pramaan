"""The "made with AI" label that image tools write into the file."""

from __future__ import annotations

from io import BytesIO

import pytest
from PIL import Image, PngImagePlugin

from apps.api.branches.base import BranchResult
from apps.api.evidence.reverse_image import StaleImageResult
from apps.api.fusion.early import combine_branch_results
from ml.image.ela import ai_label

IPTC = "http://cv.iptc.org/newscodes/digitalsourcetype/"


def _png(**text: str) -> bytes:
    info, out = PngImagePlugin.PngInfo(), BytesIO()
    for key, value in text.items():
        info.add_text(key, value)
    Image.new("RGB", (8, 8)).save(out, "PNG", pnginfo=info)
    return out.getvalue()


@pytest.mark.parametrize(
    ("image", "label"),
    [
        (_png(), None),
        (_png(parameters="my camera settings"), None),
        (_png(xmp=IPTC + "digitalCapture"), None),
        (_png(xmp=IPTC + "trainedAlgorithmicMedia"), "ai_generated"),
        (_png(xmp=IPTC + "compositeWithTrainedAlgorithmicMedia"), "manipulated"),
        (_png(parameters="a cat\nSteps: 20, Sampler: Euler a"), "ai_generated"),
        (_png(prompt='{"3": {"class_type": "KSampler"}}'), "ai_generated"),
    ],
)
def test_label(image: bytes, label: str | None) -> None:
    assert ai_label(image) == label


def test_a_labelled_image_is_reported_without_gemini() -> None:
    ok = BranchResult(score=0.85, status="ok", summary="")
    image = BranchResult(score=0.85, status="ok", summary="", features={"ai_label": "ai_generated"})
    verdict = combine_branch_results(
        text_res=ok,
        image_res=image,
        consistency_res=ok,
        metadata_res=ok,
        evidence=[],
        stale_result=StaleImageResult(False, None, None, None, None),
    )
    assert verdict.band == "uncertain" and "AI_IMAGE" in verdict.reason_flags
