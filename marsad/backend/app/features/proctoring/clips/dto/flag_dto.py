"""An instructor's "Flag incident", and the cameras an exam can be flagged on."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from pydantic import Field

from app.core.dto import APIModel

if TYPE_CHECKING:
    pass


class FlagIncidentRequest(APIModel):
    """ "Flag incident": a seat (student_id) or a whole camera (camera_id), or a seat on a
    particular camera (both)."""

    student_id: uuid.UUID | None = None
    camera_id: str | None = Field(default=None, min_length=1, max_length=64)
    #: What the instructor saw, for whoever reviews it. Optional.
    note: str | None = Field(default=None, max_length=500)


class CameraFeedResponse(APIModel):
    """A camera streaming into this exam right now, so an instructor can flag it."""

    camera_id: str
    label: str
