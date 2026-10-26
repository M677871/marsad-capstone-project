"""Application settings, loaded from environment variables / `.env` (see `.env.example`)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

MIN_SECRET_LENGTH = 32
#: marsad/backend — what relative paths in settings are resolved against.
BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"

    # Database (PostgreSQL + pgvector, async driver)
    database_url: str
    database_echo: bool = False

    # Mock SIS integration — used only by app/core/sis_client.py
    sis_base_url: str = "http://localhost:4000"
    sis_service_key: SecretStr
    sis_jwt_issuer: str = "mrsad-mock-sis"
    sis_jwt_audience: str = "mrsad"
    sis_timeout_seconds: float = Field(default=10.0, gt=0)
    sis_max_concurrent_requests: int = Field(default=8, ge=1)
    sis_public_key_ttl_seconds: int = Field(default=3600, ge=0)
    sis_public_key_refetch_min_seconds: int = Field(default=30, ge=0)
    sis_sync_interval_minutes: int = Field(default=15, ge=0)  # 0 disables periodic sync
    sis_lazy_sync_min_interval_seconds: int = Field(default=30, ge=0)
    branding_cache_seconds: int = Field(default=300, ge=0)

    # Platform Admin (the one local-account exception)
    admin_jwt_secret: SecretStr
    admin_jwt_ttl_seconds: int = Field(default=8 * 3600, gt=0)
    admin_login_max_failures: int = Field(default=5, ge=1)
    admin_login_window_seconds: int = Field(default=300, ge=1)
    bcrypt_rounds: int = Field(default=12, ge=4, le=15)

    # Browser origins allowed to call the API and open its WebSockets (comma-separated in the
    # environment). Exact origins only: see _exact_origins.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5174"]

    # Unauthenticated camera pairing (POST /api/exams/pair and the camera_code socket message):
    # each attempt costs a bcrypt check per live code, so failed attempts are capped per client.
    camera_pair_max_failures: int = Field(default=10, ge=1)
    camera_pair_window_seconds: int = Field(default=600, ge=1)

    # --- Face recognition (Phase 5) ---------------------------------------------------------
    # The checkpoint is gitignored, so this path is empty in a fresh clone and the ML endpoints
    # answer 503 with the reason rather than pretending to work.
    # Only needed when face_checkpoint_source is "finetuned"; "vggface2" reads torch's hub cache.
    face_checkpoint_path: Path | None = None
    # D-ML-7, decided by the team after the Phase 5 aligned evaluation: stock VGGFace2 beat the
    # fine-tuned checkpoint on every measure (93.4% vs 53.3% of genuine faces recognised at a
    # strict false-accept rate). Changing this invalidates every stored embedding — see
    # docs/ML_EVALUATION.md and the re-enrollment rule in marsad/CLAUDE.md.
    face_checkpoint_source: Literal["finetuned", "vggface2"] = "vggface2"
    inference_workers: int = Field(default=1, ge=1)
    inference_torch_threads: int = Field(default=2, ge=0)  # 0 = let torch decide
    inference_timeout_seconds: float = Field(default=120.0, gt=0)
    # Load the models at startup so a bad checkpoint is discovered then, not on first use.
    inference_warmup: bool = True

    # MTCNN detection/alignment. Defaults calibrated in Phase 5 (docs/ML_EVALUATION.md).
    mtcnn_margin: int = Field(default=20, ge=0)
    mtcnn_min_face_size: int = Field(default=40, ge=10)
    mtcnn_min_probability: float = Field(default=0.95, ge=0.0, le=1.0)

    # Matching thresholds (cosine similarity), calibrated from the aligned LFW evaluation
    # (docs/ML_EVALUATION.md). These are STOCK VGGFace2's measured FAR = 0.1% and FAR = 1%
    # operating points; the fine-tuned checkpoint would need 0.55 / 0.43 instead. The numbers
    # are not transferable between models.
    # Re-measured on 12.4 million impostor pairs (docs/ML_PIPELINE.md, 2026-10-14): 0.47 is
    # FAR 0.48% and 0.39 is FAR 1.5% per comparison; the FAR = 0.1% point is 0.563. Kept, because
    # every stricter setting measured costs genuine students; the trade-offs are recorded there.
    match_accept: float = Field(default=0.47, ge=0.0, le=1.0)
    match_review: float = Field(default=0.39, ge=0.0, le=1.0)
    match_margin: float = Field(default=0.05, ge=0.0, le=1.0)
    # How a student's several enrollment photos become one score: "max" (their best photo),
    # "mean" (the average similarity) or "centroid". The thresholds above are calibrated for one
    # rule and do not carry over to another (docs/ML_PIPELINE.md, R-COMBINE).
    match_combine: Literal["max", "mean", "centroid"] = "max"
    # One face, one identity (ARCHITECTURE.md §5.9). A new enrollment photo this similar to
    # another student's is the same photograph: refused, no override. Tiers 2 and 3 reuse
    # MATCH_ACCEPT and MATCH_REVIEW. Calibrated in docs/ML_PIPELINE.md §7.
    duplicate_same_image_similarity: float = Field(default=0.97, ge=0.0, le=1.0)
    # Tier 2 ("likely the same person", blocked) and tier 3 ("possible match", asked). Unset, they
    # are MATCH_ACCEPT and MATCH_REVIEW. Those suit one face against a roster; against a whole
    # university they flag many different people (ARCHITECTURE.md §5.9: at 0.47, 98% of
    # enrollments in a 530-student LFW university). A team decision: see .env.example.
    duplicate_likely_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    duplicate_possible_similarity: float | None = Field(default=None, ge=0.0, le=1.0)
    # Students a director confirmed are different people (twins): when they are a frame's best
    # two candidates and lead by less than this, the face goes to the instructor instead of being
    # marked. 0 turns the rule off.
    twin_review_margin: float = Field(default=0.10, ge=0.0, le=1.0)
    confirm_k: int = Field(default=3, ge=1)
    confirm_window_seconds: float = Field(default=10.0, gt=0)

    # --- Notifications (Phase 7) ---------------------------------------------------------------
    # Both channels are OFF until credentials are supplied. Nothing is ever reported as sent
    # when it was not: a missing setting produces a `failed` row naming what is missing.
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""
    smtp_starttls: bool = True
    smtp_timeout_seconds: float = Field(default=20.0, gt=0)

    twilio_account_sid: str = ""
    twilio_auth_token: SecretStr = SecretStr("")
    # The Twilio WhatsApp sender, in E.164 (the "whatsapp:" prefix is added for you).
    twilio_whatsapp_from: str = ""
    twilio_timeout_seconds: float = Field(default=20.0, gt=0)

    # --- Exam proctoring (Phase 8) ---------------------------------------------------------
    # Stock pretrained YOLO (D-ML-4, AGPL-3.0). Downloaded once on first use; nothing is trained.
    yolo_weights: str = "yolo11n.pt"
    yolo_image_size: int = Field(default=640, ge=320, le=1280)
    yolo_person_confidence: float = Field(default=0.35, ge=0.0, le=1.0)
    # Lower than people: phones are small and half-hidden, and a missed one costs more than a
    # calculator shown to an instructor for a second.
    yolo_phone_confidence: float = Field(default=0.25, ge=0.0, le=1.0)

    # How long each §4.5 condition must HOLD before it is worth telling anyone. Seconds, not
    # frames: the frame rate depends on how full the room is.
    # Long on purpose — students look down to write, and a short value flags the whole hall.
    proctor_face_not_visible_seconds: float = Field(default=25.0, gt=0)
    proctor_multiple_persons_seconds: float = Field(default=6.0, gt=0)
    proctor_phone_seconds: float = Field(default=3.0, gt=0)
    #: Quiet period per (student, condition) after an event closes.
    proctor_cooldown_seconds: float = Field(default=60.0, ge=0)
    #: How long a room-camera pairing code stays usable.
    camera_code_minutes: int = Field(default=180, ge=1)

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

    # Background ticker: closes exam grace windows, and ends attendance sessions and exams whose
    # scheduled end has passed. 0 disables it (tests drive the transitions directly).
    ticker_interval_seconds: float = Field(default=15.0, ge=0)

    # Enrollment (spec §4.3): photos are held in memory only, never written anywhere.
    enroll_min_photos: int = Field(default=3, ge=1)
    enroll_max_photos: int = Field(default=5, ge=1)
    # Measured with stock VGGFace2 on real photographs taken years apart: 0.798 and 0.801.
    # A different person scores about 0.03-0.05, so 0.60 sits well clear of both.
    enroll_consistency: float = Field(default=0.60, ge=0.0, le=1.0)
    enroll_max_photo_bytes: int = Field(default=8 * 1024 * 1024, gt=0)
    # The photo quality gate (mrsad_ml QualityConfig; docs/ML_PIPELINE.md, R-QUALITY): refuse a
    # blurred, dark, overexposed, washed-out, small, tilted or turned-away photo, with a reason
    # the director can act on. Off by default: its thresholds were calibrated on LFW press
    # photographs, so check it against your own enrollment captures before turning it on.
    enroll_quality_gate: bool = False

    @field_validator("database_url")
    @classmethod
    def _async_postgres_url(cls, value: str) -> str:
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use the postgresql+asyncpg:// scheme")
        return value

    @field_validator("sis_base_url")
    @classmethod
    def _http_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("SIS_BASE_URL must be an http(s) URL")
        return value.rstrip("/")

    @field_validator("sis_service_key", "admin_jwt_secret")
    @classmethod
    def _long_secret(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < MIN_SECRET_LENGTH:
            raise ValueError(f"must be at least {MIN_SECRET_LENGTH} characters")
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def _exact_origins(cls, value: list[str]) -> list[str]:
        """Each entry must be exactly `scheme://host[:port]`.

        Two mistakes are easy to make here and both fail silently. `*` makes Starlette allow
        every origin — the opposite of an allowlist. A trailing slash or a path
        (`http://localhost:5174/`) never equals a browser's Origin header, so the real UI would
        be refused with nothing but a CORS error in its console. Better to refuse to start.
        """
        for origin in value:
            if origin == "*":
                raise ValueError("CORS_ORIGINS must list exact origins, not '*'")
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.netloc
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError(
                    f"CORS_ORIGINS entry {origin!r} must be exactly scheme://host[:port], "
                    "with no path or trailing slash"
                )
        return value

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

    @field_validator("duplicate_likely_similarity", "duplicate_possible_similarity", mode="before")
    @classmethod
    def _empty_means_unset(cls, value: object) -> object:
        """`DUPLICATE_LIKELY_SIMILARITY=` (as .env.example leaves it) means "use MATCH_ACCEPT"."""
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def _coherent_ml_settings(self) -> Self:
        if self.match_review > self.match_accept:
            raise ValueError("MATCH_REVIEW must not be above MATCH_ACCEPT")
        likely = (
            self.match_accept
            if self.duplicate_likely_similarity is None
            else self.duplicate_likely_similarity
        )
        possible = (
            self.match_review
            if self.duplicate_possible_similarity is None
            else self.duplicate_possible_similarity
        )
        if not possible <= likely <= self.duplicate_same_image_similarity:
            raise ValueError(
                "the duplicate tiers must be ordered: DUPLICATE_POSSIBLE_SIMILARITY (or "
                "MATCH_REVIEW) <= DUPLICATE_LIKELY_SIMILARITY (or MATCH_ACCEPT) <= "
                "DUPLICATE_SAME_IMAGE_SIMILARITY"
            )
        if self.enroll_min_photos > self.enroll_max_photos:
            raise ValueError("ENROLL_MIN_PHOTOS must not be above ENROLL_MAX_PHOTOS")
        if self.clip_pre_roll_seconds + self.clip_post_roll_seconds >= self.clip_max_seconds:
            raise ValueError(
                "CLIP_MAX_SECONDS must be longer than CLIP_PRE_ROLL_SECONDS + "
                "CLIP_POST_ROLL_SECONDS, or no clip could show the moment itself"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    # Required values (database URL, secrets) come from the environment / .env.
    return Settings()
