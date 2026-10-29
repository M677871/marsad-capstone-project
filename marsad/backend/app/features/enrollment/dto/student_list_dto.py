"""The director's list of students with their enrollment state (GET /api/students)."""

import uuid

from app.core.dto import APIModel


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
