"""Image heatmap: where TruFor sees an edit when it is installed, else an ELA map."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from io import BytesIO

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageFilter

from ml.image.ela import compute_ela_map, upright_rgb


@dataclass(frozen=True)
class GradCamResult:
    """Base64-encoded PNG overlay and accessible description of highlighted regions."""

    png_base64: str
    alt_text: str
    peak_region: str
    method: str = "ela"  # or "trufor"


def _peak_region(heatmap: NDArray[np.float32]) -> str:
    h, w = heatmap.shape
    peak_idx = int(np.argmax(heatmap))
    py, px = divmod(peak_idx, w)
    v_label = "upper" if py < h / 3 else "lower" if py > (2 * h) / 3 else "middle"
    h_label = "left" if px < w / 3 else "right" if px > (2 * w) / 3 else "center"
    return f"{v_label}-{h_label}"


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
    edit_map: NDArray[np.float32] | None = None,
    edited: bool = False,
    alpha: float = 0.55,
) -> GradCamResult:
    """Draw TruFor's edit map (when given) or an ELA map over the image, as a PNG.

    `edited` is whether TruFor flagged the whole photo. Its map also lights up on photos it does
    not flag (often a face), so nothing is marked on those.
    """
    with Image.open(BytesIO(image_bytes)) as img:
        base_rgb = upright_rgb(img)
    base_rgb.thumbnail((1024, 1024))  # shown in a small popup; full size made a 17.8 MB reply

    heat = edit_map if edit_map is not None else _compute_ela_saliency(image_bytes)
    region = _peak_region(heat)
    if edit_map is None:
        method = "ela"
        alt = (
            f"Error-level map: Compression differences peak in the {region} region of the image "
            "most. This does not show where an edit is."
        )
    elif edited:
        method = "trufor"
        alt = f"Edit map (TruFor): the {region} region of the image looks edited."
    else:
        method = "trufor"
        heat = np.zeros_like(heat)
        alt = (
            "Edit map (TruFor): no clear edit found, so nothing is marked. "
            "This does not prove the photo is real."
        )

    png_bytes = _render_overlay_png(base_rgb, heat, alpha=alpha)
    encoded = base64.b64encode(png_bytes).decode("ascii")
    return GradCamResult(png_base64=encoded, alt_text=alt, peak_region=region, method=method)
