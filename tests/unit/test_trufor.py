"""TruFor decides whether a photo is flagged as edited and draws the heatmap."""

from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray
from PIL import Image, ImageChops

from apps.api.branches import image as image_branch
from apps.api.branches.image import EDIT_FLAG_THRESHOLD, ImageBranch
from ml.image.trufor import MODEL_DIR, TruFor


def _photo() -> Image.Image:
    rng = np.random.default_rng(0)
    small = Image.fromarray(rng.integers(0, 255, (12, 16, 3), dtype=np.uint8))
    return small.resize((320, 240), Image.Resampling.BICUBIC)


def _jpeg(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


class _FakeTruFor:
    def __init__(self, score: float) -> None:
        self.score = score

    def predict(self, _: Image.Image) -> tuple[float, NDArray[np.float32]]:
        edit_map = np.zeros((240, 320), dtype=np.float32)
        edit_map[10:40, 280:310] = 0.9  # upper right
        return self.score, edit_map


@pytest.mark.parametrize(
    ("score", "flagged", "text"),
    [
        (EDIT_FLAG_THRESHOLD, True, "upper-right region of the image looks edited"),
        (EDIT_FLAG_THRESHOLD - 0.01, False, "no clear edit found"),
    ],
)
def test_the_flag_and_the_heatmap_text_agree(
    monkeypatch: pytest.MonkeyPatch, score: float, flagged: bool, text: str
) -> None:
    monkeypatch.setattr(image_branch, "load_trufor", lambda _: _FakeTruFor(score))
    branch, photo = ImageBranch(), _jpeg(_photo())
    result = branch.predict({"image_bytes": photo})
    assert result.features["manipulation_flag"] is flagged
    assert result.score == pytest.approx(min(0.85, max(0.05, 1 - score)))
    heatmap = branch.explain(photo, result.features)
    assert heatmap.method == "trufor"
    assert text in heatmap.alt_text
    with Image.open(BytesIO(base64.b64decode(heatmap.png_base64))) as drawn:
        difference = ImageChops.difference(drawn.convert("RGB"), Image.open(BytesIO(photo)))
    assert (difference.getbbox() is not None) is flagged  # nothing is marked unless flagged


def test_without_trufor_the_map_is_labelled_as_ela(tmp_path: Path) -> None:
    branch, photo = ImageBranch(model_dir=tmp_path / "missing"), _jpeg(_photo())
    result = branch.explain(photo, branch.predict({"image_bytes": photo}).features)
    assert result.method == "ela"
    assert result.alt_text.startswith("Error-level map")
    assert "does not show where an edit is" in result.alt_text


def test_a_photo_too_small_for_trufor_is_judged_by_file_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _TooSmall:
        def predict(self, _: Image.Image) -> None:
            return None

    monkeypatch.setattr(image_branch, "load_trufor", lambda _: _TooSmall())
    branch, photo = ImageBranch(), _jpeg(_photo())
    result = branch.predict({"image_bytes": photo})
    assert result.status == "ok"
    assert result.features["edited_prob"] is None
    assert branch.explain(photo, result.features).method == "ela"


@pytest.mark.slow
@pytest.mark.skipif(not (MODEL_DIR / "trufor.pt").exists(), reason="TruFor not downloaded")
def test_the_real_model_gives_a_score_and_a_map_of_the_photo_size() -> None:
    model = TruFor()
    result = model.predict(_photo())
    assert result is not None
    score, edit_map = result
    assert 0.0 <= score <= 1.0
    assert edit_map.shape == (240, 320)
    assert 0.0 <= edit_map.min() <= edit_map.max() <= 1.0
    assert model.predict(Image.new("RGB", (16, 400))) is None
