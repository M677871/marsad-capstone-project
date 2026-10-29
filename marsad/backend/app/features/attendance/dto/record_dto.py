"""Attendance records, the roster, and an instructor's override (spec §4.4)."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import Field

from app.core.dto import APIModel
from app.core.enums import (
    AttendanceReviewStatus,
    AttendanceStatus,
)

if TYPE_CHECKING:
    from app.features.attendance.services.attendance_service import AttendanceRecord, RosterEntry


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
    def from_record(cls, record: "AttendanceRecord") -> "AttendanceRecordResponse":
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
    def from_entry(cls, entry: "RosterEntry") -> "RosterStudentResponse":
        return cls(
            student_id=entry.student_id,
            name=entry.name,
            student_number=entry.student_number,
            section_id=entry.section_id,
        )


class OverrideRequest(APIModel):
    status: AttendanceStatus
    reason: str | None = Field(default=None, max_length=500)
