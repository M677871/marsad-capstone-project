from __future__ import annotations

from pathlib import Path

import torch

from mrsad_ml.recognition.config.model_facts import VGGFACE2_WEIGHTS_FILE


def vggface2_cache_path() -> Path | None:
    """Where facenet-pytorch cached the stock weights, so they get a real `model_version`."""
    candidates = [
        Path(torch.hub.get_dir()) / "checkpoints" / VGGFACE2_WEIGHTS_FILE,
        Path.home() / ".cache" / "torch" / "checkpoints" / VGGFACE2_WEIGHTS_FILE,
    ]
    return next((path for path in candidates if path.is_file()), None)
