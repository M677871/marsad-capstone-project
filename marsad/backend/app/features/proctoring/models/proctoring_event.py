import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.features.proctoring.enums.proctoring_enums import (
    ProctoringEventType,
    ProctoringReviewStatus,
)
from app.shared.database import ACTOR_ID_LENGTH, Base, UUIDPrimaryKeyMixin, str_enum


class ProctoringEvent(UUIDPrimaryKeyMixin, Base):
    """A flag for instructor review — never an automatic accusation (spec §4.5)."""

    __tablename__ = "proctoring_events"
    __table_args__ = (
        Index("ix_proctoring_events_exam_timestamp", "exam_session_id", "timestamp"),
        Index("ix_proctoring_events_student", "student_id"),
        CheckConstraint(
            "(review_status = 'unreviewed') = (reviewed_by IS NULL)", name="reviewer_recorded"
        ),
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
    student_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT")
    )
    camera_id: Mapped[str] = mapped_column(String(64))
    event_type: Mapped[ProctoringEventType] = mapped_column(
        str_enum(ProctoringEventType, "proctoring_event_type")
    )
    confidence: Mapped[float | None] = mapped_column(Float)
    timestamp: Mapped[datetime]
    ended_at: Mapped[datetime | None]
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
