from __future__ import annotations

import uuid
from datetime import date
from typing import TYPE_CHECKING

from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.reference import CourseSection
    from app.features.scheduling.models import AdhocAttendanceSession


def require_section_access(allowed: bool) -> None:
    if not allowed:
        raise APIError(404, "not_found", "Section not found")


def require_not_in_past(day: date, today: date) -> None:
    if day < today:
        raise APIError(422, "date_in_past", "An extra session cannot be created in the past")


def found_section(section: CourseSection | None) -> CourseSection:
    if section is None:
        raise APIError(404, "not_found", "Section not found")
    return section


def require_instructor(instructor_id: uuid.UUID | None) -> uuid.UUID:
    if instructor_id is None:
        raise APIError(
            422,
            "section_has_no_instructor",
            "Assign an instructor to this section in the SIS before adding an extra session",
        )
    return instructor_id


def found_adhoc(adhoc: AdhocAttendanceSession | None, allowed: bool) -> AdhocAttendanceSession:
    """`allowed` is only computed for an existing session (an unknown id is the same 404)."""
    if adhoc is None or not allowed:
        raise APIError(404, "not_found", "Extra session not found")
    return adhoc
