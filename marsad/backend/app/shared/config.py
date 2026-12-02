"""Settings: the only reader of the environment. Every variable is documented in .env.example."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import (
    Field,
    SecretStr,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# --- constants -----------------------------------------------------------------------------------

MIN_SECRET_LENGTH = 32
BACKEND_DIR = Path(__file__).resolve().parents[2]

DEFAULT_SIS_BASE_URL = "http://localhost:4000"
DEFAULT_CORS_ORIGINS = ["http://localhost:5174"]


# --- auth ----------------------------------------------------------------------------------------


class AdminAuthSettings(BaseSettings):
    """The Platform Admin's own login (the one local-account exception)."""

    admin_jwt_secret: SecretStr
    admin_jwt_ttl_seconds: int = Field(default=8 * 3600, gt=0)
    admin_login_max_failures: int = Field(default=5, ge=1)
    admin_login_window_seconds: int = Field(default=300, ge=1)
    bcrypt_rounds: int = Field(default=12, ge=4, le=15)


class CameraPairingSettings(BaseSettings):
    """Unauthenticated camera pairing: failed attempts are capped per client."""

    camera_pair_max_failures: int = Field(default=10, ge=1)
    camera_pair_window_seconds: int = Field(default=600, ge=1)


# --- clips ---------------------------------------------------------------------------------------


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


# --- cors ----------------------------------------------------------------------------------------


class CORSSettings(BaseSettings):
    """Browser origins allowed to call the API and open its WebSockets."""

    cors_origins: Annotated[list[str], NoDecode] = DEFAULT_CORS_ORIGINS

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def _exact_origins(cls, value: list[str]) -> list[str]:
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


# --- database ------------------------------------------------------------------------------------


class DatabaseSettings(BaseSettings):
    """PostgreSQL + pgvector, async driver."""

    database_url: str
    database_echo: bool = False

    @field_validator("database_url")
    @classmethod
    def _async_postgres_url(cls, value: str) -> str:
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use the postgresql+asyncpg:// scheme")
        return value


# --- login ---------------------------------------------------------------------------------------


class LoginSettings(BaseSettings):
    """The one-page login's protections (docs/backend.md)."""

    login_max_failures_per_identifier: int = Field(default=5, ge=1)
    login_max_failures_per_client: int = Field(default=30, ge=1)
    login_window_seconds: int = Field(default=900, ge=1)
    login_failure_min_seconds: float = Field(default=1.0, ge=0.0, le=10.0)


# --- notifications -------------------------------------------------------------------------------


class NotificationSettings(BaseSettings):
    """Email (SMTP) and WhatsApp (Twilio)."""

    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""
    smtp_starttls: bool = True
    smtp_timeout_seconds: float = Field(default=20.0, gt=0)

    twilio_account_sid: str = ""
    twilio_auth_token: SecretStr = SecretStr("")
    twilio_whatsapp_from: str = ""
    twilio_timeout_seconds: float = Field(default=20.0, gt=0)


# --- proctoring ----------------------------------------------------------------------------------


class ProctoringSettings(BaseSettings):
    """Exam proctoring: stock YOLO, how long each condition must hold, camera codes."""

    yolo_weights: str = "yolo11n.pt"
    yolo_image_size: int = Field(default=640, ge=320, le=1280)
    yolo_person_confidence: float = Field(default=0.35, ge=0.0, le=1.0)
    yolo_phone_confidence: float = Field(default=0.25, ge=0.0, le=1.0)

    proctor_face_not_visible_seconds: float = Field(default=25.0, gt=0)
    proctor_multiple_persons_seconds: float = Field(default=6.0, gt=0)
    proctor_phone_seconds: float = Field(default=3.0, gt=0)
    proctor_cooldown_seconds: float = Field(default=60.0, ge=0)
    camera_code_minutes: int = Field(default=180, ge=1)


# --- recognition ---------------------------------------------------------------------------------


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


# --- runtime -------------------------------------------------------------------------------------


class RuntimeSettings(BaseSettings):
    """Where the API runs."""

    environment: Literal["development", "test", "production"] = "development"


class TickerSettings(BaseSettings):
    """The background ticker."""

    ticker_interval_seconds: float = Field(default=15.0, ge=0)


# --- sis -----------------------------------------------------------------------------------------


class SISSettings(BaseSettings):
    """The mock SIS integration (used only by app/features/sis)."""

    sis_base_url: str = DEFAULT_SIS_BASE_URL
    sis_service_key: SecretStr
    sis_jwt_issuer: str = "mrsad-mock-sis"
    sis_jwt_audience: str = "mrsad"
    sis_timeout_seconds: float = Field(default=10.0, gt=0)
    sis_max_concurrent_requests: int = Field(default=8, ge=1)
    sis_public_key_ttl_seconds: int = Field(default=3600, ge=0)
    sis_public_key_refetch_min_seconds: int = Field(default=30, ge=0)
    sis_sync_interval_minutes: int = Field(default=15, ge=0)
    sis_lazy_sync_min_interval_seconds: int = Field(default=30, ge=0)
    branding_cache_seconds: int = Field(default=300, ge=0)

    @field_validator("sis_base_url")
    @classmethod
    def _http_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("SIS_BASE_URL must be an http(s) URL")
        return value.rstrip("/")


# --- settings ------------------------------------------------------------------------------------


class Settings(
    LoginSettings,
    EnrollmentSettings,
    TickerSettings,
    ClipSettings,
    ProctoringSettings,
    NotificationSettings,
    RecognitionSettings,
    CameraPairingSettings,
    CORSSettings,
    AdminAuthSettings,
    SISSettings,
    DatabaseSettings,
    RuntimeSettings,
):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("sis_service_key", "admin_jwt_secret")
    @classmethod
    def _long_secret(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < MIN_SECRET_LENGTH:
            raise ValueError(f"must be at least {MIN_SECRET_LENGTH} characters")
        return value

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


class ConfigurationError(RuntimeError):
    """The settings cannot be loaded."""


def _describe(error: ValidationError) -> str:
    problems = []
    for problem in error.errors(include_input=False, include_url=False):
        name = ".".join(str(part) for part in problem["loc"]).upper() or "SETTINGS"
        if problem["type"] == "missing":
            problems.append(f"{name} is not set")
        else:
            problems.append(f"{name} is invalid: {problem['msg']}")
    return (
        "Marsad cannot start: "
        + "; ".join(problems)
        + ". Set it in marsad/backend/.env (every variable is documented in .env.example)."
    )


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as error:
        raise ConfigurationError(_describe(error)) from None
