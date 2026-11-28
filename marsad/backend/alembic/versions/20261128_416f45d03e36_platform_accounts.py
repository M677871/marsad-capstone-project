"""platform accounts: partners, display names, password changes

Revision ID: 416f45d03e36
Revises: 2349f6f9f422
Create Date: 2026-11-28 13:06:39.098784

Every existing row becomes an administrator (the server default). A partner is an account another
account added in Settings; both kinds have the same access.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "416f45d03e36"
down_revision: str | Sequence[str] | None = "2349f6f9f422"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "platform_admins", sa.Column("display_name", sa.String(length=120), nullable=True)
    )
    op.add_column(
        "platform_admins",
        sa.Column(
            "kind",
            sa.Enum(
                "administrator",
                "partner",
                name="platform_account_kind",
                native_enum=False,
                create_constraint=False,
                length=32,
            ),
            server_default="administrator",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_platform_admins_platform_account_kind"),
        "platform_admins",
        "kind IN ('administrator', 'partner')",
    )
    op.add_column("platform_admins", sa.Column("added_by_id", sa.Uuid(), nullable=True))
    op.add_column(
        "platform_admins",
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        op.f("fk_platform_admins_added_by_id_platform_admins"),
        "platform_admins",
        "platform_admins",
        ["added_by_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_platform_admins_added_by_id_platform_admins"),
        "platform_admins",
        type_="foreignkey",
    )
    op.drop_column("platform_admins", "password_changed_at")
    op.drop_column("platform_admins", "added_by_id")
    op.drop_constraint(
        op.f("ck_platform_admins_platform_account_kind"), "platform_admins", type_="check"
    )
    op.drop_column("platform_admins", "kind")
    op.drop_column("platform_admins", "display_name")
