"""Image forensics branch implementing the Branch protocol."""

from __future__ import annotations

from io import BytesIO
from typing import Any

from PIL import Image

from apps.api.branches.base import BranchResult
from ml.image.ela import compute_dhash, compute_ela_features, extract_exif_metadata

_EDITOR_TOOLS = ("photoshop", "gimp", "snapseed", "lightroom", "canva")


def strip_exif_bytes(image_bytes: bytes) -> bytes:
    """Re-encode image without EXIF metadata after forensics extraction."""
    with Image.open(BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        buf = BytesIO()
        rgb.save(buf, format="PNG")
        return buf.getvalue()


class ImageBranch:
    """Computes EXIF metadata, Error Level Analysis, and perceptual dHash."""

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

        has_editor = bool(
            exif.software and any(tool in exif.software.lower() for tool in _EDITOR_TOOLS)
        )
        high_ela = ela["ela_p95"] >= 35.0
        manipulation_flag = has_editor or high_ela

        score = 0.85
        if has_editor:
            score -= 0.35
        if high_ela:
            score -= 0.25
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
                "manipulation_flag": manipulation_flag,
                "clean_bytes": clean_bytes,
            },
        )
