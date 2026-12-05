"""What a camera may bind to: a session the caller manages that is still taking frames."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.features.attendance import AttendanceSessionStatus
from app.features.proctoring import ExamStatus
from app.shared.websocket import RefusedError

if TYPE_CHECKING:
    from app.features.attendance import AttendanceSession
    from app.features.proctoring import ExamSession


def bindable_exam(exam: ExamSession | None) -> ExamSession:
    if exam is None:
        raise RefusedError("session_not_found", "No such exam session")
    if exam.status is ExamStatus.ENDED:
        raise RefusedError("session_not_active", "That exam has ended")
    return exam


def bindable_attendance(attendance: AttendanceSession | None) -> AttendanceSession:
    if attendance is None:
        raise RefusedError("session_not_found", "No such attendance session")
    if attendance.status is not AttendanceSessionStatus.ACTIVE:
        raise RefusedError("session_not_active", "That session is no longer taking attendance")
    return attendance
