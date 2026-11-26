from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class QualityConfig:
    enabled: bool = False
    min_face_size: float = 60.0
    min_sharpness: float = 4.0
    min_brightness: float = 45.0
    max_brightness: float = 190.0
    min_contrast: float = 18.0
    max_yaw: float = 0.6
    max_roll_degrees: float = 25.0
    min_probability: float = 0.98
