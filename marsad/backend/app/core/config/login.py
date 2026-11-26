from pydantic import Field
from pydantic_settings import BaseSettings


class LoginSettings(BaseSettings):
    """The one-page login's protections (docs/backend.md)."""

    login_max_failures_per_identifier: int = Field(default=5, ge=1)
    login_max_failures_per_client: int = Field(default=30, ge=1)
    login_window_seconds: int = Field(default=900, ge=1)
    login_failure_min_seconds: float = Field(default=1.0, ge=0.0, le=10.0)
