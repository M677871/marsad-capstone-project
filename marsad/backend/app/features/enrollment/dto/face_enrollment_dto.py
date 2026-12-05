import uuid
from typing import Literal

from app.shared.dto import APIModel


class EnrollmentResponse(APIModel):
    student_id: uuid.UUID
    photos_accepted: int
    model_version: str
    consistency: float


class VerificationMatch(APIModel):
    student_id: uuid.UUID
    name: str
    similarity: float


class VerificationResponse(APIModel):
    """The result of checking one fresh capture against the enrolled students."""

    outcome: Literal["accept", "review", "reject"]
    is_expected_student: bool
    best: VerificationMatch | None
    runner_up: VerificationMatch | None
    faces_detected: int
    model_version: str
