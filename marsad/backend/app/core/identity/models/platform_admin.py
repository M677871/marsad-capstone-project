from datetime import datetime

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class PlatformAdmin(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Mrsad's own local account — the ONE deliberate exception to "no local accounts" (spec §4.2).

    Scoped to platform-level actions (onboarding universities); never grants access to any
    university's attendance, proctoring, or student data.
    """

    __tablename__ = "platform_admins"

    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    last_login_at: Mapped[datetime | None]
