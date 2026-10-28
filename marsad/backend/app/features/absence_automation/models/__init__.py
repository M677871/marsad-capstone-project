"""Absence automation configuration and state (spec §4.6; state machine in root CLAUDE.md §4)."""

from app.features.absence_automation.models.automation_config import AbsenceAutomationConfig
from app.features.absence_automation.models.automation_state import AbsenceAutomationState
from app.features.absence_automation.models.drop_decision_prompt import DropDecisionPrompt

__all__ = ["AbsenceAutomationConfig", "AbsenceAutomationState", "DropDecisionPrompt"]
