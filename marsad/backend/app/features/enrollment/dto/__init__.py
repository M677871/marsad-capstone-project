"""Request/response models for biometric enrollment (spec §4.3).

Nothing here carries an image. Photos arrive as multipart form data, are held in memory for the
length of the request, and only the derived vectors are stored — so there is no schema field
anywhere that could accidentally serialise one back out.
"""

from app.features.enrollment.dto.face_enrollment_dto import (
    EnrollmentResponse,
    VerificationMatch,
    VerificationResponse,
)
from app.features.enrollment.dto.student_list_dto import (
    EnrolledStudentsResponse,
    EnrollmentStatusResponse,
    StudentSummary,
)

__all__ = [
    "EnrolledStudentsResponse",
    "EnrollmentResponse",
    "EnrollmentStatusResponse",
    "StudentSummary",
    "VerificationMatch",
    "VerificationResponse",
]
