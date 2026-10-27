"""Request and response models of absence automation."""

from app.features.absence_automation.dto.automation_config_dto import (
    AutomationConfigResponse,
    AutomationConfigUpdate,
)
from app.features.absence_automation.dto.drop_prompt_dto import (
    DropDecisionRequest,
    DropDecisionResponse,
    DropPromptResponse,
)

__all__ = [
    "AutomationConfigResponse",
    "AutomationConfigUpdate",
    "DropDecisionRequest",
    "DropDecisionResponse",
    "DropPromptResponse",
]
