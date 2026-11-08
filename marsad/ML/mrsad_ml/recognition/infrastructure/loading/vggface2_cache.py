"""Where facenet-pytorch caches the stock VGGFace2 weights, so they get a real `model_version`."""

from __future__ import annotations

from pathlib import Path

import torch

from mrsad_ml.recognition.config.model_facts import VGGFACE2_WEIGHTS_FILE


def vggface2_cache_path() -> Path | None:
    """Where facenet-pytorch cached the stock weights, so they get a real `model_version`.

    torch has used both layouts over the years, so both are checked; tests use this too rather
    than guessing a path of their own.
    """
    candidates = [
        Path(torch.hub.get_dir()) / "checkpoints" / VGGFACE2_WEIGHTS_FILE,
        Path.home() / ".cache" / "torch" / "checkpoints" / VGGFACE2_WEIGHTS_FILE,
    ]
    return next((path for path in candidates if path.is_file()), None)
