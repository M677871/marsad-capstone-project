from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "ac018e9d954b"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "manual_override_log",
        sa.Column("performed_by", sa.String(length=64), nullable=False),
        sa.Column("performed_by_role", sa.String(length=32), nullable=False),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column("target_record_id", sa.String(length=64), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "timestamp", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_manual_override_log")),
    )
    op.create_index(
        "ix_manual_override_log_target", "manual_override_log", ["target_record_id"], unique=False
    )
    op.create_table(
        "platform_admins",
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_admins")),
        sa.UniqueConstraint("email", name=op.f("uq_platform_admins_email")),
    )
    op.create_table(
        "universities",
        sa.Column("sis_university_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("onboarded_by", sa.Uuid(), nullable=True),
        sa.Column("last_sync_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_sync_status",
            sa.Enum(
                "ok",
                "failed",
                name="sync_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("last_sync_error", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["onboarded_by"],
            ["platform_admins.id"],
            name=op.f("fk_universities_onboarded_by_platform_admins"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_universities")),
        sa.UniqueConstraint("sis_university_id", name=op.f("uq_universities_sis_university_id")),
    )
    op.create_table(
        "courses",
        sa.Column("university_id", sa.Uuid(), nullable=False),
        sa.Column("sis_course_id", sa.String(length=64), nullable=False),
        sa.Column("course_code", sa.String(length=32), nullable=False),
        sa.Column("course_name", sa.String(length=255), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["university_id"],
            ["universities.id"],
            name=op.f("fk_courses_university_id_universities"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_courses")),
        sa.UniqueConstraint(
            "university_id", "sis_course_id", name=op.f("uq_courses_university_id_sis_course_id")
        ),
    )
    op.create_table(
        "exam_sessions",
        sa.Column("university_id", sa.Uuid(), nullable=False),
        sa.Column("course_section_ids", sa.ARRAY(sa.Uuid()), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scheduled_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("grace_minutes", sa.Integer(), server_default=sa.text("15"), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pre_attendance",
                "monitoring",
                "ended",
                name="exam_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("pre_attendance_closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "cardinality(course_section_ids) >= 1", name=op.f("ck_exam_sessions_has_sections")
        ),
        sa.CheckConstraint("grace_minutes >= 0", name=op.f("ck_exam_sessions_grace_not_negative")),
        sa.CheckConstraint(
            "scheduled_end > start_time", name=op.f("ck_exam_sessions_end_after_start")
        ),
        sa.ForeignKeyConstraint(
            ["university_id"],
            ["universities.id"],
            name=op.f("fk_exam_sessions_university_id_universities"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exam_sessions")),
    )
    op.create_index(
        "ix_exam_sessions_university_status",
        "exam_sessions",
        ["university_id", "status"],
        unique=False,
    )
    op.create_table(
        "instructors",
        sa.Column("university_id", sa.Uuid(), nullable=False),
        sa.Column("sis_instructor_id", sa.String(length=64), nullable=False),
        sa.Column("sis_user_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["university_id"],
            ["universities.id"],
            name=op.f("fk_instructors_university_id_universities"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_instructors")),
        sa.UniqueConstraint(
            "university_id",
            "sis_instructor_id",
            name=op.f("uq_instructors_university_id_sis_instructor_id"),
        ),
    )
    op.create_index(
        "ix_instructors_university_sis_user",
        "instructors",
        ["university_id", "sis_user_id"],
        unique=False,
    )
    op.create_table(
        "semesters",
        sa.Column("university_id", sa.Uuid(), nullable=False),
        sa.Column("sis_semester_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["university_id"],
            ["universities.id"],
            name=op.f("fk_semesters_university_id_universities"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_semesters")),
        sa.UniqueConstraint(
            "university_id",
            "sis_semester_id",
            name=op.f("uq_semesters_university_id_sis_semester_id"),
        ),
    )
    op.create_table(
        "students",
        sa.Column("university_id", sa.Uuid(), nullable=False),
        sa.Column("sis_student_id", sa.String(length=64), nullable=False),
        sa.Column("sis_user_id", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("student_number", sa.String(length=64), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "active",
                "inactive",
                name="student_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["university_id"],
            ["universities.id"],
            name=op.f("fk_students_university_id_universities"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_students")),
        sa.UniqueConstraint(
            "university_id", "sis_student_id", name=op.f("uq_students_university_id_sis_student_id")
        ),
    )
    op.create_index(
        "ix_students_university_sis_user",
        "students",
        ["university_id", "sis_user_id"],
        unique=False,
    )
    op.create_table(
        "absence_automation_config",
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("warning_threshold", sa.Integer(), nullable=False),
        sa.Column("drop_threshold", sa.Integer(), nullable=False),
        sa.Column("re_ask_interval", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("updated_by", sa.String(length=64), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "drop_threshold >= warning_threshold",
            name=op.f("ck_absence_automation_config_drop_after_warning"),
        ),
        sa.CheckConstraint(
            "re_ask_interval >= 1", name=op.f("ck_absence_automation_config_re_ask_positive")
        ),
        sa.CheckConstraint(
            "warning_threshold >= 1", name=op.f("ck_absence_automation_config_warning_positive")
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_absence_automation_config_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_absence_automation_config")),
        sa.UniqueConstraint("course_id", name=op.f("uq_absence_automation_config_course_id")),
    )
    op.create_table(
        "camera_tokens",
        sa.Column("exam_session_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=128), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["exam_session_id"],
            ["exam_sessions.id"],
            name=op.f("fk_camera_tokens_exam_session_id_exam_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_camera_tokens")),
        sa.UniqueConstraint("code_hash", name=op.f("uq_camera_tokens_code_hash")),
    )
    op.create_index(
        op.f("ix_camera_tokens_exam_session_id"), "camera_tokens", ["exam_session_id"], unique=False
    )
    op.create_table(
        "course_sections",
        sa.Column("university_id", sa.Uuid(), nullable=False),
        sa.Column("sis_section_id", sa.String(length=64), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("semester_id", sa.Uuid(), nullable=False),
        sa.Column("instructor_id", sa.Uuid(), nullable=True),
        sa.Column("section_name", sa.String(length=32), nullable=False),
        sa.Column("room", sa.String(length=100), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_course_sections_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["instructor_id"],
            ["instructors.id"],
            name=op.f("fk_course_sections_instructor_id_instructors"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["semester_id"],
            ["semesters.id"],
            name=op.f("fk_course_sections_semester_id_semesters"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["university_id"],
            ["universities.id"],
            name=op.f("fk_course_sections_university_id_universities"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course_sections")),
        sa.UniqueConstraint(
            "university_id",
            "sis_section_id",
            name=op.f("uq_course_sections_university_id_sis_section_id"),
        ),
    )
    op.create_index(
        "ix_course_sections_course_semester",
        "course_sections",
        ["course_id", "semester_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_course_sections_instructor_id"), "course_sections", ["instructor_id"], unique=False
    )
    op.create_table(
        "face_embeddings",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.vector.VECTOR(dim=512), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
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
            name=op.f("fk_face_embeddings_student_id_students"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_face_embeddings")),
    )
    op.create_index(
        "ix_face_embeddings_embedding_hnsw",
        "face_embeddings",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.create_index(
        "ix_face_embeddings_student_model",
        "face_embeddings",
        ["student_id", "model_version"],
        unique=False,
    )
    op.create_table(
        "notifications_log",
        sa.Column(
            "recipient_type",
            sa.Enum(
                "student",
                "instructor",
                name="recipient_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("recipient_id", sa.Uuid(), nullable=False),
        sa.Column("recipient_address", sa.String(length=320), nullable=True),
        sa.Column(
            "channel",
            sa.Enum(
                "email",
                "whatsapp",
                name="notification_channel",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "type",
            sa.Enum(
                "absence_warning",
                "drop_reminder",
                "exam_absence",
                name="notification_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "sent",
                "failed",
                name="notification_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("dedupe_key", sa.String(length=255), nullable=False),
        sa.Column("related_course_id", sa.Uuid(), nullable=True),
        sa.Column("related_student_id", sa.Uuid(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["related_course_id"],
            ["courses.id"],
            name=op.f("fk_notifications_log_related_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["related_student_id"],
            ["students.id"],
            name=op.f("fk_notifications_log_related_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications_log")),
        sa.UniqueConstraint("dedupe_key", name=op.f("uq_notifications_log_dedupe_key")),
    )
    op.create_index(
        "ix_notifications_log_course_created",
        "notifications_log",
        ["related_course_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "proctoring_events",
        sa.Column("exam_session_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=True),
        sa.Column("camera_id", sa.String(length=64), nullable=False),
        sa.Column(
            "event_type",
            sa.Enum(
                "face_not_visible",
                "multiple_persons",
                "phone_detected",
                name="proctoring_event_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "review_status",
            sa.Enum(
                "unreviewed",
                "confirmed",
                "dismissed",
                name="proctoring_review_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("reviewed_by", sa.String(length=64), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "(review_status = 'unreviewed') = (reviewed_by IS NULL)",
            name=op.f("ck_proctoring_events_reviewer_recorded"),
        ),
        sa.ForeignKeyConstraint(
            ["exam_session_id"],
            ["exam_sessions.id"],
            name=op.f("fk_proctoring_events_exam_session_id_exam_sessions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_proctoring_events_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_proctoring_events")),
    )
    op.create_index(
        "ix_proctoring_events_exam_timestamp",
        "proctoring_events",
        ["exam_session_id", "timestamp"],
        unique=False,
    )
    op.create_index(
        "ix_proctoring_events_student", "proctoring_events", ["student_id"], unique=False
    )
    op.create_table(
        "absence_automation_state",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("semester_id", sa.Uuid(), nullable=False),
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("warning_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("count_at_last_no", sa.Integer(), nullable=True),
        sa.Column("dropped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_absence_automation_state_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["course_sections.id"],
            name=op.f("fk_absence_automation_state_section_id_course_sections"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["semester_id"],
            ["semesters.id"],
            name=op.f("fk_absence_automation_state_semester_id_semesters"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_absence_automation_state_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_absence_automation_state")),
        sa.UniqueConstraint(
            "student_id",
            "course_id",
            "semester_id",
            name=op.f("uq_absence_automation_state_student_id_course_id_semester_id"),
        ),
    )
    op.create_table(
        "adhoc_attendance_sessions",
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("instructor_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "end_time > start_time", name=op.f("ck_adhoc_attendance_sessions_end_after_start")
        ),
        sa.ForeignKeyConstraint(
            ["instructor_id"],
            ["instructors.id"],
            name=op.f("fk_adhoc_attendance_sessions_instructor_id_instructors"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["course_sections.id"],
            name=op.f("fk_adhoc_attendance_sessions_section_id_course_sections"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_adhoc_attendance_sessions")),
    )
    op.create_index(
        "ix_adhoc_attendance_sessions_instructor_date",
        "adhoc_attendance_sessions",
        ["instructor_id", "date"],
        unique=False,
    )
    op.create_table(
        "drop_decision_prompts",
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("semester_id", sa.Uuid(), nullable=False),
        sa.Column("absence_count", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "yes",
                "no",
                "sis_failed",
                name="drop_prompt_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("decided_by", sa.String(length=64), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_drop_decision_prompts_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["course_sections.id"],
            name=op.f("fk_drop_decision_prompts_section_id_course_sections"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["semester_id"],
            ["semesters.id"],
            name=op.f("fk_drop_decision_prompts_semester_id_semesters"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_drop_decision_prompts_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drop_decision_prompts")),
    )
    op.create_index(
        "uq_drop_decision_prompts_open",
        "drop_decision_prompts",
        ["student_id", "course_id", "semester_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'sis_failed')"),
    )
    op.create_table(
        "exam_pre_attendance",
        sa.Column("exam_session_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "present",
                "absent",
                name="pre_attendance_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("first_detected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_exam_pre_attendance_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["exam_session_id"],
            ["exam_sessions.id"],
            name=op.f("fk_exam_pre_attendance_exam_session_id_exam_sessions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["course_sections.id"],
            name=op.f("fk_exam_pre_attendance_section_id_course_sections"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_exam_pre_attendance_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exam_pre_attendance")),
        sa.UniqueConstraint(
            "exam_session_id",
            "student_id",
            name=op.f("uq_exam_pre_attendance_exam_session_id_student_id"),
        ),
    )
    op.create_index(
        "ix_exam_pre_attendance_student_status",
        "exam_pre_attendance",
        ["student_id", "status"],
        unique=False,
    )
    op.create_table(
        "instructor_assignments",
        sa.Column("instructor_id", sa.Uuid(), nullable=False),
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["instructor_id"],
            ["instructors.id"],
            name=op.f("fk_instructor_assignments_instructor_id_instructors"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["course_sections.id"],
            name=op.f("fk_instructor_assignments_section_id_course_sections"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "instructor_id", "section_id", name=op.f("pk_instructor_assignments")
        ),
    )
    op.create_index(
        op.f("ix_instructor_assignments_section_id"),
        "instructor_assignments",
        ["section_id"],
        unique=False,
    )
    op.create_table(
        "section_enrollments",
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "enrolled",
                "dropped",
                name="enrollment_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("first_synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("dropped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["course_sections.id"],
            name=op.f("fk_section_enrollments_section_id_course_sections"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_section_enrollments_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_section_enrollments")),
        sa.UniqueConstraint(
            "section_id", "student_id", name=op.f("uq_section_enrollments_section_id_student_id")
        ),
    )
    op.create_index(
        "ix_section_enrollments_student_status",
        "section_enrollments",
        ["student_id", "status"],
        unique=False,
    )
    op.create_table(
        "section_schedule",
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("sis_schedule_id", sa.String(length=64), nullable=False),
        sa.Column(
            "day_of_week",
            sa.Enum(
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
                "Sunday",
                name="day_of_week",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint(
            "end_time > start_time", name=op.f("ck_section_schedule_end_after_start")
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["course_sections.id"],
            name=op.f("fk_section_schedule_section_id_course_sections"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_section_schedule")),
        sa.UniqueConstraint(
            "section_id",
            "sis_schedule_id",
            name=op.f("uq_section_schedule_section_id_sis_schedule_id"),
        ),
    )
    op.create_table(
        "attendance_sessions",
        sa.Column("university_id", sa.Uuid(), nullable=False),
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("section_ids", sa.ARRAY(sa.Uuid()), nullable=False),
        sa.Column("instructor_id", sa.Uuid(), nullable=True),
        sa.Column(
            "source",
            sa.Enum(
                "schedule",
                "adhoc",
                name="session_source",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("adhoc_session_id", sa.Uuid(), nullable=True),
        sa.Column("session_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "active",
                "ended",
                "finalized",
                name="attendance_session_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("started_by", sa.String(length=64), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finalized_by", sa.String(length=64), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "cardinality(section_ids) >= 1", name=op.f("ck_attendance_sessions_has_sections")
        ),
        sa.CheckConstraint(
            "end_time > start_time", name=op.f("ck_attendance_sessions_end_after_start")
        ),
        sa.ForeignKeyConstraint(
            ["adhoc_session_id"],
            ["adhoc_attendance_sessions.id"],
            name=op.f("fk_attendance_sessions_adhoc_session_id_adhoc_attendance_sessions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_attendance_sessions_course_id_courses"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["instructor_id"],
            ["instructors.id"],
            name=op.f("fk_attendance_sessions_instructor_id_instructors"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["university_id"],
            ["universities.id"],
            name=op.f("fk_attendance_sessions_university_id_universities"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance_sessions")),
    )
    op.create_index(
        "ix_attendance_sessions_course_date",
        "attendance_sessions",
        ["course_id", "session_date"],
        unique=False,
    )
    op.create_index(
        "ix_attendance_sessions_instructor_status",
        "attendance_sessions",
        ["instructor_id", "status"],
        unique=False,
    )
    op.create_table(
        "attendance",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "present",
                "absent",
                name="attendance_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("marked_by", sa.String(length=80), nullable=False),
        sa.Column(
            "review_status",
            sa.Enum(
                "unreviewed",
                "confirmed",
                "overridden",
                name="attendance_review_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "marked_by <> 'ai' OR confidence IS NOT NULL",
            name=op.f("ck_attendance_ai_mark_has_confidence"),
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["course_sections.id"],
            name=op.f("fk_attendance_section_id_course_sections"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["attendance_sessions.id"],
            name=op.f("fk_attendance_session_id_attendance_sessions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_attendance_student_id_students"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance")),
        sa.UniqueConstraint(
            "session_id", "student_id", name=op.f("uq_attendance_session_id_student_id")
        ),
    )
    op.create_index(
        "ix_attendance_student_status", "attendance", ["student_id", "status"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_attendance_student_status", table_name="attendance")
    op.drop_table("attendance")
    op.drop_index("ix_attendance_sessions_instructor_status", table_name="attendance_sessions")
    op.drop_index("ix_attendance_sessions_course_date", table_name="attendance_sessions")
    op.drop_table("attendance_sessions")
    op.drop_table("section_schedule")
    op.drop_index("ix_section_enrollments_student_status", table_name="section_enrollments")
    op.drop_table("section_enrollments")
    op.drop_index(op.f("ix_instructor_assignments_section_id"), table_name="instructor_assignments")
    op.drop_table("instructor_assignments")
    op.drop_index("ix_exam_pre_attendance_student_status", table_name="exam_pre_attendance")
    op.drop_table("exam_pre_attendance")
    op.drop_index(
        "uq_drop_decision_prompts_open",
        table_name="drop_decision_prompts",
        postgresql_where=sa.text("status IN ('pending', 'sis_failed')"),
    )
    op.drop_table("drop_decision_prompts")
    op.drop_index(
        "ix_adhoc_attendance_sessions_instructor_date", table_name="adhoc_attendance_sessions"
    )
    op.drop_table("adhoc_attendance_sessions")
    op.drop_table("absence_automation_state")
    op.drop_index("ix_proctoring_events_student", table_name="proctoring_events")
    op.drop_index("ix_proctoring_events_exam_timestamp", table_name="proctoring_events")
    op.drop_table("proctoring_events")
    op.drop_index("ix_notifications_log_course_created", table_name="notifications_log")
    op.drop_table("notifications_log")
    op.drop_index("ix_face_embeddings_student_model", table_name="face_embeddings")
    op.drop_index(
        "ix_face_embeddings_embedding_hnsw",
        table_name="face_embeddings",
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.drop_table("face_embeddings")
    op.drop_index(op.f("ix_course_sections_instructor_id"), table_name="course_sections")
    op.drop_index("ix_course_sections_course_semester", table_name="course_sections")
    op.drop_table("course_sections")
    op.drop_index(op.f("ix_camera_tokens_exam_session_id"), table_name="camera_tokens")
    op.drop_table("camera_tokens")
    op.drop_table("absence_automation_config")
    op.drop_index("ix_students_university_sis_user", table_name="students")
    op.drop_table("students")
    op.drop_table("semesters")
    op.drop_index("ix_instructors_university_sis_user", table_name="instructors")
    op.drop_table("instructors")
    op.drop_index("ix_exam_sessions_university_status", table_name="exam_sessions")
    op.drop_table("exam_sessions")
    op.drop_table("courses")
    op.drop_table("universities")
    op.drop_table("platform_admins")
    op.drop_index("ix_manual_override_log_target", table_name="manual_override_log")
    op.drop_table("manual_override_log")
