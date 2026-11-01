"""One student's attendance record in a session: what the model saw, or a human decided."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    Base,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    str_enum,
)
from app.core.enums import (
    AttendanceReviewStatus,
    AttendanceStatus,
)


class Attendance(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A student's attendance in a session, recorded under the student's OWN section."""

    __tablename__ = "attendance"
    __table_args__ = (
        UniqueConstraint("session_id", "student_id"),
        Index("ix_attendance_student_status", "student_id", "status"),
        # Human-in-the-loop: anything the model marked must carry its confidence.
        CheckConstraint(
            "marked_by <> 'ai' OR confidence IS NOT NULL", name="ai_mark_has_confidence"
        ),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("attendance_sessions.id", ondelete="RESTRICT")
    )
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("students.id", ondelete="RESTRICT"))
    section_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("course_sections.id", ondelete="RESTRICT")
    )
    timestamp: Mapped[datetime]
    status: Mapped[AttendanceStatus] = mapped_column(
        str_enum(AttendanceStatus, "attendance_status")
    )
    confidence: Mapped[float | None] = mapped_column(Float)
    # "ai" for model observations, "instructor:<sis_user_id>" for human marks/overrides.
    marked_by: Mapped[str] = mapped_column(String(80))
    review_status: Mapped[AttendanceReviewStatus] = mapped_column(
        str_enum(AttendanceReviewStatus, "attendance_review_status"),
        default=AttendanceReviewStatus.UNREVIEWED,
    )
