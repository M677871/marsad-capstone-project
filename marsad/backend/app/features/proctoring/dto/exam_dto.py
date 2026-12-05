import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import Field

from app.features.proctoring.clips.dto import CameraFeedResponse
from app.features.proctoring.enums.proctoring_enums import ExamStatus, PreAttendanceStatus
from app.features.reference import SessionCourse, SessionSectionResponse
from app.shared.dto import APIModel

if TYPE_CHECKING:
    pass


from app.features.proctoring.dto.event_dto import ProctoringEventResponse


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


class ExamSessionResponse(APIModel):
    id: uuid.UUID
    status: ExamStatus
    courses: list[SessionCourse]
    sections: list[SessionSectionResponse]
    start_time: datetime
    scheduled_end: datetime
    grace_minutes: int
    grace_closes_at: datetime
    pre_attendance_closed_at: datetime | None
    ended_at: datetime | None
    roster_count: int
    present_count: int
    absent_count: int
    pending_count: int
    accepting_frames: bool


class ExamAwaitingReviewResponse(ExamSessionResponse):
    unreviewed_count: int


class LiveExamResponse(APIModel):
    exam: ExamSessionResponse
    students: list[ExamStudentResponse]
    events: list[ProctoringEventResponse]
    cameras: list[str]
    frames_processed: int
    camera_feeds: list[CameraFeedResponse] = []
    seated_student_ids: list[uuid.UUID] = []
