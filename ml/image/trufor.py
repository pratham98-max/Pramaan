"""TruFor (GRIP-UNINA, CVPR 2023): finds edited parts of a photo. Not our model.

Guillaro et al., "TruFor: Leveraging All-Round Clues for Trustworthy Image Forgery Detection and
Localization". Licence: non-profit use only, credit to the authors required. Its code and weights
are therefore not in this repository; this fetches them from the authors (about 250 MB, their
server is slow):
    python -m ml.image.trufor
Writes models/trufor/, with the authors' licence files.
"""

from __future__ import annotations

import hashlib
import importlib
import logging
import shutil
import sys
import threading
import types
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image

logger = logging.getLogger(__name__)

MODEL_DIR = Path("models/trufor")
CODE_URL = (
    "https://raw.githubusercontent.com/grip-unina/TruFor/"
    "ae54475df6f41a491d7615100feb19263dec13f7/test_docker/"
)
CODE_FILES = (
    "LICENSE.txt",
    "LICENSE_CMX.txt",
    "src/models/__init__.py",
    "src/models/DnCNN.py",
    "src/models/cmx/__init__.py",
    "src/models/cmx/builder_np_conf.py",
    "src/models/cmx/layer_utils.py",
    "src/models/cmx/net_utils.py",
    "src/models/cmx/decoders/MLPDecoder.py",
    "src/models/cmx/encoders/dual_segformer.py",
    "src/models/cmx/utils/__init__.py",
    "src/models/cmx/utils/init_func.py",
)
WEIGHTS_URL = "https://www.grip.unina.it/download/prog/TruFor/TruFor_weights.zip"
WEIGHTS_SHA256 = "953f1f7eda0dd2c5ece322ae9c185ba1079c1265aa5fdf319ef5a20604d206d8"
MAX_SIDE = 1600  # larger photos are shrunk: memory grows with the square of the area
MIN_SIDE = 32  # the network cannot read anything narrower


def _fetch(url: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=60) as reply, path.open("wb") as out:  # noqa: S310
        shutil.copyfileobj(reply, out)


def download(model_dir: Path = MODEL_DIR) -> None:
    """Fetch the authors' code and weights. A weights zip already in `model_dir` is reused."""
    import torch

    for name in CODE_FILES:
        _fetch(CODE_URL + name, model_dir / name)
    archive = model_dir / "TruFor_weights.zip"
    if not archive.exists():
        _fetch(WEIGHTS_URL, archive)
    with archive.open("rb") as fh:
        digest = hashlib.file_digest(fh, "sha256").hexdigest()
    if digest != WEIGHTS_SHA256:
        raise SystemExit(f"{archive} is damaged or not the expected file: delete it and run again")
    with zipfile.ZipFile(archive) as zf, zf.open("weights/trufor.pth.tar") as fh:
        # weights_only=False is safe only because the hash above pins the file, whose pickle was
        # checked by hand: tensors and one saved score, no code.
        state = torch.load(fh, map_location="cpu", weights_only=False)["state_dict"]
    torch.save(state, model_dir / "trufor.pt")  # plain tensors: the app loads it safely
    archive.unlink()


class _Config(dict[str, Any]):
    """The authors' config object, without their yacs dependency."""

    __getattr__ = dict.__getitem__


def _build(src: Path) -> Any:
    """Build the authors' network from their code, without installing timm."""
    import torch

    layers: Any = types.ModuleType("timm.models.layers")
    layers.DropPath = lambda *_: torch.nn.Identity()  # only does something while training
    layers.to_2tuple = lambda x: x if isinstance(x, tuple) else (x, x)
    layers.trunc_normal_ = torch.nn.init.trunc_normal_
    stubs = {
        "timm": types.ModuleType("timm"),
        "timm.models": types.ModuleType("timm.models"),
        "timm.models.layers": layers,
    }
    saved = {name: sys.modules.get(name) for name in stubs}
    sys.modules.update(stubs)
    sys.path.insert(0, str(src))
    try:
        builder = importlib.import_module("models.cmx.builder_np_conf")
        importlib.import_module("models.cmx.layer_utils")  # they import it on first use
        extra = _Config(
            BACKBONE="mit_b2",
            DECODER="MLPDecoder",
            DECODER_EMBED_DIM=512,
            PREPRC="imagenet",
            BN_EPS=0.001,
            BN_MOMENTUM=0.1,
            DETECTION="confpool",
            CONF=True,
        )
        model = _Config(PRETRAINED="", MODS=("RGB", "NP++"), EXTRA=extra)
        return builder.myEncoderDecoder(_Config(MODEL=model, DATASET=_Config(NUM_CLASSES=2)))
    finally:
        sys.path.remove(str(src))
        for name, module in saved.items():
            if module is None:
                del sys.modules[name]
            else:
                sys.modules[name] = module


class TruFor:
    """The loaded network. One photo at a time, on the GPU when there is one."""

    def __init__(self, model_dir: Path = MODEL_DIR) -> None:
        import torch

        self._torch = torch
        self._lock = threading.Lock()  # two large photos at once would not fit on the GPU
        self._model = _build((model_dir / "src").resolve())
        state = torch.load(model_dir / "trufor.pt", map_location="cpu", weights_only=True)
        self._model.load_state_dict(state)
        self._model.to("cuda" if torch.cuda.is_available() else "cpu").eval()

    def predict(self, image: Image.Image) -> tuple[float, NDArray[np.float32]] | None:
        """How likely the photo is edited (0 to 1), and the same for every pixel.

        None when the photo is too small or too narrow to judge.
        """
        rgb = image.convert("RGB")
        rgb.thumbnail((MAX_SIDE, MAX_SIDE))
        if min(rgb.size) < MIN_SIDE:
            return None
        torch = self._torch
        pixels = torch.from_numpy(np.array(rgb)).permute(2, 0, 1)[None].float() / 256.0
        with self._lock:
            on_gpu = next(self._model.parameters()).is_cuda
            try:
                return self._run(pixels.cuda() if on_gpu else pixels)
            except torch.cuda.OutOfMemoryError:
                logger.warning("TruFor: not enough GPU memory, using the processor for this photo")
            try:
                return self._run(pixels, self._model.cpu())
            finally:
                self._model.cuda()

    def _run(self, pixels: Any, model: Any = None) -> tuple[float, NDArray[np.float32]]:
        torch = self._torch
        with torch.no_grad():
            parts, _, whole, _ = (model or self._model)(pixels)
            edit_map = torch.softmax(parts[0], dim=0)[1].float().cpu().numpy()
            score = float(torch.sigmoid(whole).item())
        if pixels.is_cuda:
            del parts, whole
            torch.cuda.empty_cache()  # a large photo leaves gigabytes the other models need
        return score, edit_map


def load_trufor(model_dir: Path = MODEL_DIR) -> TruFor | None:
    """The detector, or None (with a line in the log) when it was not downloaded or fails."""
    if not (model_dir / "trufor.pt").exists():
        logger.warning("TruFor is not installed: edited photos are judged by file data only")
        return None
    try:
        return TruFor(model_dir)
    except Exception as exc:  # start without it rather than not at all
        logger.warning("TruFor not loaded: %s", exc)
        return None


if __name__ == "__main__":
    download()
    print(f"TruFor is ready in {MODEL_DIR}")
