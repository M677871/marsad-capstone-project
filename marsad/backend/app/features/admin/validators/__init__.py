"""Validation rules of the Platform Admin feature (pure functions)."""

from app.features.admin.validators.university_validators import (
    check_timezone,
    is_valid_timezone,
    require_an_update,
)

__all__ = ["check_timezone", "is_valid_timezone", "require_an_update"]
