"""Attendance sessions and records (spec §4.4, §4.11; decision D3 — instructor finalizes)."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import (
    AttendanceReviewStatus,
    AttendanceSessionStatus,
    AttendanceStatus,
    SessionSource,
)
from app.core.orm import (
    ACTOR_ID_LENGTH,
    Base,
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    str_enum,
)


class AttendanceSession(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One attendance-taking session; may combine several sections of the same course."""

    __tablename__ = "attendance_sessions"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="end_after_start"),
        CheckConstraint("cardinality(section_ids) >= 1", name="has_sections"),
        Index("ix_attendance_sessions_instructor_status", "instructor_id", "status"),
        Index("ix_attendance_sessions_course_date", "course_id", "session_date"),
    )

    university_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("universities.id", ondelete="RESTRICT")
    )
    course_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("courses.id", ondelete="RESTRICT"))
    section_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid(as_uuid=True)))
    instructor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("instructors.id", ondelete="RESTRICT")
    )
    source: Mapped[SessionSource] = mapped_column(str_enum(SessionSource, "session_source"))
    adhoc_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("adhoc_attendance_sessions.id", ondelete="RESTRICT")
    )
    # The university-local calendar date the session belongs to (daily digests group by it).
    session_date: Mapped[date]
    start_time: Mapped[datetime]
    end_time: Mapped[datetime]
    status: Mapped[AttendanceSessionStatus] = mapped_column(
        str_enum(AttendanceSessionStatus, "attendance_session_status"),
        default=AttendanceSessionStatus.ACTIVE,
    )
    started_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
    ended_at: Mapped[datetime | None]
    finalized_at: Mapped[datetime | None]
    finalized_by: Mapped[str | None] = mapped_column(String(ACTOR_ID_LENGTH))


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
