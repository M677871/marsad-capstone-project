"""Request/response models for biometric enrollment (spec §4.3).

Nothing here carries an image. Photos arrive as multipart form data, are held in memory for the
length of the request, and only the derived vectors are stored — so there is no schema field
anywhere that could accidentally serialise one back out.
"""

import uuid
from typing import Literal

from app.core.schemas import APIModel


class StudentSummary(APIModel):
    id: uuid.UUID
    sis_student_id: str
    name: str
    student_number: str
    email: str


class EnrollmentStatusResponse(APIModel):
    """Whether a student can be recognised, and by which model."""

    student: StudentSummary
    photo_count: int
    #: The checkpoint that produced the stored vectors (SHA-256).
    model_version: str | None
    #: False when the stored embeddings came from a different checkpoint than the loaded one,
    #: which means this student must be re-enrolled before they can be recognised.
    matches_current_model: bool


class EnrolledStudentsResponse(APIModel):
    students: list[EnrollmentStatusResponse]
    current_model_version: str | None
    #: Students holding embeddings from a different checkpoint. They are **not recognisable**
    #: until they are enrolled again — the director needs to be told, not left to notice.
    stale_students: int = 0
    #: How many students match the search and filters in all (the list may be one page of them).
    total: int = 0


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
