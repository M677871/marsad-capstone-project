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
    model_version: str | None
    matches_current_model: bool


class EnrolledStudentsResponse(APIModel):
    students: list[EnrollmentStatusResponse]
    current_model_version: str | None
    stale_students: int = 0
    total: int = 0
