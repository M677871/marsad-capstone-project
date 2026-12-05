from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import TYPE_CHECKING

from app.features.proctoring.enums.proctoring_enums import ExamStatus, ProctoringReviewStatus
from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.proctoring.models import CameraToken, ExamSession, ProctoringEvent


def require_sections(section_ids: Sequence[uuid.UUID]) -> None:
    if not section_ids:
        raise APIError(422, "no_sections", "An exam needs at least one section")


def require_visible_sections(unknown: Sequence[uuid.UUID]) -> None:
    if unknown:
        raise APIError(404, "section_not_found", "One or more sections are not yours to examine")


def require_single_section_per_student(clashing: list[str]) -> None:
    """A student in two of the exam's sections could not be attributed to one course."""
    if clashing:
        raise APIError(
            422,
            "student_in_two_sections",
            "These students are enrolled in more than one section of this exam, so their "
            "results could not be attributed to a single course: "
            f"{', '.join(sorted(set(clashing)))}. "
            "Split the exam, or correct the enrolments in the SIS.",
            details={"students": sorted(set(clashing))},
        )


def require_pre_attendance(exam: ExamSession) -> None:
    if exam.status is not ExamStatus.PRE_ATTENDANCE:
        raise APIError(409, "grace_already_closed", "Pre-attendance is already settled")


def require_not_ended(exam: ExamSession) -> None:
    if exam.status is ExamStatus.ENDED:
        raise APIError(409, "already_ended", "That exam has already ended")


def require_running(exam: ExamSession) -> None:
    """A pairing code is only minted for an exam that is still running."""
    if exam.status is ExamStatus.ENDED:
        raise APIError(409, "exam_ended", "That exam has already ended")


def found_exam(exam: ExamSession | None) -> ExamSession:
    if exam is None:
        raise APIError(404, "exam_not_found", "No such exam session")
    return exam


def found_camera_token(token: CameraToken | None) -> CameraToken:
    if token is None:
        raise APIError(401, "invalid_camera_code", "That pairing code is not valid or has expired")
    return token


def active_exam(exam: ExamSession | None) -> ExamSession:
    if exam is None or exam.status is ExamStatus.ENDED:
        raise APIError(409, "exam_not_active", "That exam is no longer running")
    return exam


def found_event(event: ProctoringEvent | None) -> ProctoringEvent:
    if event is None:
        raise APIError(404, "event_not_found", "No such proctoring event in this exam")
    return event


def require_review_decision(review_status: ProctoringReviewStatus) -> None:
    """Only an instructor moves an event out of `unreviewed`, and never back."""
    if review_status is ProctoringReviewStatus.UNREVIEWED:
        raise APIError(422, "cannot_unreview", "An event cannot be returned to unreviewed")


def require_pairing_admitted(admitted: bool, retry_after_seconds: int) -> None:
    """The pairing limiter's answer, asked before the code is checked (D-SEC-1)."""
    if not admitted:
        raise APIError(
            429,
            "too_many_attempts",
            "Too many pairing attempts from this device. Wait a few minutes and try again.",
            headers={"Retry-After": str(retry_after_seconds)},
        )
