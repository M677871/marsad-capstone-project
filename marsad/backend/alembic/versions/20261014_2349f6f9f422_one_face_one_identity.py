"""One face, one identity: photo fingerprints and confirmed-distinct pairs (twins).

- `face_photo_hashes`: the SHA-256 of each enrollment photo's file — never the photo — unique per
  university, so one photograph can stand for one student only. Enrollments made before this
  revision simply have no rows; nothing is back-filled (the photos were never kept).
- `confirmed_distinct_pairs`: two students a director confirmed are different people although
  their faces are close (identical twins), with who, why and how close. Stored once per pair, in
  a canonical order (`student_a_id < student_b_id`).

Both tables are new: no existing table, row or constraint changes.

Revision ID: 2349f6f9f422
Revises: f4888564ca02
Create Date: 2026-10-14 20:05:47.752406
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2349f6f9f422"
down_revision: str | Sequence[str] | None = "f4888564ca02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "confirmed_distinct_pairs",
        sa.Column("university_id", sa.Uuid(), nullable=False),
        sa.Column("student_a_id", sa.Uuid(), nullable=False),
        sa.Column("student_b_id", sa.Uuid(), nullable=False),
        sa.Column("confirmed_by", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("similarity", sa.Float(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "student_a_id < student_b_id",
            name=op.f("ck_confirmed_distinct_pairs_canonical_order"),
        ),
        sa.ForeignKeyConstraint(
            ["student_a_id"],
            ["students.id"],
            name=op.f("fk_confirmed_distinct_pairs_student_a_id_students"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["student_b_id"],
            ["students.id"],
            name=op.f("fk_confirmed_distinct_pairs_student_b_id_students"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["university_id"],
            ["universities.id"],
            name=op.f("fk_confirmed_distinct_pairs_university_id_universities"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_confirmed_distinct_pairs")),
        sa.UniqueConstraint(
            "university_id",
            "student_a_id",
            "student_b_id",
            name="uq_confirmed_distinct_pairs_pair",
        ),
    )
    op.create_index(
        "ix_confirmed_distinct_pairs_student_b_id",
        "confirmed_distinct_pairs",
        ["student_b_id"],
        unique=False,
    )
    op.create_table(
        "face_photo_hashes",
        sa.Column("university_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_face_photo_hashes_student_id_students"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["university_id"],
            ["universities.id"],
            name=op.f("fk_face_photo_hashes_university_id_universities"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_face_photo_hashes")),
        sa.UniqueConstraint(
            "university_id", "sha256", name=op.f("uq_face_photo_hashes_university_id_sha256")
        ),
    )
    op.create_index(
        "ix_face_photo_hashes_student_id", "face_photo_hashes", ["student_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_face_photo_hashes_student_id", table_name="face_photo_hashes")
    op.drop_table("face_photo_hashes")
    op.drop_index("ix_confirmed_distinct_pairs_student_b_id", table_name="confirmed_distinct_pairs")
    op.drop_table("confirmed_distinct_pairs")
