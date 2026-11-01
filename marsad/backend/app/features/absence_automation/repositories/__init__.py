"""Every database read of absence automation outside the frozen state machine and decisions."""

from app.features.absence_automation.repositories import (
    automation_config_repository,
    drop_prompt_repository,
    reference_repository,
)

__all__ = ["automation_config_repository", "drop_prompt_repository", "reference_repository"]
