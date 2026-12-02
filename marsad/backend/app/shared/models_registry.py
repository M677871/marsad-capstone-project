"""Every model, imported once, so the metadata holds the whole schema: Alembic's
target_metadata and the test suite read it from here."""

from app.features.absence_automation import (
    AbsenceAutomationConfig,
    AbsenceAutomationState,
    DropDecisionPrompt,
)
from app.features.admin import PlatformAdmin
from app.features.attendance import Attendance, AttendanceSession
from app.features.audit import ManualOverrideLog
from app.features.enrollment import ConfirmedDistinctPair, FaceEmbedding, FacePhotoHash
from app.features.notifications import NotificationLog
from app.features.proctoring import (
    CameraToken,
    ExamPreAttendance,
    ExamSession,
    ProctoringClip,
    ProctoringClipAccess,
    ProctoringEvent,
)
from app.features.reference import (
    Course,
    CourseSection,
    Instructor,
    InstructorAssignment,
    SectionEnrollment,
    SectionSchedule,
    Semester,
    Student,
    University,
)
from app.features.scheduling import AdhocAttendanceSession
from app.shared.database import Base

__all__ = [
    "AbsenceAutomationConfig",
    "AbsenceAutomationState",
    "AdhocAttendanceSession",
    "Attendance",
    "AttendanceSession",
    "Base",
    "CameraToken",
    "ConfirmedDistinctPair",
    "Course",
    "CourseSection",
    "DropDecisionPrompt",
    "ExamPreAttendance",
    "ExamSession",
    "FaceEmbedding",
    "FacePhotoHash",
    "Instructor",
    "InstructorAssignment",
    "ManualOverrideLog",
    "NotificationLog",
    "PlatformAdmin",
    "ProctoringClip",
    "ProctoringClipAccess",
    "ProctoringEvent",
    "SectionEnrollment",
    "SectionSchedule",
    "Semester",
    "Student",
    "University",
]
