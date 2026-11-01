"""Evidence clips for proctoring events, their access log, and the instructor's own flag.

- `proctoring_clips`: one row per event; overlapping events of one student share a recording
  (`recording_id`) and, once encoded, one stored file (`storage_key`). Only the key is stored.
- `proctoring_clip_access_log`: every request for a clip's video — who, when, which bytes.
- `proctoring_events`:
  - a fourth `event_type`, `instructor_flag` ("Flag incident" in the live monitor);
  - `confidence` becomes nullable, but only an instructor flag may leave it empty;
  - `flagged_by` names the instructor, and only an instructor flag has one.

Revision ID: f4888564ca02
Revises: ac018e9d954b
Create Date: 2026-10-06 17:19:16.871543
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f4888564ca02"
down_revision: str | Sequence[str] | None = "ac018e9d954b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EVENT_TYPES_BEFORE = ("face_not_visible", "multiple_persons", "phone_detected")
EVENT_TYPES_AFTER = (*EVENT_TYPES_BEFORE, "instructor_flag")


def _event_type_check(values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"event_type IN ({listed})"


def upgrade() -> None:
    op.create_table(
        "proctoring_clips",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("exam_session_id", sa.Uuid(), nullable=False),
        sa.Column("recording_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.String(length=64), nullable=False),
        sa.Column(
            "scope",
            sa.Enum(
                "zone",
                "full",
                name="clip_scope",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "processing",
                "ready",
                "failed",
                "expired",
                name="clip_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(length=200), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("marker_seconds", sa.Float(), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("failure_reason", sa.String(length=500), nullable=True),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("purge_after", sa.DateTime(timezone=True), nullable=False),
        sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status = 'expired') = (purged_at IS NOT NULL)",
            name=op.f("ck_proctoring_clips_purge_recorded"),
        ),
        sa.CheckConstraint(
            "(status = 'ready') = (storage_key IS NOT NULL)",
            name=op.f("ck_proctoring_clips_file_only_when_ready"),
        ),
        sa.CheckConstraint(
            "status <> 'failed' OR failure_reason IS NOT NULL",
            name=op.f("ck_proctoring_clips_failure_has_reason"),
        ),
        sa.CheckConstraint(
            "status <> 'ready' OR (started_at IS NOT NULL AND ended_at IS NOT NULL "
            "AND duration_seconds IS NOT NULL AND size_bytes IS NOT NULL)",
            name=op.f("ck_proctoring_clips_ready_is_described"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["proctoring_events.id"],
            name=op.f("fk_proctoring_clips_event_id_proctoring_events"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["exam_session_id"],
            ["exam_sessions.id"],
            name=op.f("fk_proctoring_clips_exam_session_id_exam_sessions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_proctoring_clips")),
        sa.UniqueConstraint("event_id", name=op.f("uq_proctoring_clips_event_id")),
    )
    op.create_index(
        "ix_proctoring_clips_recording_id", "proctoring_clips", ["recording_id"], unique=False
    )
    op.create_index(
        "ix_proctoring_clips_status_purge_after",
        "proctoring_clips",
        ["status", "purge_after"],
        unique=False,
    )
    op.create_index(
        "ix_proctoring_clips_storage_key", "proctoring_clips", ["storage_key"], unique=False
    )

    op.create_table(
        "proctoring_clip_access_log",
        sa.Column("clip_id", sa.Uuid(), nullable=False),
        sa.Column("accessed_by", sa.String(length=64), nullable=False),
        sa.Column(
            "accessed_by_role",
            sa.Enum(
                "director",
                "instructor",
                "student",
                name="clip_viewer_role",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("accessed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("byte_start", sa.BigInteger(), nullable=False),
        sa.Column("byte_end", sa.BigInteger(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["clip_id"],
            ["proctoring_clips.id"],
            name=op.f("fk_proctoring_clip_access_log_clip_id_proctoring_clips"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_proctoring_clip_access_log")),
    )
    op.create_index(
        "ix_proctoring_clip_access_log_clip_at",
        "proctoring_clip_access_log",
        ["clip_id", "accessed_at"],
        unique=False,
    )

    # The instructor's own flag. A VARCHAR + CHECK enum (D-DB-7), so a new value is a new CHECK.
    op.drop_constraint(
        op.f("ck_proctoring_events_proctoring_event_type"), "proctoring_events", type_="check"
    )
    op.create_check_constraint(
        op.f("ck_proctoring_events_proctoring_event_type"),
        "proctoring_events",
        _event_type_check(EVENT_TYPES_AFTER),
    )
    op.add_column("proctoring_events", sa.Column("flagged_by", sa.String(length=64), nullable=True))
    op.alter_column(
        "proctoring_events",
        "confidence",
        existing_type=sa.DOUBLE_PRECISION(precision=53),
        nullable=True,
    )
    op.create_check_constraint(
        op.f("ck_proctoring_events_model_event_has_confidence"),
        "proctoring_events",
        "event_type = 'instructor_flag' OR confidence IS NOT NULL",
    )
    op.create_check_constraint(
        op.f("ck_proctoring_events_instructor_flag_has_author"),
        "proctoring_events",
        "(event_type = 'instructor_flag') = (flagged_by IS NOT NULL)",
    )


def downgrade() -> None:
    # Deliberately no data deletion: if instructor flags exist, restoring the old CHECK and the
    # NOT NULL on confidence fails loudly here rather than throwing those flags away.
    op.drop_constraint(
        op.f("ck_proctoring_events_instructor_flag_has_author"), "proctoring_events", type_="check"
    )
    op.drop_constraint(
        op.f("ck_proctoring_events_model_event_has_confidence"), "proctoring_events", type_="check"
    )
    op.alter_column(
        "proctoring_events",
        "confidence",
        existing_type=sa.DOUBLE_PRECISION(precision=53),
        nullable=False,
    )
    op.drop_column("proctoring_events", "flagged_by")
    op.drop_constraint(
        op.f("ck_proctoring_events_proctoring_event_type"), "proctoring_events", type_="check"
    )
    op.create_check_constraint(
        op.f("ck_proctoring_events_proctoring_event_type"),
        "proctoring_events",
        _event_type_check(EVENT_TYPES_BEFORE),
    )

    op.drop_index("ix_proctoring_clip_access_log_clip_at", table_name="proctoring_clip_access_log")
    op.drop_table("proctoring_clip_access_log")
    op.drop_index("ix_proctoring_clips_storage_key", table_name="proctoring_clips")
    op.drop_index("ix_proctoring_clips_status_purge_after", table_name="proctoring_clips")
    op.drop_index("ix_proctoring_clips_recording_id", table_name="proctoring_clips")
    op.drop_table("proctoring_clips")
