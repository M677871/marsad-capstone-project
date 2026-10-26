"""Exam sessions, pre-attendance, proctoring events, and paired room cameras (spec §4.5, D1)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import (
    ExamStatus,
    PreAttendanceStatus,
    ProctoringEventType,
    ProctoringReviewStatus,
)
from app.core.orm import ACTOR_ID_LENGTH, Base, CreatedAtMixin, UUIDPrimaryKeyMixin, str_enum


class ExamSession(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "exam_sessions"
    __table_args__ = (
        CheckConstraint("scheduled_end > start_time", name="end_after_start"),
        CheckConstraint("grace_minutes >= 0", name="grace_not_negative"),
        CheckConstraint("cardinality(course_section_ids) >= 1", name="has_sections"),
        Index("ix_exam_sessions_university_status", "university_id", "status"),
    )

    university_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("universities.id", ondelete="RESTRICT")
    )
    # One section, all sections of a course, or several courses combined in one exam hall.
    course_section_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(Uuid(as_uuid=True)))
    created_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
    start_time: Mapped[datetime]
    scheduled_end: Mapped[datetime]
    grace_minutes: Mapped[int] = mapped_column(default=15, server_default=text("15"))
    status: Mapped[ExamStatus] = mapped_column(
        str_enum(ExamStatus, "exam_status"), default=ExamStatus.PRE_ATTENDANCE
    )
    pre_attendance_closed_at: Mapped[datetime | None]
    ended_at: Mapped[datetime | None]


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


class ProctoringEvent(UUIDPrimaryKeyMixin, Base):
    """A flag for instructor review — never an automatic accusation (spec §4.5)."""

    __tablename__ = "proctoring_events"
    __table_args__ = (
        Index("ix_proctoring_events_exam_timestamp", "exam_session_id", "timestamp"),
        Index("ix_proctoring_events_student", "student_id"),
        # Only a human reviewer moves an event out of "unreviewed", and is always recorded.
        CheckConstraint(
            "(review_status = 'unreviewed') = (reviewed_by IS NULL)", name="reviewer_recorded"
        ),
        # What the model observed always carries its confidence; an instructor's own flag has
        # none to give, and says who raised it instead.
        CheckConstraint(
            "event_type = 'instructor_flag' OR confidence IS NOT NULL",
            name="model_event_has_confidence",
        ),
        CheckConstraint(
            "(event_type = 'instructor_flag') = (flagged_by IS NOT NULL)",
            name="instructor_flag_has_author",
        ),
    )

    exam_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="RESTRICT")
    )
    # NULL when the detection could not be attributed to a student's seat zone.
    student_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT")
    )
    camera_id: Mapped[str] = mapped_column(String(64))
    event_type: Mapped[ProctoringEventType] = mapped_column(
        str_enum(ProctoringEventType, "proctoring_event_type")
    )
    # NULL only for an instructor_flag: a person's judgement has no model confidence.
    confidence: Mapped[float | None] = mapped_column(Float)
    timestamp: Mapped[datetime]
    ended_at: Mapped[datetime | None]
    #: The SIS user id of the instructor who pressed "Flag incident" (instructor_flag only).
    flagged_by: Mapped[str | None] = mapped_column(String(ACTOR_ID_LENGTH))
    review_status: Mapped[ProctoringReviewStatus] = mapped_column(
        str_enum(ProctoringReviewStatus, "proctoring_review_status"),
        default=ProctoringReviewStatus.UNREVIEWED,
    )
    reviewed_by: Mapped[str | None] = mapped_column(String(ACTOR_ID_LENGTH))
    reviewed_at: Mapped[datetime | None]
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )


class CameraToken(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A short-lived pairing code that lets an extra room camera join one exam session."""

    __tablename__ = "camera_tokens"

    exam_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="CASCADE"), index=True
    )
    code_hash: Mapped[str] = mapped_column(String(128), unique=True)
    label: Mapped[str] = mapped_column(String(100))
    created_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
