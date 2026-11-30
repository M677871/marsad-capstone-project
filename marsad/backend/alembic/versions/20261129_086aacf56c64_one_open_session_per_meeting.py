"""one open attendance session per meeting

Revision ID: 086aacf56c64
Revises: 416f45d03e36
Create Date: 2026-11-29 16:44:56

A meeting (a course at one start instant) may have at most one attendance session that is not
finalized, so two starts at once cannot split one class into two registers. The application also
refuses to start a meeting whose register is already finalized (QA B8); finalized sessions are not
covered by this index, so databases that already hold such a duplicate still upgrade.

A database that already holds two OPEN sessions for one meeting cannot take the index. The upgrade
then stops and names those meetings, so a person decides which session to keep (finalize or end
one of them, then run the upgrade again); nothing is changed automatically.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "086aacf56c64"
down_revision: str | Sequence[str] | None = "416f45d03e36"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_sessions = sa.table(
    "attendance_sessions",
    sa.column("id", sa.Uuid()),
    sa.column("course_id", sa.Uuid()),
    sa.column("session_date", sa.Date()),
    sa.column("start_time", sa.DateTime(timezone=True)),
    sa.column("status", sa.String()),
)


def _open_duplicates() -> list[sa.Row[tuple[object, ...]]]:
    meeting = (_sessions.c.course_id, _sessions.c.session_date, _sessions.c.start_time)
    statement = (
        sa.select(*meeting, sa.func.count(_sessions.c.id))
        .where(_sessions.c.status != "finalized")
        .group_by(*meeting)
        .having(sa.func.count(_sessions.c.id) > 1)
    )
    return list(op.get_bind().execute(statement))


def upgrade() -> None:
    duplicates = _open_duplicates()
    if duplicates:
        meetings = "; ".join(
            f"course {course} on {day} at {start} ({count} open sessions)"
            for course, day, start, count in duplicates
        )
        raise RuntimeError(
            "Cannot add the one-open-session-per-meeting index: these meetings already have more "
            f"than one open attendance session: {meetings}. Finalize or end the extra session(s) "
            "in Marsad, then run `alembic upgrade head` again."
        )
    op.create_index(
        "uq_attendance_sessions_open_meeting",
        "attendance_sessions",
        ["course_id", "session_date", "start_time"],
        unique=True,
        postgresql_where=sa.text("status <> 'finalized'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_attendance_sessions_open_meeting",
        table_name="attendance_sessions",
        postgresql_where=sa.text("status <> 'finalized'"),
    )
