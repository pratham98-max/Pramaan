"""Deterministic seeding helpers for training and evaluation."""

from __future__ import annotations

import os
import random


def set_seed(seed: int = 42) -> None:
    """Seed Python, NumPy, and PyTorch (when installed) for reproducible runs.

    Args:
        seed: Non-negative integer random seed.
    """
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)

    try:
        import numpy as np

        np.random.seed(seed)
    except ImportError:
        pass

    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
            torch.backends.cudnn.deterministic = True
            torch.backends.cudnn.benchmark = False
    except ImportError:
        pass
