import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.features.admin.enums.admin_enums import PlatformAccountKind
from app.shared.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum

DISPLAY_NAME_LENGTH = 120


class PlatformAdmin(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """The only local accounts in Marsad. An administrator comes from the CLI; a partner is added
    by another account in Settings. Both kinds have exactly the same access, and no account can
    change another one."""

    __tablename__ = "platform_admins"

    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    last_login_at: Mapped[datetime | None]
    display_name: Mapped[str | None] = mapped_column(String(DISPLAY_NAME_LENGTH))
    kind: Mapped[PlatformAccountKind] = mapped_column(
        str_enum(PlatformAccountKind, "platform_account_kind"),
        default=PlatformAccountKind.ADMINISTRATOR,
        server_default=PlatformAccountKind.ADMINISTRATOR.value,
    )
    added_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("platform_admins.id", ondelete="SET NULL")
    )
    # When the holder last changed their own password. Admin tokens issued before it are refused,
    # so a password someone else chose (or knew) stops working everywhere at once.
    password_changed_at: Mapped[datetime | None]
