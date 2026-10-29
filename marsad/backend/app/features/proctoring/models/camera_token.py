"""A room camera's pairing code, stored only as a hash."""

import uuid
from datetime import datetime

from sqlalchemy import (
    ForeignKey,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import ACTOR_ID_LENGTH, Base, CreatedAtMixin, UUIDPrimaryKeyMixin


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
