"""Does the heatmap point at the edit? A pointing test on CASIA v2 tamper masks.

For every tampered test image that has a mask, checks whether the brightest point of the
Grad-CAM map (and, for comparison, the error-level map) falls inside the edited area. Chance is
the average share of the image the edit covers.

Run after `python -m ml.image.train_casia`:
    python -m ml.image.gradcam_pointing
Writes docs/results/gradcam_casia.{json,md}.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from ml.image.prepare_casia import PARQUET

DATA = Path("data/interim/casia/test/tampered")
VIT_DIR = Path("models/image_vit")


def peak_in_mask(saliency: NDArray[np.floating[Any]], mask: NDArray[np.bool_]) -> bool:
    """Whether the saliency map's brightest pixel, scaled to the mask's size, is inside it."""
    h, w = mask.shape
    scaled = Image.fromarray(saliency.astype(np.float32), mode="F").resize((w, h))
    y, x = divmod(int(np.argmax(np.asarray(scaled))), w)
    return bool(mask[y, x])


def _test_masks() -> dict[str, bytes]:
    """Mask bytes for tampered images in the prepared test split."""
    import pyarrow.parquet as pq

    wanted = {p.stem for p in DATA.glob("*.jpg")}
    masks: dict[str, bytes] = {}
    for batch in pq.ParquetFile(PARQUET).iter_batches(batch_size=500, columns=["image", "mask"]):
        for image, mask in zip(
            batch.column("image").to_pylist(), batch.column("mask").to_pylist(), strict=True
        ):
            stem = Path(image["path"]).stem
            if stem in wanted and mask and mask.get("bytes"):
                masks[stem] = mask["bytes"]
    return masks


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


def render(r: dict[str, Any]) -> str:
    """The Markdown table for docs/results/gradcam_casia.md."""
    return "\n".join(
        [
            "# Does the heatmap point at the edit? (CASIA v2 test split)",
            "",
            f"{r['images']} tampered test images with a tamper mask. A hit: the map's brightest "
            "point is inside the edited area. Rebuild: `python -m ml.image.gradcam_pointing`.",
            "",
            "| Map | Peak inside the edit |",
            "|---|---|",
            "| Grad-CAM from the ViT (shown by the app until TruFor) | "
            f"{r['gradcam_hit_rate']:.3f} |",
            f"| Error-level map | {r['ela_hit_rate']:.3f} |",
            f"| Chance (average edited share of the image) | {r['chance']:.3f} |",
            "",
            "- The map shows what the model weighted, not where an image was edited.",
            "",
        ]
    )


def main() -> None:
    """Score both maps on every masked test image and write the results."""
    from transformers import AutoImageProcessor, ViTForImageClassification

    from apps.api.explain.gradcam import _compute_ela_saliency

    if not VIT_DIR.exists():
        raise SystemExit("No ViT in models/image_vit: run python -m ml.image.train_casia first")
    processor = AutoImageProcessor.from_pretrained(str(VIT_DIR))
    model = ViTForImageClassification.from_pretrained(str(VIT_DIR)).eval()
    cam_hits = ela_hits = 0
    areas: list[float] = []
    masks = _test_masks()
    for stem, mask_bytes in masks.items():
        raw = (DATA / f"{stem}.jpg").read_bytes()
        rgb = Image.open(io.BytesIO(raw)).convert("RGB")
        mask = np.asarray(Image.open(io.BytesIO(mask_bytes)).convert("L").resize(rgb.size)) > 127
        pixels = processor(images=rgb, return_tensors="pt")["pixel_values"]
        cam_hits += peak_in_mask(_vit_gradcam(model, pixels), mask)
        ela_hits += peak_in_mask(_compute_ela_saliency(raw), mask)
        areas.append(float(mask.mean()))
    n = max(1, len(masks))
    result = {
        "images": len(masks),
        "gradcam_hit_rate": round(cam_hits / n, 4),
        "ela_hit_rate": round(ela_hits / n, 4),
        "chance": round(sum(areas) / n, 4),
    }
    Path("docs/results/gradcam_casia.json").write_text(json.dumps(result, indent=2), "utf-8")
    Path("docs/results/gradcam_casia.md").write_text(render(result), encoding="utf-8")
    print(render(result))


if __name__ == "__main__":
    main()
