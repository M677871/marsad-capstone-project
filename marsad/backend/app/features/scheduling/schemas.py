import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import Field, model_validator

from app.core.enums import SessionSource
from app.core.schemas import (
    APIModel,
    InstructorSummary,
    SessionCourse,
    SessionSectionResponse,
)
from app.features.scheduling.service import ScheduledSession

TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"


def _hhmm(value: time) -> str:
    return value.strftime("%H:%M")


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

    @classmethod
    def from_session(cls, item: ScheduledSession, *, now: datetime) -> "ScheduledSessionResponse":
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
        )


class DashboardResponse(APIModel):
    """Today only, and only what has not finished yet. An empty list means a genuinely empty day."""

    date: date
    timezone: str
    now: datetime
    sessions: list[ScheduledSessionResponse]


class CurrentSessionResponse(APIModel):
    now: datetime
    timezone: str
    session: ScheduledSessionResponse | None
    other_matches: int


class AdhocSessionCreate(APIModel):
    section_id: uuid.UUID
    date: date
    start_time: str = Field(pattern=TIME_PATTERN)
    end_time: str = Field(pattern=TIME_PATTERN)

    @model_validator(mode="after")
    def _end_after_start(self) -> "AdhocSessionCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class AdhocSessionResponse(APIModel):
    id: uuid.UUID
    course: SessionCourse
    section: SessionSectionResponse
    instructor: InstructorSummary | None
    date: date
    start_time: str
    end_time: str
    created_at: datetime
