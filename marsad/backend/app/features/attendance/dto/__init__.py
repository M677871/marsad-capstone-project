"""Request/response models for live attendance (spec §4.4, plan §9.2)."""

from app.features.attendance.dto.live_dto import (
    LiveSessionResponse,
    SuggestionDecision,
    SuggestionResponse,
    TwinCandidateResponse,
)
from app.features.attendance.dto.record_dto import (
    AttendanceRecordResponse,
    OverrideRequest,
    RosterStudentResponse,
)
from app.features.attendance.dto.session_dto import (
    AttendanceSessionResponse,
    FinalizeResponse,
    PendingSessionResponse,
    StartSessionRequest,
)

__all__ = [
    "AttendanceRecordResponse",
    "AttendanceSessionResponse",
    "FinalizeResponse",
    "LiveSessionResponse",
    "OverrideRequest",
    "PendingSessionResponse",
    "RosterStudentResponse",
    "StartSessionRequest",
    "SuggestionDecision",
    "SuggestionResponse",
    "TwinCandidateResponse",
]
