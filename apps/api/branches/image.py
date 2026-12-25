"""Image forensics branch implementing the Branch protocol."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from apps.api.branches.base import BranchResult
from apps.api.explain.gradcam import GradCamResult, generate_gradcam_overlay
from ml.image.ela import (
    ai_label,
    compute_dhash,
    compute_ela_features,
    extract_exif_metadata,
    upright_rgb,
)
from ml.image.trufor import MODEL_DIR, load_trufor

_EDITOR_TOOLS = ("photoshop", "gimp", "snapseed", "lightroom", "canva")
# TruFor flags a photo as edited at this score. At its authors' 0.5 it flagged 16 of 38 real photos,
# at 0.90 one (docs/decisions/adr-0016-trufor-finds-edits.md).
EDIT_FLAG_THRESHOLD = 0.90


def strip_exif_bytes(image_bytes: bytes) -> bytes:
    """Re-encode image without EXIF metadata after forensics extraction."""
    with Image.open(BytesIO(image_bytes)) as img:
        rgb = upright_rgb(img)
        buf = BytesIO()
        rgb.save(buf, format="PNG")
        return buf.getvalue()


class ImageBranch:
    """Computes EXIF metadata, Error Level Analysis, perceptual dHash, and TruFor's edit score."""

    def __init__(self, model_dir: Path = MODEL_DIR) -> None:
        self._trufor = load_trufor(model_dir)
        self.model_name = "trufor + ela-exif" if self._trufor else "ela-exif"

    def explain(self, image_bytes: bytes, features: dict[str, Any]) -> GradCamResult:
        """Heatmap for the image: where TruFor sees an edit, or an ELA map without TruFor."""
        return generate_gradcam_overlay(
            image_bytes,
            edit_map=features.get("edit_map"),
            edited=(features.get("edited_prob") or 0.0) >= EDIT_FLAG_THRESHOLD,
        )

    def predict(self, inputs: dict[str, Any]) -> BranchResult:
        """Evaluate optional image bytes and return BranchResult."""
        raw_bytes = inputs.get("image_bytes")
        if not isinstance(raw_bytes, bytes | bytearray) or len(raw_bytes) == 0:
            return BranchResult(score=0.0, status="skipped", summary="No image attached")

        img_bytes = bytes(raw_bytes)
        exif = extract_exif_metadata(img_bytes)
        ela = compute_ela_features(img_bytes)
        dhash = compute_dhash(img_bytes)
        clean_bytes = strip_exif_bytes(img_bytes)
        edited_prob, edit_map = None, None
        if self._trufor is not None:
            with Image.open(BytesIO(img_bytes)) as img:
                edited_prob, edit_map = self._trufor.predict(upright_rgb(img)) or (None, None)

        has_editor = bool(
            exif.software and any(tool in exif.software.lower() for tool in _EDITOR_TOOLS)
        )
        # Coloured letters on a drawn poster give a high ELA too, so TruFor's answer replaces it.
        high_ela = edited_prob is None and ela["ela_p95"] >= 35.0
        looks_edited = edited_prob is not None and edited_prob >= EDIT_FLAG_THRESHOLD
        manipulation_flag = has_editor or high_ela or looks_edited

        score = 0.85
        if has_editor:
            score -= 0.35
        if high_ela:
            score -= 0.25
        if edited_prob is not None:
            score = min(score, 1.0 - edited_prob)
        score = max(0.05, min(0.95, score))

        summary = (
            "Possible editing or compression anomaly"
            if manipulation_flag
            else "No manipulation artifacts detected"
        )
        return BranchResult(
            score=round(score, 4),
            status="ok",
            summary=summary,
            features={
                "dhash": dhash,
                "exif_date": exif.date_taken,
                "exif_software": exif.software,
                "ela": ela,
                "edited_prob": edited_prob,
                "edit_map": edit_map,
                "manipulation_flag": manipulation_flag,
                "ai_label": ai_label(img_bytes),
                "clean_bytes": clean_bytes,
            },
        )
