import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import Field

from app.features.proctoring.enums.proctoring_enums import ExamStatus
from app.shared.dto import APIModel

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
    """What a paired camera is told: enough to stream, and nothing else."""

    exam_id: uuid.UUID
    label: str
    status: ExamStatus
    scheduled_end: datetime
