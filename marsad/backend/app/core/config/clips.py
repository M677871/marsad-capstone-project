"""Settings group: evidence clips."""

from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings

from app.core.config.constants import BACKEND_DIR


class ClipSettings(BaseSettings):
    """Evidence clips of flagged proctoring moments, and their retention."""

    # --- Evidence clips (proctoring; features/proctoring/clips) ---------------------------------
    # When an event fires, a short video of that moment is kept for the instructor to watch before
    # confirming or dismissing it. Frames from moments nobody flagged are never written anywhere.
    clip_enabled: bool = True
    # "zone" crops to the flagged student's seat plus a margin, so the neighbours are not recorded
    # needlessly; "full" keeps the whole camera frame. A flag with no seat is always full frame.
    clip_scope: Literal["zone", "full"] = "zone"
    clip_pre_roll_seconds: float = Field(default=5.0, ge=0, le=60)
    clip_post_roll_seconds: float = Field(default=5.0, ge=0, le=60)
    #: The hard cap on one clip, however long the condition lasts.
    clip_max_seconds: float = Field(default=45.0, gt=0, le=600)
    #: Extra seconds the per-camera frame buffer keeps beyond pre-roll + the longest persistence
    #: threshold, so a condition confirmed late still has its whole pre-roll.
    clip_buffer_margin_seconds: float = Field(default=3.0, ge=0, le=60)
    #: Memory ceiling per camera buffer (and per clip being recorded), whatever the frame size.
    clip_buffer_max_megabytes: int = Field(default=64, ge=1, le=4096)
    #: How much of the seat zone's own width/height is added on each side of a zone crop.
    clip_zone_margin: float = Field(default=0.5, ge=0.0, le=4.0)
    #: The clip's constant frame rate. The camera page sends ~1-6 frames a second, so 5 keeps
    #: every real frame without decoding each one many times over (docs/PROGRESS.md, clips).
    clip_fps: int = Field(default=5, ge=1, le=30)
    #: Where clips are kept. Git-ignored; a relative path is resolved against marsad/backend.
    clip_storage_dir: Path = Path("var/clips")
    #: An ffmpeg binary to use instead of the one the pinned imageio-ffmpeg package ships.
    clip_ffmpeg_path: Path | None = None
    clip_encoder_preset: Literal[
        "ultrafast", "superfast", "veryfast", "faster", "fast", "medium"
    ] = "veryfast"
    clip_encoder_crf: int = Field(default=28, ge=0, le=51)
    clip_encode_timeout_seconds: float = Field(default=120.0, gt=0)
    # Retention. DEFAULTS PROPOSED BY THE TEAM, NOT YET SIGNED OFF BY THE UNIVERSITY: a dismissed
    # flag's clip is deleted 7 days after the dismissal; a confirmed flag's 90 days after the
    # confirmation; an unreviewed flag's 90 days after it was recorded.
    clip_retention_dismissed_days: int = Field(default=7, ge=0)
    clip_retention_kept_days: int = Field(default=90, ge=0)
    #: How often the scheduled purge runs. 0 disables it (tests call the purge directly).
    clip_purge_interval_seconds: float = Field(default=3600.0, ge=0)

    @field_validator("clip_ffmpeg_path", "clip_storage_dir", mode="before")
    @classmethod
    def _blank_path_is_unset(cls, value: object, info: ValidationInfo) -> object:
        """`CLIP_FFMPEG_PATH=` (as copied from .env.example) means "not set", not the current
        directory — which is what an empty string becomes as a Path."""
        if isinstance(value, str) and not value.strip():
            return None if info.field_name == "clip_ffmpeg_path" else "var/clips"
        return value

    @field_validator("clip_storage_dir")
    @classmethod
    def _anchor_clip_dir(cls, value: Path) -> Path:
        """A relative CLIP_STORAGE_DIR means marsad/backend/<it>, wherever uvicorn was started.

        Resolving against the working directory would put a student's video wherever somebody
        happened to launch the API from — possibly outside the git-ignored folder.
        """
        return value if value.is_absolute() else BACKEND_DIR / value
