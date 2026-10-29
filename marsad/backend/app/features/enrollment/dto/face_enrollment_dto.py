"""Enrolling a face and verifying a capture. Nothing here carries an image."""

import uuid
from typing import Literal

from app.core.dto import APIModel


class EnrollmentResponse(APIModel):
    student_id: uuid.UUID
    photos_accepted: int
    model_version: str
    #: The weakest pairwise agreement between the accepted photos (1.0 = identical).
    consistency: float


class VerificationMatch(APIModel):
    student_id: uuid.UUID
    name: str
    similarity: float


class VerificationResponse(APIModel):
    """The result of checking one fresh capture against the enrolled students.

    `outcome` is the matcher's decision for the capture, and `is_expected_student` says whether
    the top match is the student whose enrollment was being checked. A capture that matches
    somebody else is the failure this endpoint exists to catch.
    """

    outcome: Literal["accept", "review", "reject"]
    is_expected_student: bool
    best: VerificationMatch | None
    runner_up: VerificationMatch | None
    faces_detected: int
    model_version: str
