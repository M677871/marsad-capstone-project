from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from app.features.attendance.enums.attendance_enums import AttendanceSessionStatus
from app.shared.errors import APIError

if TYPE_CHECKING:
    from app.features.attendance.models import Attendance, AttendanceSession
    from app.features.scheduling import ScheduledSession


def found_session(attendance: AttendanceSession | None) -> AttendanceSession:
    if attendance is None:
        raise APIError(404, "session_not_found", "No such attendance session")
    return attendance


def found_current(scheduled: ScheduledSession | None) -> ScheduledSession:
    """Starting takes the key of the detected session, never a course picked by hand."""
    if scheduled is None:
        raise APIError(
            404,
            "session_not_current",
            "That session is not the one happening now. Reload the page to see the current one.",
        )
    return scheduled


def require_register_not_finalized(finalized: AttendanceSession | None) -> None:
    """One meeting, one register: a finalized meeting is never started again."""
    if finalized is not None:
        raise APIError(
            409,
            "already_finalized",
            "Attendance for this class has already been finalized. Its register is in Reports.",
        )


def require_instructor(instructor_id: uuid.UUID | None) -> None:
    if instructor_id is None:
        raise APIError(
            422, "section_has_no_instructor", "This session has no instructor assigned in the SIS"
        )


def require_not_finalized(attendance: AttendanceSession) -> None:
    """Ending or finalizing a session that is already final."""
    if attendance.status is AttendanceSessionStatus.FINALIZED:
        raise APIError(409, "already_finalized", "This session has already been finalized")


def require_editable(attendance: AttendanceSession) -> None:
    """A finalized session's records are final."""
    if attendance.status is AttendanceSessionStatus.FINALIZED:
        raise APIError(
            409,
            "already_finalized",
            "This session has been finalized, so its records can no longer be changed",
        )


def on_roster(section_id: uuid.UUID | None) -> uuid.UUID:
    if section_id is None:
        raise APIError(404, "not_on_roster", "That student is not enrolled in this session")
    return section_id


def found_record(record: Attendance | None) -> Attendance:
    if record is None:
        raise APIError(404, "no_such_record", "That student has no attendance record here")
    return record
