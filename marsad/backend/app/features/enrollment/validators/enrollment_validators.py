from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import TYPE_CHECKING

from app.features.enrollment.exceptions.enrollment_errors import EnrollmentError
from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.enrollment.validators.photo_validators import PhotoProblem
    from app.features.inference import ModelInfo
    from app.features.reference import Student

MAX_REASON_LENGTH = 500


def found_student_in(student: Student | None, university_id: uuid.UUID) -> Student:
    """The student must exist and belong to the director's own university."""
    if student is None or student.university_id != university_id:
        raise APIError(404, "student_not_found", "No such student in your university")
    return student


def require_photo_count(count: int, minimum: int, maximum: int) -> None:
    if not minimum <= count <= maximum:
        raise EnrollmentError(
            "wrong_photo_count",
            f"Enrollment needs between {minimum} and {maximum} photos; {count} were sent",
        )


def require_usable_photos(problems: list[PhotoProblem]) -> None:
    """Every photo refused at once, each named by its index (never by its content)."""
    if problems:
        raise EnrollmentError(
            "photos_rejected", "Some photos could not be used for enrollment", problems
        )


def require_embedding_size(vectors: Sequence[Sequence[float]], dimensions: int) -> None:
    if any(len(vector) != dimensions for vector in vectors):
        raise APIError(500, "bad_embedding", "The model returned an unexpected embedding size")


def require_consistent(consistency: float, minimum: float) -> None:
    if consistency < minimum:
        raise EnrollmentError(
            "inconsistent_photos",
            "These photos do not appear to show the same person "
            f"(agreement {consistency:.2f}, minimum {minimum:.2f}). "
            "Re-take them, one person per photo.",
        )


def loaded_model(info: ModelInfo | None) -> ModelInfo:
    if info is None:  # pragma: no cover - embedding would have raised first
        raise APIError(503, "model_unavailable", "The face recognition model is not loaded")
    return info


def require_one_face(count: int) -> None:
    if count != 1:
        raise APIError(
            422,
            "no_face_detected" if not count else "multiple_faces",
            "The capture must contain exactly one face"
            + (f"; {count} were detected" if count else ""),
        )


def require_distinct_reason(reason: str) -> None:
    """A twin override needs a written reason (it is audited)."""
    if not reason:
        raise APIError(
            422,
            "distinct_reason_required",
            "Say why these are different people (for example: identical twins, checked "
            "against their ID cards).",
        )
    if len(reason) > MAX_REASON_LENGTH:
        raise APIError(
            422,
            "distinct_reason_too_long",
            f"Keep the reason under {MAX_REASON_LENGTH} characters.",
        )


def require_enrollment_removed(removed: int) -> None:
    if removed == 0:
        raise APIError(404, "not_enrolled", "This student has no enrollment photos")
