"""Exam proctoring request/response models (spec §4.5)."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Literal, Self

from pydantic import Field

from app.core.enums import (
    ExamStatus,
    PreAttendanceStatus,
    ProctoringEventType,
    ProctoringReviewStatus,
)
from app.core.schemas import APIModel, SessionCourse, SessionSectionResponse
from app.features.proctoring.clips.schemas import CameraFeedResponse, ClipSummary

if TYPE_CHECKING:
    from app.features.proctoring.clips.service import ClipView
    from app.features.proctoring.models import ProctoringEvent


class StartExamRequest(APIModel):
    """One section, every section of a course, or several courses sharing a hall (spec §4.5)."""

    section_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    duration_minutes: int = Field(ge=5, le=8 * 60)
    grace_minutes: int = Field(default=15, ge=0, le=120)


class ExamStudentResponse(APIModel):
    student_id: uuid.UUID
    name: str
    student_number: str
    course: SessionCourse
    section_id: uuid.UUID
    status: PreAttendanceStatus
    first_detected_at: datetime | None
    confidence: float | None
    notified_at: datetime | None


class ProctoringEventResponse(APIModel):
    """A flag for review — never an accusation. `review_status` only a human may change."""

    id: uuid.UUID
    #: None when the detection could not be tied to a seat; the camera is recorded instead.
    student_id: uuid.UUID | None
    student_name: str | None
    camera_id: str
    event_type: ProctoringEventType
    #: None only for an instructor_flag: a person's judgement has no model confidence.
    confidence: float | None
    timestamp: datetime
    ended_at: datetime | None
    review_status: ProctoringReviewStatus
    reviewed_by: str | None
    reviewed_at: datetime | None
    details: dict[str, object]
    #: Who pressed "Flag incident" (instructor_flag only).
    flagged_by: str | None = None
    #: The evidence clip, if one was recorded. Absent for events from before clips existed.
    clip: ClipSummary | None = None

    @classmethod
    def from_event(
        cls, event: "ProctoringEvent", *, student_name: str | None, clip: "ClipView | None"
    ) -> Self:
        return cls(
            id=event.id,
            student_id=event.student_id,
            student_name=student_name,
            camera_id=event.camera_id,
            event_type=event.event_type,
            confidence=event.confidence,
            timestamp=event.timestamp,
            ended_at=event.ended_at,
            review_status=event.review_status,
            reviewed_by=event.reviewed_by,
            reviewed_at=event.reviewed_at,
            details=event.details or {},
            flagged_by=event.flagged_by,
            clip=ClipSummary.summarise(clip) if clip is not None else None,
        )


class CameraTokenResponse(APIModel):
    id: uuid.UUID
    label: str
    expires_at: datetime
    created_at: datetime


class IssuedCameraCode(APIModel):
    """The pairing code, returned exactly once — only its hash is stored."""

    code: str
    label: str
    expires_at: datetime


class ExamSessionResponse(APIModel):
    id: uuid.UUID
    status: ExamStatus
    courses: list[SessionCourse]
    sections: list[SessionSectionResponse]
    start_time: datetime
    scheduled_end: datetime
    grace_minutes: int
    #: When pre-attendance settles. After this, absences exist and monitoring begins.
    grace_closes_at: datetime
    pre_attendance_closed_at: datetime | None
    ended_at: datetime | None
    roster_count: int
    present_count: int
    absent_count: int
    pending_count: int
    #: True only while cameras should be streaming.
    accepting_frames: bool


class ExamAwaitingReviewResponse(ExamSessionResponse):
    #: Events nobody has confirmed or dismissed yet.
    unreviewed_count: int


class LiveExamResponse(APIModel):
    exam: ExamSessionResponse
    students: list[ExamStudentResponse]
    events: list[ProctoringEventResponse]
    cameras: list[str]
    frames_processed: int
    #: Cameras streaming right now, with their names, for "Flag incident" on a whole camera.
    camera_feeds: list[CameraFeedResponse] = []
    #: Students a streaming camera has placed in a seat, for "Flag incident" on a seat.
    seated_student_ids: list[uuid.UUID] = []


class ReviewEventRequest(APIModel):
    review_status: Literal["confirmed", "dismissed"]


class CameraCodeRequest(APIModel):
    label: str = Field(min_length=1, max_length=100)


class PairCameraRequest(APIModel):
    code: str = Field(min_length=4, max_length=32)


class PairedCameraResponse(APIModel):
    """What a paired camera is told: enough to stream, and nothing else.

    Deliberately not the roster, the events or the student names — a tablet propped on a desk is
    not a login, and anyone holding the code should not thereby see who is in the room.
    """

    exam_id: uuid.UUID
    label: str
    status: ExamStatus
    scheduled_end: datetime
