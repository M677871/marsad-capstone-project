"""Absence automation (spec §4.6): thresholds, the state machine, drop decisions.

What other code may use: the router, the three tables, the state machine (the one absence count
and run_for_absence) and the decision module (publish_prompt). Loaded on first use, because
attendance and proctoring use this feature while its state machine reads their tables.
"""

from typing import TYPE_CHECKING

from app.core.surface import lazy_exports

if TYPE_CHECKING:
    from app.features.absence_automation.models import (
        AbsenceAutomationConfig as AbsenceAutomationConfig,
    )
    from app.features.absence_automation.models import (
        AbsenceAutomationState as AbsenceAutomationState,
    )
    from app.features.absence_automation.models import DropDecisionPrompt as DropDecisionPrompt
    from app.features.absence_automation.routes import router as router
    from app.features.absence_automation.services import (
        drop_decision_service as drop_decision_service,
    )
    from app.features.absence_automation.services import state_machine as state_machine

__all__ = [
    "AbsenceAutomationConfig",
    "AbsenceAutomationState",
    "DropDecisionPrompt",
    "drop_decision_service",
    "router",
    "state_machine",
]

__getattr__ = lazy_exports(
    globals(),
    {
        "AbsenceAutomationConfig": "app.features.absence_automation.models:AbsenceAutomationConfig",
        "AbsenceAutomationState": "app.features.absence_automation.models:AbsenceAutomationState",
        "DropDecisionPrompt": "app.features.absence_automation.models:DropDecisionPrompt",
        "drop_decision_service": "app.features.absence_automation.services.drop_decision_service",
        "router": "app.features.absence_automation.routes:router",
        "state_machine": "app.features.absence_automation.services.state_machine",
    },
)
