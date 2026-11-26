from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

from mrsad_ml.recognition.domain.face_quality import FaceQuality

if TYPE_CHECKING:
    from torch import Tensor

BT601_LUMA = (0.299, 0.587, 0.114)


def _grey(crop: Tensor) -> np.ndarray:
    rgb = crop.detach().cpu().numpy().astype(np.float64)
    red, green, blue = BT601_LUMA
    grey: np.ndarray = red * rgb[0] + green * rgb[1] + blue * rgb[2]
    return grey


def _laplacian_variance(grey: np.ndarray) -> float:
    centre = grey[1:-1, 1:-1]
    laplacian = grey[:-2, 1:-1] + grey[2:, 1:-1] + grey[1:-1, :-2] + grey[1:-1, 2:] - 4 * centre
    return float(laplacian.var())


def measure(
    crop: Tensor,
    box: tuple[float, float, float, float],
    landmarks: tuple[tuple[float, float], ...] | None,
    probability: float,
) -> FaceQuality:
    grey = _grey(crop)
    yaw = roll = 0.0
    if landmarks and len(landmarks) >= 3:
        (lx, ly), (rx, ry), (nx, _) = landmarks[0], landmarks[1], landmarks[2]
        eye_distance = math.hypot(rx - lx, ry - ly) or 1.0
        yaw = abs(nx - (lx + rx) / 2) / eye_distance
        roll = math.degrees(math.atan2(ry - ly, rx - lx))
    return FaceQuality(
        sharpness=_laplacian_variance(grey),
        brightness=float(grey.mean()),
        contrast=float(grey.std()),
        face_size=float(min(box[2] - box[0], box[3] - box[1])),
        yaw=yaw,
        roll=roll,
        probability=probability,
    )
