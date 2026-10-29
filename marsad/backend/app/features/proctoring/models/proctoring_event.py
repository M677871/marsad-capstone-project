"""A proctoring flag: what a camera saw, or an instructor flagged. Never a verdict."""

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

from app.core.database import ACTOR_ID_LENGTH, Base, UUIDPrimaryKeyMixin, str_enum
from app.core.enums import (
    ProctoringEventType,
    ProctoringReviewStatus,
)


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
