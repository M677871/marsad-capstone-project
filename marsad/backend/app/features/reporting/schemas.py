"""Report payloads (spec §4.7). Every one is a view of records, never a stored document."""

import uuid
from datetime import date, datetime

from app.core.enums import (
    AttendanceStatus,
    ExamStatus,
    PreAttendanceStatus,
    ProctoringEventType,
    ProctoringReviewStatus,
)
from app.core.schemas import APIModel, CourseSummary, SemesterSummary


class ExamAttendeeResponse(APIModel):
    student_id: uuid.UUID
    name: str
    student_number: str
    section_id: uuid.UUID
    course_id: uuid.UUID
    #: Present students carry the moment the camera first saw them (spec §4.7 A).
    first_detected_at: datetime | None
    confidence: float | None


class FlaggedEventResponse(APIModel):
    id: uuid.UUID
    event_type: ProctoringEventType
    timestamp: datetime
    #: None for an instructor's own flag: a person's judgement has no model confidence.
    confidence: float | None
    review_status: ProctoringReviewStatus
    camera_id: str
    ended_at: datetime | None


class FlaggedStudentResponse(APIModel):
    student_id: uuid.UUID | None
    name: str | None
    student_number: str | None
    events: list[FlaggedEventResponse]


class ExamReportSummary(APIModel):
    id: uuid.UUID
    status: ExamStatus
    start_time: datetime
    scheduled_end: datetime
    ended_at: datetime | None


class ExamReportResponse(APIModel):
    """Spec §4.7 A: present, absent, flagged for review — and nothing pushed anywhere."""

    exam: ExamReportSummary
    present: list[ExamAttendeeResponse]
    absent: list[ExamAttendeeResponse]
    flagged: list[FlaggedStudentResponse]
    #: Events the pipeline could not tie to a seat. Kept visible rather than dropped.
    unattributed: list[FlaggedEventResponse]
    #: True while the exam is still running: readable, but the register is not settled yet.
    provisional: bool


class DigestAbsenceResponse(APIModel):
    student_id: uuid.UUID
    name: str
    student_number: str
    section_id: uuid.UUID
    session_id: uuid.UUID
    start_time: datetime
    marked_by: str


class DailyDigestResponse(APIModel):
    course: CourseSummary
    date: date
    absences: list[DigestAbsenceResponse]
    sessions_finalized: int
    #: Absences do not exist until Finalize, so an empty digest with sessions still open means
    #: "not finished", not "nobody was absent". The UI says which.
    sessions_awaiting_finalization: int


class SemesterRowResponse(APIModel):
    student_id: uuid.UUID
    name: str
    student_number: str
    absences: int
    occasions: int
    #: 0.0 to 1.0, or null when this student has no settled record to divide by.
    attendance_rate: float | None


class SemesterSummaryResponse(APIModel):
    course: CourseSummary
    semester: SemesterSummary
    #: Only students with at least one absence, per spec §4.7 C.
    rows: list[SemesterRowResponse]
    students_considered: int


class PastExamResponse(APIModel):
    id: uuid.UUID
    start_time: datetime
    ended_at: datetime | None
    status: ExamStatus
    present_count: int
    absent_count: int
    flagged_count: int


class PastSessionResponse(APIModel):
    id: uuid.UUID
    session_date: date
    start_time: datetime
    status: str
    present_count: int
    absent_count: int


class CourseHistoryResponse(APIModel):
    course: CourseSummary
    semester: SemesterSummary
    exams: list[PastExamResponse]
    sessions: list[PastSessionResponse]


class SemesterCoursesResponse(APIModel):
    semester: SemesterSummary
    courses: list[CourseSummary]


class HistoryIndexResponse(APIModel):
    """The Semester → Course drill-down of spec §4.7 D."""

    semesters: list[SemesterCoursesResponse]


class StudentCourseRecordResponse(APIModel):
    course: CourseSummary
    semester: SemesterSummary
    absences: int
    occasions: int
    attendance_rate: float | None


class StudentAttendanceRowResponse(APIModel):
    session_id: uuid.UUID
    course_code: str
    session_date: date
    start_time: datetime
    status: AttendanceStatus


class StudentExamRowResponse(APIModel):
    exam_id: uuid.UUID
    course_code: str
    start_time: datetime
    status: PreAttendanceStatus
    first_detected_at: datetime | None


class StudentRecordsResponse(APIModel):
    """A student's own record. Contains no other student, by construction."""

    courses: list[StudentCourseRecordResponse]
    sessions: list[StudentAttendanceRowResponse]
    exams: list[StudentExamRowResponse]
