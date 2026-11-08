"""Five-point alignment: rotate, scale and shift a face so its landmarks sit on a template.

The templates are in `config/alignment_templates.py`; the transform is the least-squares
similarity (`preprocessing/similarity_transform.py`). This module is the warp itself, with PIL.

**Changes every stored vector**: a pipeline using it has its own `model_version`
(`versioning/`, `derived_version` with `alignment_tag`).
"""

from __future__ import annotations

import numpy as np
import torch
from PIL import Image
from torch import Tensor

from mrsad_ml.recognition.config.alignment_templates import TEMPLATE
from mrsad_ml.recognition.config.model_facts import IMAGE_SIZE
from mrsad_ml.recognition.preprocessing.similarity_transform import similarity_transform


def align(
    image: Image.Image, landmarks: tuple[tuple[float, float], ...], template: np.ndarray = TEMPLATE
) -> Tensor:
    """The aligned 160x160 crop, as the embedder expects it: (3, 160, 160) float, values 0-255."""
    forward = similarity_transform(np.asarray(landmarks, dtype=np.float64), template)
    # PIL wants the inverse map (output pixel -> input pixel).
    inverse = np.linalg.inv(np.vstack([forward, [0.0, 0.0, 1.0]]))[:2]
    warped = image.convert("RGB").transform(
        (IMAGE_SIZE, IMAGE_SIZE),
        Image.Transform.AFFINE,
        inverse.flatten().tolist(),
        Image.Resampling.BILINEAR,
    )
    return torch.from_numpy(np.asarray(warped, dtype=np.float32).copy()).permute(2, 0, 1)
