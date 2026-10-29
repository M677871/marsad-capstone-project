import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import SIS_ID_LENGTH, Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum
from app.core.enums import SyncStatus


class University(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An onboarded university (tenant). Its identity and branding live in the SIS.

    The logo is never stored here — it is fetched live from the SIS (spec §7, principle 8).
    """

    __tablename__ = "universities"

    sis_university_id: Mapped[str] = mapped_column(String(SIS_ID_LENGTH), unique=True)
    # Cached from the SIS on each sync; NULL until the first successful sync.
    name: Mapped[str | None] = mapped_column(String(255))
    # IANA timezone used to interpret section schedules ("what is happening right now").
    timezone: Mapped[str] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    onboarded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("platform_admins.id", ondelete="SET NULL")
    )
    last_sync_attempt_at: Mapped[datetime | None]
    last_synced_at: Mapped[datetime | None]
    last_sync_status: Mapped[SyncStatus | None] = mapped_column(str_enum(SyncStatus, "sync_status"))
    last_sync_error: Mapped[str | None] = mapped_column(Text)
