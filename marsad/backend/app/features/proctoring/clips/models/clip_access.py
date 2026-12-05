import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    Index,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.database import ACTOR_ID_LENGTH, Base, UUIDPrimaryKeyMixin, str_enum
from app.shared.middleware.authenticate import Role


class ProctoringClipAccess(UUIDPrimaryKeyMixin, Base):
    """One request for a clip's video: who, when, and which bytes (spec: log every playback)."""

    __tablename__ = "proctoring_clip_access_log"
    __table_args__ = (Index("ix_proctoring_clip_access_log_clip_at", "clip_id", "accessed_at"),)

    clip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("proctoring_clips.id", ondelete="RESTRICT")
    )
    accessed_by: Mapped[str] = mapped_column(String(ACTOR_ID_LENGTH))
    accessed_by_role: Mapped[Role] = mapped_column(str_enum(Role, "clip_viewer_role"))
    accessed_at: Mapped[datetime]
    byte_start: Mapped[int] = mapped_column(BigInteger)
    byte_end: Mapped[int] = mapped_column(BigInteger)
