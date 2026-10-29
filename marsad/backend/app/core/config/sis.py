"""Settings group: the SIS integration."""

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings

from app.core.config.constants import DEFAULT_SIS_BASE_URL


class SISSettings(BaseSettings):
    """The mock SIS integration (used only by app/core/sis_client)."""

    # Mock SIS integration — used only by app/core/sis_client.py
    sis_base_url: str = DEFAULT_SIS_BASE_URL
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

    @field_validator("sis_base_url")
    @classmethod
    def _http_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("SIS_BASE_URL must be an http(s) URL")
        return value.rstrip("/")
