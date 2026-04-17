"""Deterministic seeding utilities."""

from __future__ import annotations

import os
import random
from typing import Any

try:
    import numpy as np
except ImportError:  # pragma: no cover - optional at import time
    np = None  # type: ignore[assignment]

try:
    import torch
except ImportError:  # pragma: no cover - optional at import time
    torch = None  # type: ignore[assignment]

try:
    from monai.utils import set_determinism as monai_set_determinism
except ImportError:  # pragma: no cover - optional at import time
    monai_set_determinism = None


def seed_everything(seed: int, deterministic_torch: bool = True) -> None:
    """Seed Python, NumPy, PyTorch, and MONAI when available."""

    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    if np is not None:
        np.random.seed(seed)

    if monai_set_determinism is not None:
        monai_set_determinism(seed=seed)

    if torch is None:
        return

    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    if deterministic_torch:
        torch.use_deterministic_algorithms(True, warn_only=True)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False


def _keep_typecheckers_happy(_: Any = torch) -> None:
    """Anchor optional imports for static analysis without affecting runtime."""

    return None
