"""Application settings, loaded from environment variables / `.env` (see `.env.example`).

One `Settings` with every setting as a flat attribute, composed from the typed groups beside this
module. Pydantic orders fields from the last base class to the first, so the groups are listed in
reverse: the fields keep the order they have always had.
"""

from functools import lru_cache
from typing import Self

from pydantic import SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import SettingsConfigDict

from app.core.config.auth import AdminAuthSettings, CameraPairingSettings
from app.core.config.clips import ClipSettings
from app.core.config.constants import MIN_SECRET_LENGTH
from app.core.config.cors import CORSSettings
from app.core.config.database import DatabaseSettings
from app.core.config.login import LoginSettings
from app.core.config.notifications import NotificationSettings
from app.core.config.proctoring import ProctoringSettings
from app.core.config.recognition import EnrollmentSettings, RecognitionSettings
from app.core.config.runtime import RuntimeSettings, TickerSettings
from app.core.config.sis import SISSettings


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
    """The settings cannot be loaded. Names the variables and the problem, never a value."""


def _describe(error: ValidationError) -> str:
    problems = []
    for problem in error.errors(include_input=False, include_url=False):
        name = ".".join(str(part) for part in problem["loc"]).upper() or "SETTINGS"
        if problem["type"] == "missing":
            problems.append(f"{name} is not set")
        else:
            problems.append(f"{name} is invalid: {problem['msg']}")
    return (
        "Mrsad cannot start: "
        + "; ".join(problems)
        + ". Set it in marsad/backend/.env (every variable is documented in .env.example)."
    )


@lru_cache
def get_settings() -> Settings:
    # Required values (database URL, secrets) come from the environment / .env. A problem is
    # reported by name only: pydantic's own message would print the rejected value.
    try:
        return Settings()
    except ValidationError as error:
        raise ConfigurationError(_describe(error)) from None
