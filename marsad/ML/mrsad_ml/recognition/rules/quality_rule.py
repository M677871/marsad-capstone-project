"""The enrollment quality verdict: a face's measurements against `QualityConfig`, with every reason
that applies, in check order. Off unless the backend's ENROLL_QUALITY_GATE turns it on.
"""

from __future__ import annotations

from mrsad_ml.recognition.config.quality_config import QualityConfig
from mrsad_ml.recognition.domain.face_quality import FaceQuality, QualityVerdict
from mrsad_ml.recognition.domain.quality_reasons import (
    LOW_CONTRAST,
    TILTED,
    TOO_BLURRY,
    TOO_BRIGHT,
    TOO_DARK,
    TOO_SMALL,
    TURNED_AWAY,
    UNSURE_FACE,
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
