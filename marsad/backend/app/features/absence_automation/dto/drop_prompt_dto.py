"""Drop decision prompts and their answers (spec §4.6)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.dto import APIModel, SessionCourse
from app.core.enums import DropPromptStatus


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
