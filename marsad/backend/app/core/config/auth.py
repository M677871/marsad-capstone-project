"""Settings groups: the Platform Admin login and camera pairing."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings


class AdminAuthSettings(BaseSettings):
    """The Platform Admin's own login (the one local-account exception)."""

    # Platform Admin (the one local-account exception)
    admin_jwt_secret: SecretStr
    admin_jwt_ttl_seconds: int = Field(default=8 * 3600, gt=0)
    admin_login_max_failures: int = Field(default=5, ge=1)
    admin_login_window_seconds: int = Field(default=300, ge=1)
    bcrypt_rounds: int = Field(default=12, ge=4, le=15)


class CameraPairingSettings(BaseSettings):
    """Unauthenticated camera pairing: failed attempts are capped per client."""

    # Unauthenticated camera pairing (POST /api/exams/pair and the camera_code socket message):
    # each attempt costs a bcrypt check per live code, so failed attempts are capped per client.
    camera_pair_max_failures: int = Field(default=10, ge=1)
    camera_pair_window_seconds: int = Field(default=600, ge=1)
