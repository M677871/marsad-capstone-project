"""Depends() providers of the identity feature."""

from app.features.identity.dependencies.branding_dependencies import get_branding_service
from app.features.identity.dependencies.login_dependencies import (
    get_dummy_password_hash,
    get_login_limiters,
    get_sis_login_client,
)

__all__ = [
    "get_branding_service",
    "get_dummy_password_hash",
    "get_login_limiters",
    "get_sis_login_client",
]
