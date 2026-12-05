import uuid
from datetime import datetime
from typing import Literal

from app.features.attendance.dto.record_dto import AttendanceRecordResponse, RosterStudentResponse
from app.features.attendance.dto.session_dto import AttendanceSessionResponse
from app.shared.dto import APIModel


class TwinCandidateResponse(APIModel):
    """The other student of a confirmed-distinct pair (twins) the same face was close to."""

    student_id: uuid.UUID
    name: str
    similarity: float


class SuggestionResponse(APIModel):
    """A borderline match awaiting a human decision."""

    student_id: uuid.UUID
    name: str
    similarity: float
    sightings: int
    first_seen: datetime
    last_seen: datetime
    twin: TwinCandidateResponse | None = None


class LiveSessionResponse(APIModel):
    session: AttendanceSessionResponse
    roster: list[RosterStudentResponse]
    records: list[AttendanceRecordResponse]
    suggestions: list[SuggestionResponse]
    not_yet_seen: list[RosterStudentResponse]
    cameras: int
    frames_processed: int


class SuggestionDecision(APIModel):
    decision: Literal["confirm", "reject"]
