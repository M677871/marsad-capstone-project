"""keep each notification's message text

Revision ID: 5d1c2e7a9b40
Revises: 086aacf56c64
Create Date: 2026-11-30 19:30:00

A failed notice can now be sent again from the Notifications page. A warning letter states the
absence count at the moment it fired, which nothing else records, so retrying it word for word
needs the message itself: `subject` and `body` are written when the notice is queued. Rows written
before this revision keep NULL and cannot be retried (the page does not offer it).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5d1c2e7a9b40"
down_revision: str | Sequence[str] | None = "086aacf56c64"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("notifications_log", sa.Column("subject", sa.Text(), nullable=True))
    op.add_column("notifications_log", sa.Column("body", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("notifications_log", "body")
    op.drop_column("notifications_log", "subject")
