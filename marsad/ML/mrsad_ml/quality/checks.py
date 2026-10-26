"""Face quality: measurements from a detected face, and a verdict against `QualityConfig`.

Every measurement is cheap (no model): it reuses the crop and the landmarks MTCNN already
produced.

* **sharpness**: variance of the Laplacian of the grey crop — low means blurred;
* **brightness** and **contrast**: mean and standard deviation of the grey crop (0-255);
* **face size**: the shorter side of the detected box, in the original image's pixels;
* **yaw**: how far the nose sits from the midpoint of the eyes, as a fraction of the distance
  between the eyes (0 facing the camera; around 0.5 and beyond, turned well away);
* **roll**: the angle of the line through the eyes, in degrees;
* **probability**: the detector's own confidence.

Numpy only at runtime (the crop is read through `.detach().cpu().numpy()`), so the API process can
import the reason codes and `ADVICE` without pulling in torch.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from mrsad_ml.config import QualityConfig

if TYPE_CHECKING:
    from torch import Tensor

#: Reason codes, in the order they are checked. The backend maps them onto its own messages.
TOO_SMALL = "too_small"
TOO_BLURRY = "too_blurry"
TOO_DARK = "too_dark"
TOO_BRIGHT = "too_bright"
LOW_CONTRAST = "low_contrast"
TURNED_AWAY = "turned_away"
TILTED = "tilted"
UNSURE_FACE = "unsure_face"

#: What each reason asks the director to do, in plain words.
ADVICE = {
    TOO_SMALL: "The face is too small in this photo; take it closer.",
    TOO_BLURRY: "This photo is blurred; hold the camera still and retake it.",
    TOO_DARK: "This photo is too dark; retake it in better light.",
    TOO_BRIGHT: "This photo is overexposed; retake it away from direct light.",
    LOW_CONTRAST: "This photo is washed out; retake it in even light.",
    TURNED_AWAY: "The face is turned away; ask the student to face the camera.",
    TILTED: "The head is tilted; ask the student to hold it upright.",
    UNSURE_FACE: "The detector is not sure this is a clear face; retake it.",
}


@dataclass(frozen=True)
class FaceQuality:
    sharpness: float
    brightness: float
    contrast: float
    face_size: float
    yaw: float
    roll: float
    probability: float


@dataclass(frozen=True)
class QualityVerdict:
    quality: FaceQuality
    #: Empty when the face passes; otherwise the reason codes above, in check order.
    reasons: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.reasons


def _grey(crop: Tensor) -> np.ndarray:
    rgb = crop.detach().cpu().numpy().astype(np.float64)  # (3, H, W), 0-255
    grey: np.ndarray = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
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


def judge(quality: FaceQuality, config: QualityConfig) -> QualityVerdict:
    reasons: list[str] = []
    if quality.face_size < config.min_face_size:
        reasons.append(TOO_SMALL)
    if quality.sharpness < config.min_sharpness:
        reasons.append(TOO_BLURRY)
    if quality.brightness < config.min_brightness:
        reasons.append(TOO_DARK)
    if quality.brightness > config.max_brightness:
        reasons.append(TOO_BRIGHT)
    if quality.contrast < config.min_contrast:
        reasons.append(LOW_CONTRAST)
    if quality.yaw > config.max_yaw:
        reasons.append(TURNED_AWAY)
    if abs(quality.roll) > config.max_roll_degrees:
        reasons.append(TILTED)
    if quality.probability < config.min_probability:
        reasons.append(UNSURE_FACE)
    return QualityVerdict(quality, tuple(reasons))
