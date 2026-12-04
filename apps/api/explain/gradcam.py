"""ViT Grad-CAM / spatial ELA saliency heatmap overlay generator."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from io import BytesIO
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageFilter

from ml.image.ela import compute_ela_map


@dataclass(frozen=True)
class GradCamResult:
    """Base64-encoded PNG overlay and accessible description of highlighted regions."""

    png_base64: str
    alt_text: str
    peak_region: str


def _describe_peak_region(heatmap: NDArray[np.float32]) -> tuple[str, str]:
    h, w = heatmap.shape
    peak_idx = int(np.argmax(heatmap))
    py, px = divmod(peak_idx, w)
    v_label = "upper" if py < h / 3 else "lower" if py > (2 * h) / 3 else "middle"
    h_label = "left" if px < w / 3 else "right" if px > (2 * w) / 3 else "center"
    region = f"{v_label}-{h_label}"
    alt = f"Visual attention is concentrated in the {region} region of the image."
    return region, alt


def _render_overlay_png(
    base_rgb: Image.Image, norm_map: NDArray[np.float32], alpha: float
) -> bytes:
    resized_map = Image.fromarray((norm_map * 255.0).astype(np.uint8), mode="L").resize(
        base_rgb.size,
        Image.Resampling.BILINEAR,
    )
    heat_vals = np.asarray(resized_map, dtype=np.float32) / 255.0

    # Warm editorial amber-to-crimson colormap matching DESIGN_SYSTEM tokens.
    rgba = np.zeros((base_rgb.height, base_rgb.width, 4), dtype=np.uint8)
    rgba[..., 0] = (200 + 55 * heat_vals).clip(0, 255).astype(np.uint8)
    rgba[..., 1] = (140 * (1.0 - heat_vals)).clip(0, 255).astype(np.uint8)
    rgba[..., 2] = 30
    rgba[..., 3] = (heat_vals * 255.0 * alpha).clip(0, 255).astype(np.uint8)

    overlay = Image.alpha_composite(base_rgb.convert("RGBA"), Image.fromarray(rgba, mode="RGBA"))
    buf = BytesIO()
    overlay.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def _compute_ela_saliency(image_bytes: bytes) -> NDArray[np.float32]:
    ela = compute_ela_map(image_bytes)
    gray = np.mean(ela, axis=2)
    gray_img = Image.fromarray(gray.clip(0, 255).astype(np.uint8), mode="L").filter(
        ImageFilter.GaussianBlur(radius=3)
    )
    arr = np.asarray(gray_img, dtype=np.float32)
    lo, hi = float(np.min(arr)), float(np.max(arr))
    if hi - lo <= 1e-6:
        return np.zeros_like(arr, dtype=np.float32)
    return (arr - lo) / (hi - lo)


def generate_gradcam_overlay(
    image_bytes: bytes,
    *,
    vit_model: Any = None,
    input_tensor: Any = None,
    alpha: float = 0.55,
) -> GradCamResult:
    """Generate a Grad-CAM (when ViT + pytorch-grad-cam provided) or ELA saliency PNG overlay."""
    with Image.open(BytesIO(image_bytes)) as img:
        base_rgb = img.convert("RGB")

    saliency: NDArray[np.float32] | None = None
    if vit_model is not None and input_tensor is not None:
        try:
            from pytorch_grad_cam import GradCAM

            target_layers = [vit_model.vit.encoder.layer[-1].layernorm_before]
            with GradCAM(model=vit_model, target_layers=target_layers) as cam:
                raw_cam = cam(input_tensor=input_tensor)[0]
            saliency = np.asarray(raw_cam, dtype=np.float32)
        except Exception:
            saliency = None

    if saliency is None:
        saliency = _compute_ela_saliency(image_bytes)

    region, alt = _describe_peak_region(saliency)
    png_bytes = _render_overlay_png(base_rgb, saliency, alpha=alpha)
    encoded = base64.b64encode(png_bytes).decode("ascii")
    return GradCamResult(png_base64=encoded, alt_text=alt, peak_region=region)
