"""One student's arrival in one exam: the exam's register."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Float,
    ForeignKey,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UUIDPrimaryKeyMixin, str_enum
from app.core.enums import (
    PreAttendanceStatus,
)


class ExamPreAttendance(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "exam_pre_attendance"
    __table_args__ = (
        UniqueConstraint("exam_session_id", "student_id"),
        Index("ix_exam_pre_attendance_student_status", "student_id", "status"),
    )

    exam_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="RESTRICT")
    )
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="RESTRICT"))
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="RESTRICT"))
    # The student's own section: exam-absence notices go to THAT section's instructor.
    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_sections.id", ondelete="RESTRICT")
    )
    status: Mapped[PreAttendanceStatus] = mapped_column(
        str_enum(PreAttendanceStatus, "pre_attendance_status"),
        default=PreAttendanceStatus.PENDING,
    )
    first_detected_at: Mapped[datetime | None]
    confidence: Mapped[float | None] = mapped_column(Float)
    notified_at: Mapped[datetime | None]
