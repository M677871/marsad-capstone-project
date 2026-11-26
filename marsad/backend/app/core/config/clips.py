from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings

from app.core.config.constants import BACKEND_DIR


class ClipSettings(BaseSettings):
    """Evidence clips of flagged proctoring moments, and their retention."""

    clip_enabled: bool = True
    clip_scope: Literal["zone", "full"] = "zone"
    clip_pre_roll_seconds: float = Field(default=5.0, ge=0, le=60)
    clip_post_roll_seconds: float = Field(default=5.0, ge=0, le=60)
    clip_max_seconds: float = Field(default=45.0, gt=0, le=600)
    clip_buffer_margin_seconds: float = Field(default=3.0, ge=0, le=60)
    clip_buffer_max_megabytes: int = Field(default=64, ge=1, le=4096)
    clip_zone_margin: float = Field(default=0.5, ge=0.0, le=4.0)
    clip_fps: int = Field(default=5, ge=1, le=30)
    clip_storage_dir: Path = Path("var/clips")
    clip_ffmpeg_path: Path | None = None
    clip_encoder_preset: Literal[
        "ultrafast", "superfast", "veryfast", "faster", "fast", "medium"
    ] = "veryfast"
    clip_encoder_crf: int = Field(default=28, ge=0, le=51)
    clip_encode_timeout_seconds: float = Field(default=120.0, gt=0)
    clip_retention_dismissed_days: int = Field(default=7, ge=0)
    clip_retention_kept_days: int = Field(default=90, ge=0)
    clip_purge_interval_seconds: float = Field(default=3600.0, ge=0)

    @field_validator("clip_ffmpeg_path", "clip_storage_dir", mode="before")
    @classmethod
    def _blank_path_is_unset(cls, value: object, info: ValidationInfo) -> object:
        if isinstance(value, str) and not value.strip():
            return None if info.field_name == "clip_ffmpeg_path" else "var/clips"
        return value

    @field_validator("clip_storage_dir")
    @classmethod
    def _anchor_clip_dir(cls, value: Path) -> Path:
        return value if value.is_absolute() else BACKEND_DIR / value
