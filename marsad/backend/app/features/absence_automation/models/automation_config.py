"""A course's thresholds (spec §4.6)."""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    ACTOR_ID_LENGTH,
    Base,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class AbsenceAutomationConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "absence_automation_config"
    __table_args__ = (
        CheckConstraint("warning_threshold >= 1", name="warning_positive"),
        CheckConstraint("drop_threshold >= warning_threshold", name="drop_after_warning"),
        CheckConstraint("re_ask_interval >= 1", name="re_ask_positive"),
    )

    course_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("courses.id", ondelete="RESTRICT"), unique=True
    )
    warning_threshold: Mapped[int]
    drop_threshold: Mapped[int]
    re_ask_interval: Mapped[int] = mapped_column(default=1, server_default=text("1"))
    updated_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
