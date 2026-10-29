"""Every manual or consequential human action."""

from datetime import datetime
from typing import Any

from sqlalchemy import Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import ACTOR_ID_LENGTH, Base, UUIDPrimaryKeyMixin


class ManualOverrideLog(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "manual_override_log"
    __table_args__ = (Index("ix_manual_override_log_target", "target_record_id"),)

    performed_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
    performed_by_role: Mapped[str] = mapped_column(String(32))
    action_type: Mapped[str] = mapped_column(String(64))
    target_record_id: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str | None] = mapped_column(Text)
    timestamp: Mapped[datetime] = mapped_column(server_default=func.now())
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
