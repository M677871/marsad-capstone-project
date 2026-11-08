"""Batching crops into one tensor, so a frame is embedded in a single forward pass."""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch

if TYPE_CHECKING:
    from torch import Tensor

    from mrsad_ml.recognition.domain.detected_face import DetectedFace


def stack(faces: list[DetectedFace]) -> Tensor:
    """Batch crops into one (N, 3, 160, 160) tensor so a frame is embedded in a single pass."""
    return torch.stack([face.crop for face in faces])
