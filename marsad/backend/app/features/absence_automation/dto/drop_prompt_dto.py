import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.features.absence_automation.enums.automation_enums import DropPromptStatus
from app.features.reference import SessionCourse
from app.shared.dto import APIModel


class DropPromptResponse(APIModel):
    """The in-platform decision an instructor has to make."""

    id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    student_number: str
    course: SessionCourse
    section_id: uuid.UUID
    section_name: str
    absence_count: int
    status: DropPromptStatus
    message: str
    last_error: str | None
    created_at: datetime


class DropDecisionRequest(APIModel):
    decision: Literal["yes", "no"]
    reason: str | None = Field(default=None, max_length=500)


class DropDecisionResponse(APIModel):
    prompt: DropPromptResponse
    dropped: bool
    notifications_queued: int
