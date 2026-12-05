from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from pydantic import Field

from app.shared.dto import APIModel

if TYPE_CHECKING:
    pass


class FlagIncidentRequest(APIModel):
    student_id: uuid.UUID | None = None
    camera_id: str | None = Field(default=None, min_length=1, max_length=64)
    note: str | None = Field(default=None, max_length=500)


class CameraFeedResponse(APIModel):
    """A camera streaming into this exam right now, so an instructor can flag it."""

    camera_id: str
    label: str
