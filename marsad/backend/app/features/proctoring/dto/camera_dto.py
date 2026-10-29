"""Paired room cameras: issuing, listing and redeeming a pairing code."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import Field

from app.core.dto import APIModel
from app.core.enums import (
    ExamStatus,
)

if TYPE_CHECKING:
    pass


class CameraTokenResponse(APIModel):
    id: uuid.UUID
    label: str
    expires_at: datetime
    created_at: datetime


class IssuedCameraCode(APIModel):
    """The pairing code, returned exactly once — only its hash is stored."""

    code: str
    label: str
    expires_at: datetime


class CameraCodeRequest(APIModel):
    label: str = Field(min_length=1, max_length=100)


class PairCameraRequest(APIModel):
    code: str = Field(min_length=4, max_length=32)


class PairedCameraResponse(APIModel):
    """What a paired camera is told: enough to stream, and nothing else.

    Deliberately not the roster, the events or the student names — a tablet propped on a desk is
    not a login, and anyone holding the code should not thereby see who is in the room.
    """

    exam_id: uuid.UUID
    label: str
    status: ExamStatus
    scheduled_end: datetime
