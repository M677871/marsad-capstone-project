"""All configuration: one cached `Settings` (from the environment and `.env`) and the constants."""

from app.core.config.constants import (
    BACKEND_DIR,
    DEFAULT_CORS_ORIGINS,
    DEFAULT_SIS_BASE_URL,
    MIN_SECRET_LENGTH,
)
from app.core.config.settings import ConfigurationError, Settings, get_settings

__all__ = [
    "BACKEND_DIR",
    "DEFAULT_CORS_ORIGINS",
    "DEFAULT_SIS_BASE_URL",
    "MIN_SECRET_LENGTH",
    "ConfigurationError",
    "Settings",
    "get_settings",
]
