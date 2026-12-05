from datetime import datetime

from pydantic import Field, model_validator

from app.features.absence_automation.validators import require_drop_not_below_warning
from app.features.reference import SessionCourse
from app.shared.dto import APIModel


class AutomationConfigResponse(APIModel):
    course: SessionCourse
    warning_threshold: int
    drop_threshold: int
    re_ask_interval: int
    is_default: bool
    updated_by: str | None
    updated_at: datetime | None


class AutomationConfigUpdate(APIModel):
    warning_threshold: int = Field(ge=1, le=100)
    drop_threshold: int = Field(ge=1, le=100)
    re_ask_interval: int = Field(ge=1, le=100)

    @model_validator(mode="after")
    def _drop_after_warning(self) -> "AutomationConfigUpdate":
        require_drop_not_below_warning(self.warning_threshold, self.drop_threshold)
        return self
