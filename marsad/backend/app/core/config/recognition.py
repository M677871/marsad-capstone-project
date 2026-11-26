from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class RecognitionSettings(BaseSettings):
    """Face recognition: the model, MTCNN, the matching thresholds, duplicates and twins."""

    face_checkpoint_path: Path | None = None
    face_checkpoint_source: Literal["finetuned", "vggface2"] = "vggface2"
    inference_workers: int = Field(default=1, ge=1)
    inference_torch_threads: int = Field(default=2, ge=0)
    inference_timeout_seconds: float = Field(default=120.0, gt=0)
    inference_warmup: bool = True
    inference_multi_face_channels_last: bool = True

    mtcnn_margin: int = Field(default=20, ge=0)
    mtcnn_min_face_size: int = Field(default=40, ge=10)
    mtcnn_min_probability: float = Field(default=0.95, ge=0.0, le=1.0)

    match_accept: float = Field(default=0.47, ge=0.0, le=1.0)
    match_review: float = Field(default=0.39, ge=0.0, le=1.0)
    match_margin: float = Field(default=0.05, ge=0.0, le=1.0)
    match_combine: Literal["max", "mean", "centroid"] = "max"
    match_two_photo_agreement: bool = True
    match_auto_mark_level: float | None = Field(default=0.70, ge=0.0, le=1.0)
    duplicate_same_image_similarity: float = Field(default=0.97, ge=0.0, le=1.0)
    duplicate_likely_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    duplicate_possible_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    twin_review_margin: float = Field(default=0.10, ge=0.0, le=1.0)
    confirm_k: int = Field(default=3, ge=1)
    suggestion_dismiss_for_session: bool = True
    confirm_window_seconds: float = Field(default=10.0, gt=0)

    @field_validator(
        "duplicate_likely_similarity",
        "duplicate_possible_similarity",
        "match_auto_mark_level",
        mode="before",
    )
    @classmethod
    def _empty_means_unset(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value


class EnrollmentSettings(BaseSettings):
    """Enrollment (spec §4.3): photos are held in memory only, never written anywhere."""

    enroll_min_photos: int = Field(default=3, ge=1)
    enroll_max_photos: int = Field(default=5, ge=1)
    enroll_consistency: float = Field(default=0.60, ge=0.0, le=1.0)
    enroll_max_photo_bytes: int = Field(default=8 * 1024 * 1024, gt=0)
    enroll_quality_gate: bool = False
