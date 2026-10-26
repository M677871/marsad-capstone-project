"""Absence automation (spec §4.6)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from app.core.enums import DropPromptStatus
from app.core.schemas import APIModel, SessionCourse


class AutomationConfigResponse(APIModel):
    course: SessionCourse
    warning_threshold: int
    drop_threshold: int
    re_ask_interval: int
    #: True when nobody has configured this course and the spec's defaults are in force.
    is_default: bool
    updated_by: str | None
    updated_at: datetime | None


class AutomationConfigUpdate(APIModel):
    warning_threshold: int = Field(ge=1, le=100)
    drop_threshold: int = Field(ge=1, le=100)
    re_ask_interval: int = Field(ge=1, le=100)

    @model_validator(mode="after")
    def _drop_after_warning(self) -> "AutomationConfigUpdate":
        if self.drop_threshold < self.warning_threshold:
            raise ValueError("drop_threshold must not be below warning_threshold")
        return self


class DropPromptResponse(APIModel):
    """The in-platform decision an instructor has to make. Never emailed (spec §4.6)."""

    id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    student_number: str
    course: SessionCourse
    section_id: uuid.UUID
    section_name: str
    absence_count: int
    status: DropPromptStatus
    #: The exact question, in the spec's wording.
    message: str
    last_error: str | None
    created_at: datetime


class DropDecisionRequest(APIModel):
    decision: Literal["yes", "no"]
    reason: str | None = Field(default=None, max_length=500)


class DropDecisionResponse(APIModel):
    prompt: DropPromptResponse
    dropped: bool
    #: What was queued as a result; delivery status appears in the notifications log.
    notifications_queued: int
