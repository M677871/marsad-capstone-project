"""Validation rules of absence automation (pure functions)."""

from app.features.absence_automation.validators.threshold_validators import (
    require_drop_not_below_warning,
)

__all__ = ["require_drop_not_below_warning"]
