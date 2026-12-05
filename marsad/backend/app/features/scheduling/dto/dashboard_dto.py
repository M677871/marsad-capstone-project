import uuid
from datetime import date, datetime, time
from typing import TYPE_CHECKING, Literal

from app.features.attendance import AttendanceSessionStatus, SessionSource
from app.features.reference import InstructorSummary, SessionCourse, SessionSectionResponse
from app.shared.dto import APIModel

if TYPE_CHECKING:
    from app.features.scheduling.services.schedule_service import ScheduledSession


def _hhmm(value: time) -> str:
    return value.strftime("%H:%M")


class MeetingAttendanceResponse(APIModel):
    """Attendance already begun for this meeting (instructors and directors only)."""

    session_id: uuid.UUID
    status: AttendanceSessionStatus


class ScheduledSessionResponse(APIModel):
    key: str
    source: SessionSource
    course: SessionCourse
    semester_id: uuid.UUID
    sections: list[SessionSectionResponse]
    instructor: InstructorSummary | None
    rooms: list[str]
    date: date
    start_time: str
    end_time: str
    starts_at: datetime
    ends_at: datetime
    state: Literal["upcoming", "in_progress", "finished"]
    adhoc_session_id: uuid.UUID | None
    attendance: MeetingAttendanceResponse | None = None

    @classmethod
    def from_session(
        cls,
        item: "ScheduledSession",
        *,
        now: datetime,
        attendance: MeetingAttendanceResponse | None = None,
    ) -> "ScheduledSessionResponse":
        return cls(
            key=item.key,
            source=item.source,
            course=SessionCourse(
                id=item.course_id,
                course_code=item.course_code,
                course_name=item.course_name,
            ),
            semester_id=item.semester_id,
            sections=[
                SessionSectionResponse(id=s.id, section_name=s.section_name, room=s.room)
                for s in item.sections
            ],
            instructor=(
                InstructorSummary(id=item.instructor_id, name=item.instructor_name)
                if item.instructor_id and item.instructor_name
                else None
            ),
            rooms=list(item.rooms),
            date=item.session_date,
            start_time=_hhmm(item.start_time),
            end_time=_hhmm(item.end_time),
            starts_at=item.starts_at,
            ends_at=item.ends_at,
            state=item.state(now),
            adhoc_session_id=item.adhoc_session_id,
            attendance=attendance,
        )


class DashboardResponse(APIModel):
    """Today only, and only what has not finished yet."""

    date: date
    timezone: str
    now: datetime
    sessions: list[ScheduledSessionResponse]


class CurrentSessionResponse(APIModel):
    now: datetime
    timezone: str
    session: ScheduledSessionResponse | None
    other_matches: int
