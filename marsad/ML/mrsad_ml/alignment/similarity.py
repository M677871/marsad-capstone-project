"""Five-point similarity alignment: rotate, scale and shift a face so its landmarks sit on a template.

Two templates (x, y per landmark: left eye, right eye, nose tip, left and right mouth corner):

* `TEMPLATE` — the standard layout for a tight 112x112 face crop (the ArcFace reference), scaled
  into a 160x160 crop with a 10-pixel border;
* `MTCNN_TEMPLATE` — where MTCNN's own landmarks sit, on average, in the platform's box crop
  (`evaluation/derive_alignment_template.py`, from LFW photographs the benchmark never uses).
  Aligning to it keeps the framing the VGGFace2 model was trained on and removes only the tilt,
  scale and offset that vary from face to face.

The transform is the least-squares similarity (Umeyama, no reflection).

**Changes every stored vector**: a pipeline using it has its own `model_version`
(`embedding/tta.py`, `derived_version`).
"""

from __future__ import annotations

import numpy as np
import torch
from PIL import Image
from torch import Tensor

from mrsad_ml.config import IMAGE_SIZE

#: The five-point template for a 112x112 tight crop (x, y): left eye, right eye, nose tip,
#: left mouth corner, right mouth corner.
TEMPLATE_112 = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float64,
)
#: The same layout in a 160x160 crop with a 10-pixel border.
BORDER = 10.0
TEMPLATE = TEMPLATE_112 / 112.0 * (IMAGE_SIZE - 2 * BORDER) + BORDER

#: The mean position of MTCNN's landmarks in the platform's 160x160 box crop (margin 20), from
#: 893 single-face LFW photographs outside the benchmark set (evaluation/
#: derive_alignment_template.py, 2026-10-14; per-point spread 4-19 px). The face is larger here
#: than in `TEMPLATE`: 63 px between the eyes, against 44.
MTCNN_TEMPLATE = np.array(
    [
        [51.7362, 65.3315],
        [114.5704, 63.7705],
        [84.3067, 92.3576],
        [57.0485, 116.767],
        [112.8824, 115.4249],
    ],
    dtype=np.float64,
)

#: Template name -> the layout. Each has its own tag, so its vectors get their own model_version.
TEMPLATES = {"arcface": TEMPLATE, "mtcnn": MTCNN_TEMPLATE}

#: Changing the template or the transform means changing this tag (and so the model_version).
ALIGNMENT_TAG = "five-point-v1"


def alignment_tag(template: str) -> str:
    """The model_version tag for vectors made from crops aligned to `template`."""
    return f"{ALIGNMENT_TAG}:{template}"


def similarity_transform(source: np.ndarray, target: np.ndarray) -> np.ndarray:
    """The 2x3 matrix of the least-squares similarity mapping `source` points onto `target`."""
    mean_s, mean_t = source.mean(axis=0), target.mean(axis=0)
    s, t = source - mean_s, target - mean_t
    covariance = t.T @ s / len(source)
    u, singular, vt = np.linalg.svd(covariance)
    d = np.ones(2)
    if np.linalg.det(u) * np.linalg.det(vt) < 0:  # no reflections
        d[-1] = -1
    rotation = u @ np.diag(d) @ vt
    scale = (singular * d).sum() / s.var(axis=0).sum()
    translation = mean_t - scale * rotation @ mean_s
    return np.hstack([scale * rotation, translation[:, None]])


def align(
    image: Image.Image, landmarks: tuple[tuple[float, float], ...], template: np.ndarray = TEMPLATE
) -> Tensor:
    """The aligned 160x160 crop, as the embedder expects it: (3, 160, 160) float, values 0-255."""
    forward = similarity_transform(np.asarray(landmarks, dtype=np.float64), template)
    # PIL wants the inverse map (output pixel -> input pixel).
    inverse = np.linalg.inv(np.vstack([forward, [0.0, 0.0, 1.0]]))[:2]
    warped = image.convert("RGB").transform(
        (IMAGE_SIZE, IMAGE_SIZE), Image.Transform.AFFINE, inverse.flatten().tolist(), Image.Resampling.BILINEAR
    )
    return torch.from_numpy(np.asarray(warped, dtype=np.float32).copy()).permute(2, 0, 1)
