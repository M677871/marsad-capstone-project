"""SQLAlchemy ORM models. Importing this package registers every table on `Base.metadata`."""

from app.core.audit.models import ManualOverrideLog, NotificationLog
from app.core.database import Base
from app.core.identity.models.platform_admin import PlatformAdmin
from app.core.reference.models.academic import (
    Course,
    CourseSection,
    InstructorAssignment,
    SectionEnrollment,
    SectionSchedule,
    Semester,
)
from app.core.reference.models.people import Instructor, Student
from app.core.reference.models.tenant import University
from app.features.absence_automation.models import (
    AbsenceAutomationConfig,
    AbsenceAutomationState,
    DropDecisionPrompt,
)
from app.features.attendance.models import Attendance, AttendanceSession
from app.features.enrollment.models import ConfirmedDistinctPair, FaceEmbedding, FacePhotoHash
from app.features.proctoring.clips.models import ProctoringClip, ProctoringClipAccess
from app.features.proctoring.models import (
    CameraToken,
    ExamPreAttendance,
    ExamSession,
    ProctoringEvent,
)
from app.features.scheduling.models import AdhocAttendanceSession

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
