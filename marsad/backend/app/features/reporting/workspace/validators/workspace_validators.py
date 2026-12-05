from __future__ import annotations

import uuid
from datetime import date
from typing import TYPE_CHECKING

from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.attendance import AttendanceSession


def require_date_order(date_from: date | None, date_to: date | None) -> None:
    if date_from and date_to and date_from > date_to:
        raise APIError(422, "invalid_date_range", "The start date is after the end date")


def require_section(found: bool) -> None:
    """A section outside the caller's scope is reported as not existing."""
    if not found:
        raise APIError(404, "section_not_found", "No such section")


def found_session(
    attendance: AttendanceSession | None, university_id: uuid.UUID, visible: set[uuid.UUID]
) -> AttendanceSession:
    """A session of this university with at least one section the caller can see."""
    if (
        attendance is None
        or attendance.university_id != university_id
        or not visible.intersection(attendance.section_ids)
    ):
        raise APIError(404, "session_not_found", "No such attendance session")
    return attendance


def found_student[T](entry: T | None) -> T:
    if entry is None:
        raise APIError(404, "student_not_found", "No such student in this course")
    return entry
