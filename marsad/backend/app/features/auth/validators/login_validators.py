from __future__ import annotations

from typing import TYPE_CHECKING

from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.admin import PlatformAdmin


def require_admitted(admitted: bool, retry_after_seconds: int) -> None:
    """The failure limiter's answer, given before the password is checked (D-SEC-1)."""
    if not admitted:
        raise APIError(
            429,
            "too_many_attempts",
            "Too many failed login attempts. Try again later.",
            headers={"Retry-After": str(retry_after_seconds)},
        )


def verified_admin(admin: PlatformAdmin | None, password_valid: bool) -> PlatformAdmin:
    """One answer for an unknown email and a wrong password."""
    if admin is None or not password_valid:
        raise APIError(401, "invalid_credentials", "Invalid email or password")
    return admin
