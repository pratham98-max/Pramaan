"""Image heatmap: Grad-CAM from the ViT tampering model when loaded, else an ELA map."""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass
from io import BytesIO
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageFilter

from ml.image.ela import compute_ela_map

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GradCamResult:
    """Base64-encoded PNG overlay and accessible description of highlighted regions."""

    png_base64: str
    alt_text: str
    peak_region: str
    method: str = "ela"  # "grad-cam" when drawn from the ViT tampering model


def _describe_peak_region(heatmap: NDArray[np.float32], method: str = "ela") -> tuple[str, str]:
    h, w = heatmap.shape
    peak_idx = int(np.argmax(heatmap))
    py, px = divmod(peak_idx, w)
    v_label = "upper" if py < h / 3 else "lower" if py > (2 * h) / 3 else "middle"
    h_label = "left" if px < w / 3 else "right" if px > (2 * w) / 3 else "center"
    region = f"{v_label}-{h_label}"
    # On CASIA tamper masks the peak is inside the edit at chance rate (gradcam_casia.md).
    what = "The model weighted" if method == "grad-cam" else "Compression differences peak in"
    alt = f"{what} the {region} region of the image most. This does not show where an edit is."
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


def _vit_gradcam(vit_model: Any, pixel_values: Any) -> NDArray[np.float32]:
    """Grad-CAM for the "tampered" class of a Hugging Face ViT classifier."""
    import torch
    from pytorch_grad_cam import GradCAM
    from pytorch_grad_cam.utils.model_targets import ClassifierOutputTarget

    class _Logits(torch.nn.Module):  # type: ignore[misc,unused-ignore]  # Any without torch
        """pytorch-grad-cam needs a model that returns a tensor, not a ModelOutput."""

        def __init__(self, model: Any) -> None:
            super().__init__()
            self.model = model

        def forward(self, x: Any) -> Any:
            return self.model(pixel_values=x).logits

    grid = int(vit_model.config.image_size) // int(vit_model.config.patch_size)

    def tokens_to_grid(t: Any) -> Any:  # drop the class token, patches back into a grid
        return t[:, 1:, :].reshape(t.size(0), grid, grid, t.size(2)).permute(0, 3, 1, 2)

    with GradCAM(
        model=_Logits(vit_model),
        target_layers=[vit_model.vit.encoder.layer[-1].layernorm_before],
        reshape_transform=tokens_to_grid,
    ) as cam:
        raw = cam(input_tensor=pixel_values, targets=[ClassifierOutputTarget(1)])[0]
    return np.asarray(raw, dtype=np.float32)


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
    base_rgb.thumbnail((1024, 1024))  # shown in a small popup; full size made a 17.8 MB reply

    saliency: NDArray[np.float32] | None = None
    if vit_model is not None and input_tensor is not None:
        try:
            saliency = _vit_gradcam(vit_model, input_tensor)
        except Exception as exc:  # show the ELA map rather than nothing, but say so in the log
            logger.warning("Grad-CAM failed, showing the error-level map instead: %s", exc)
    method = "grad-cam" if saliency is not None else "ela"
    if saliency is None:
        saliency = _compute_ela_saliency(image_bytes)

    region, alt = _describe_peak_region(saliency, method)
    label = "Grad-CAM (tampering model)" if method == "grad-cam" else "Error-level map"
    png_bytes = _render_overlay_png(base_rgb, saliency, alpha=alpha)
    encoded = base64.b64encode(png_bytes).decode("ascii")
    return GradCamResult(
        png_base64=encoded, alt_text=f"{label}: {alt}", peak_region=region, method=method
    )
