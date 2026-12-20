"""Image forensics branch implementing the Branch protocol."""

from __future__ import annotations

import threading
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from apps.api.branches.base import BranchResult
from apps.api.explain.gradcam import GradCamResult, generate_gradcam_overlay
from ml.image.ela import ai_label, compute_dhash, compute_ela_features, extract_exif_metadata

_EDITOR_TOOLS = ("photoshop", "gimp", "snapseed", "lightroom", "canva")
# The ViT flags an image as edited at this "tampered" probability; docs/results/image_casia.md
# reports the test-set rates at exactly this value.
VIT_FLAG_THRESHOLD = 0.60


def _try_load_vit_model(model_dir: Path) -> tuple[Any, Any, Any] | None:
    if not (model_dir / "config.json").exists():
        return None
    try:
        import torch
        from transformers import AutoImageProcessor, ViTForImageClassification

        processor = AutoImageProcessor.from_pretrained(str(model_dir))
        model = ViTForImageClassification.from_pretrained(str(model_dir))
        model.eval()
        return processor, model, torch
    except Exception:
        return None


def strip_exif_bytes(image_bytes: bytes) -> bytes:
    """Re-encode image without EXIF metadata after forensics extraction."""
    with Image.open(BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        buf = BytesIO()
        rgb.save(buf, format="PNG")
        return buf.getvalue()


class ImageBranch:
    """Computes EXIF metadata, Error Level Analysis, perceptual dHash, and optional ViT score."""

    def __init__(self, model_dir: Path = Path("models/image_vit")) -> None:
        self._vit_bundle = _try_load_vit_model(model_dir)
        # Grad-CAM hooks the shared model; a forward pass from another request in between
        # would land in its map. ponytail: one lock, per-request model copies if it gets slow.
        self._model_lock = threading.Lock()
        self.model_name = f"{model_dir.name} + ela-exif" if self._vit_bundle else "ela-exif"

    def _predict_vit_fake_prob(self, image_bytes: bytes) -> float | None:
        if self._vit_bundle is None:
            return None
        processor, model, torch = self._vit_bundle
        with Image.open(BytesIO(image_bytes)) as img:
            rgb = img.convert("RGB")
        inputs = processor(images=rgb, return_tensors="pt")
        with self._model_lock, torch.no_grad():
            logits = model(**inputs).logits[0]
            probs = torch.softmax(logits, dim=-1).tolist()
        return max(0.0, min(1.0, float(probs[1])))

    def explain(self, image_bytes: bytes) -> GradCamResult:
        """Heatmap for the image: Grad-CAM from the ViT if loaded, otherwise an ELA map."""
        if self._vit_bundle is None:
            return generate_gradcam_overlay(image_bytes)
        processor, model, _ = self._vit_bundle
        with Image.open(BytesIO(image_bytes)) as img:
            rgb = img.convert("RGB")
        pixel_values = processor(images=rgb, return_tensors="pt")["pixel_values"]
        with self._model_lock:
            return generate_gradcam_overlay(image_bytes, vit_model=model, input_tensor=pixel_values)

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
        vit_fake = self._predict_vit_fake_prob(img_bytes)

        has_editor = bool(
            exif.software and any(tool in exif.software.lower() for tool in _EDITOR_TOOLS)
        )
        high_ela = ela["ela_p95"] >= 35.0
        vit_flagged = vit_fake is not None and vit_fake >= VIT_FLAG_THRESHOLD
        manipulation_flag = has_editor or high_ela or vit_flagged

        score = 0.85
        if has_editor:
            score -= 0.35
        if high_ela:
            score -= 0.25
        if vit_fake is not None:
            score = min(score, 1.0 - vit_fake)
        score = max(0.05, min(0.95, score))

        summary = (
            "Possible AI generation, editing, or compression anomaly"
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
                "vit_tampered_prob": vit_fake,
                "manipulation_flag": manipulation_flag,
                "ai_label": ai_label(img_bytes),
                "clean_bytes": clean_bytes,
            },
        )
