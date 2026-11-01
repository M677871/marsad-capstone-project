"""The live view of a session being taken: marks, suggestions, who is not yet seen."""

import uuid
from datetime import datetime
from typing import Literal

from app.core.dto import APIModel
from app.features.attendance.dto.record_dto import AttendanceRecordResponse, RosterStudentResponse
from app.features.attendance.dto.session_dto import AttendanceSessionResponse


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


class LiveSessionResponse(APIModel):
    session: AttendanceSessionResponse
    roster: list[RosterStudentResponse]
    records: list[AttendanceRecordResponse]
    suggestions: list[SuggestionResponse]
    #: Absent from `records` until Finalize — before that, "absent" does not exist yet (D3).
    not_yet_seen: list[RosterStudentResponse]
    cameras: int
    frames_processed: int


class SuggestionDecision(APIModel):
    decision: Literal["confirm", "reject"]
