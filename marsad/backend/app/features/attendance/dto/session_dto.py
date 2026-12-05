import uuid
from datetime import datetime

from app.features.attendance.enums.attendance_enums import AttendanceSessionStatus, SessionSource
from app.features.reference import SessionCourse, SessionSectionResponse
from app.shared.dto import APIModel


class StartSessionRequest(APIModel):
    """The session key from `GET /api/attendance/current`."""

    session_key: str


class AttendanceSessionResponse(APIModel):
    id: uuid.UUID
    status: AttendanceSessionStatus
    source: SessionSource
    course: SessionCourse
    sections: list[SessionSectionResponse]
    session_date: str
    start_time: datetime
    end_time: datetime
    ended_at: datetime | None
    finalized_at: datetime | None
    present_count: int
    roster_count: int
    accepting_frames: bool


class FinalizeResponse(APIModel):
    session_id: uuid.UUID
    present: int
    absent: int
    finalized_at: datetime


class PendingSessionResponse(APIModel):
    """An ended session still waiting for its instructor to review and finalize it."""

    id: uuid.UUID
    course: SessionCourse
    sections: list[SessionSectionResponse]
    session_date: str
    start_time: datetime
    end_time: datetime
    ended_at: datetime | None
    present_count: int
    roster_count: int
