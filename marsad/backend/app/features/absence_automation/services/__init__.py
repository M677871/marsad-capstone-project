"""Absence automation's rules: the §4.6 state machine, the drop decisions, the thresholds."""

from app.features.absence_automation.services import (
    automation_config_service,
    drop_decision_service,
    drop_prompt_service,
    state_machine,
)

__all__ = [
    "automation_config_service",
    "drop_decision_service",
    "drop_prompt_service",
    "state_machine",
]
