"""The enrollment photo quality gate's limits (docs/ML_PIPELINE.md, R-QUALITY)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class QualityConfig:
    """The enrollment photo gate (rules/quality_rule.py): refuse a photo, with a reason, when it is
    too poor to stand for a student all semester.

    Calibrated on the benchmark's LFW photographs (docs/ML_PIPELINE.md, R-QUALITY): each bound
    sits below the 0.5th percentile of ordinary photos (above the 99.5th for upper bounds) and
    beyond most of the matching synthetic degradation. It refuses 0.33% of ordinary photos and
    catches 87-100% of blurred, dark, overexposed, washed-out, small and tilted ones. Off unless
    enabled (the backend's ENROLL_QUALITY_GATE): LFW is press photography, not the enrollment
    camera, so the team turns it on after a look at their own captures."""

    enabled: bool = False
    #: Shorter side of the detected face, in the photo's pixels (ordinary: 0.5th pct 75).
    min_face_size: float = 60.0
    #: Variance of the Laplacian of the grey 160x160 crop (ordinary 7.0; blurred, 95th pct 2.4).
    min_sharpness: float = 4.0
    #: Mean grey level of the crop, 0-255 (ordinary 68-173; dark, 95th pct 30; overexposed 214).
    min_brightness: float = 45.0
    max_brightness: float = 190.0
    #: Standard deviation of the grey crop (ordinary 26.5; dark 13 and washed out 16, 95th pct).
    min_contrast: float = 18.0
    #: Nose offset from the eyes' midpoint, as a fraction of the distance between the eyes
    #: (ordinary, 99.5th pct 0.44).
    max_yaw: float = 0.6
    #: Angle of the line through the eyes (ordinary, 99.5th pct 17; tilted 35, 5th pct 28).
    max_roll_degrees: float = 25.0
    #: MTCNN's own confidence (ordinary, 0.5th pct 0.993; detection itself stops at 0.95).
    min_probability: float = 0.98
