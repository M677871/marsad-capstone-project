"""Request/response models for live attendance (spec §4.4, plan §9.2)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.core.enums import (
    AttendanceReviewStatus,
    AttendanceSessionStatus,
    AttendanceStatus,
    SessionSource,
)
from app.core.schemas import APIModel, SessionCourse, SessionSectionResponse
from app.features.attendance.service import AttendanceRecord, RosterEntry


class StartSessionRequest(APIModel):
    """The session key from `GET /api/attendance/current`.

    Deliberately not a course id: spec §4.11 says the instructor never picks a course, so the
    only thing that can be started is the session the system already detected.
    """

    session_key: str


class AttendanceRecordResponse(APIModel):
    student_id: uuid.UUID
    name: str
    student_number: str
    section_id: uuid.UUID
    status: AttendanceStatus
    #: Only ever set for `marked_by="ai"`; a human's mark carries no model confidence.
    confidence: float | None
    marked_by: str
    review_status: AttendanceReviewStatus
    timestamp: datetime

    @classmethod
    def from_record(cls, record: AttendanceRecord) -> "AttendanceRecordResponse":
        return cls(
            student_id=record.student_id,
            name=record.name,
            student_number=record.student_number,
            section_id=record.section_id,
            status=record.status,
            confidence=record.confidence,
            marked_by=record.marked_by,
            review_status=record.review_status,
            timestamp=record.timestamp,
        )


class RosterStudentResponse(APIModel):
    student_id: uuid.UUID
    name: str
    student_number: str
    section_id: uuid.UUID

    @classmethod
    def from_entry(cls, entry: RosterEntry) -> "RosterStudentResponse":
        return cls(
            student_id=entry.student_id,
            name=entry.name,
            student_number=entry.student_number,
            section_id=entry.section_id,
        )


class TwinCandidateResponse(APIModel):
    """The other student of a confirmed-distinct pair (twins) the same face was close to."""

    student_id: uuid.UUID
    name: str
    similarity: float


class SuggestionResponse(APIModel):
    """A borderline match awaiting a human decision. Never becomes attendance on its own."""

    student_id: uuid.UUID
    name: str
    similarity: float
    sightings: int
    first_seen: datetime
    last_seen: datetime
    #: Set when the face was too close to this student's confirmed twin to tell them apart: the
    #: instructor is shown both and decides which one (if either) is here.
    twin: TwinCandidateResponse | None = None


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
    #: True only while the camera should be running.
    accepting_frames: bool


class LiveSessionResponse(APIModel):
    session: AttendanceSessionResponse
    roster: list[RosterStudentResponse]
    records: list[AttendanceRecordResponse]
    suggestions: list[SuggestionResponse]
    #: Absent from `records` until Finalize — before that, "absent" does not exist yet (D3).
    not_yet_seen: list[RosterStudentResponse]
    cameras: int
    frames_processed: int


class OverrideRequest(APIModel):
    status: AttendanceStatus
    reason: str | None = Field(default=None, max_length=500)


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


class SuggestionDecision(APIModel):
    decision: Literal["confirm", "reject"]
