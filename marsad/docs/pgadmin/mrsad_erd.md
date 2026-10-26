# Mrsad ERD (PostgreSQL)

Mrsad's database as PostgreSQL itself describes it. Not the Mock SIS.
- **Every table** is shown, with its columns in their real order.
- **Every type** is exactly what the catalog reports. It comes from `format_type()`, which is what
  `psql \d` and pgAdmin show: `character varying(255)`, `timestamp with time zone`,
  `vector(512)`, and so on.

It was generated from a database migrated to Alembic head `ac018e9d954b`, not drawn by hand:
23 tables, 205 columns, 43 foreign keys.

![Mrsad ERD](mrsad_erd.svg)

For documents, there is a PNG: [`mrsad_erd.png`](mrsad_erd.png). To open the same schema in
pgAdmin's own ERD tool, see [README.md](README.md).

**How to read it:**
- **PK** marks a primary key and **FK** a foreign key.
- Each link runs from the referenced key (a bar: *one*) to the referencing column (a crow's
  foot: *many*).
- A bar at both ends means one-to-one. There is one: `absence_automation_config.course_id` is
  unique, so each course has at most one configuration.

## Every column and its PostgreSQL type

### Tenancy and the local admin account

#### `public.universities`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `sis_university_id` | `character varying(64)` | NOT NULL | UNIQUE |
| 2 | `name` | `character varying(255)` | NULL |  |
| 3 | `timezone` | `character varying(64)` | NOT NULL |  |
| 4 | `is_active` | `boolean` | NOT NULL |  |
| 5 | `onboarded_by` | `uuid` | NULL | FK → `platform_admins.id` |
| 6 | `last_sync_attempt_at` | `timestamp with time zone` | NULL |  |
| 7 | `last_synced_at` | `timestamp with time zone` | NULL |  |
| 8 | `last_sync_status` | `character varying(32)` | NULL |  |
| 9 | `last_sync_error` | `text` | NULL |  |
| 10 | `id` | `uuid` | NOT NULL | PK |
| 11 | `updated_at` | `timestamp with time zone` | NOT NULL |  |
| 12 | `created_at` | `timestamp with time zone` | NOT NULL |  |

#### `public.platform_admins`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `email` | `character varying(320)` | NOT NULL | UNIQUE |
| 2 | `password_hash` | `character varying(255)` | NOT NULL |  |
| 3 | `last_login_at` | `timestamp with time zone` | NULL |  |
| 4 | `id` | `uuid` | NOT NULL | PK |
| 5 | `updated_at` | `timestamp with time zone` | NOT NULL |  |
| 6 | `created_at` | `timestamp with time zone` | NOT NULL |  |

### SIS reference data (Mrsad's synced copy, not the SIS database)

#### `public.students`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `university_id` | `uuid` | NOT NULL | FK → `universities.id` |
| 2 | `sis_student_id` | `character varying(64)` | NOT NULL |  |
| 3 | `sis_user_id` | `character varying(64)` | NOT NULL |  |
| 4 | `name` | `character varying(255)` | NOT NULL |  |
| 5 | `student_number` | `character varying(64)` | NOT NULL |  |
| 6 | `email` | `character varying(320)` | NOT NULL |  |
| 7 | `phone` | `character varying(32)` | NULL |  |
| 8 | `status` | `character varying(32)` | NOT NULL |  |
| 9 | `synced_at` | `timestamp with time zone` | NOT NULL |  |
| 10 | `id` | `uuid` | NOT NULL | PK |

Unique together: `(university_id, sis_student_id)`.

#### `public.instructors`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `university_id` | `uuid` | NOT NULL | FK → `universities.id` |
| 2 | `sis_instructor_id` | `character varying(64)` | NOT NULL |  |
| 3 | `sis_user_id` | `character varying(64)` | NOT NULL |  |
| 4 | `name` | `character varying(255)` | NOT NULL |  |
| 5 | `email` | `character varying(320)` | NOT NULL |  |
| 6 | `phone` | `character varying(32)` | NULL |  |
| 7 | `synced_at` | `timestamp with time zone` | NOT NULL |  |
| 8 | `id` | `uuid` | NOT NULL | PK |

Unique together: `(university_id, sis_instructor_id)`.

#### `public.semesters`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `university_id` | `uuid` | NOT NULL | FK → `universities.id` |
| 2 | `sis_semester_id` | `character varying(64)` | NOT NULL |  |
| 3 | `name` | `character varying(100)` | NOT NULL |  |
| 4 | `start_date` | `date` | NOT NULL |  |
| 5 | `end_date` | `date` | NOT NULL |  |
| 6 | `synced_at` | `timestamp with time zone` | NOT NULL |  |
| 7 | `id` | `uuid` | NOT NULL | PK |

Unique together: `(university_id, sis_semester_id)`.

#### `public.courses`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `university_id` | `uuid` | NOT NULL | FK → `universities.id` |
| 2 | `sis_course_id` | `character varying(64)` | NOT NULL |  |
| 3 | `course_code` | `character varying(32)` | NOT NULL |  |
| 4 | `course_name` | `character varying(255)` | NOT NULL |  |
| 5 | `synced_at` | `timestamp with time zone` | NOT NULL |  |
| 6 | `id` | `uuid` | NOT NULL | PK |

Unique together: `(university_id, sis_course_id)`.

#### `public.course_sections`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `university_id` | `uuid` | NOT NULL | FK → `universities.id` |
| 2 | `sis_section_id` | `character varying(64)` | NOT NULL |  |
| 3 | `course_id` | `uuid` | NOT NULL | FK → `courses.id` |
| 4 | `semester_id` | `uuid` | NOT NULL | FK → `semesters.id` |
| 5 | `instructor_id` | `uuid` | NULL | FK → `instructors.id` |
| 6 | `section_name` | `character varying(32)` | NOT NULL |  |
| 7 | `room` | `character varying(100)` | NULL |  |
| 8 | `synced_at` | `timestamp with time zone` | NOT NULL |  |
| 9 | `id` | `uuid` | NOT NULL | PK |

Unique together: `(university_id, sis_section_id)`.

#### `public.section_schedule`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `section_id` | `uuid` | NOT NULL | FK → `course_sections.id` |
| 2 | `sis_schedule_id` | `character varying(64)` | NOT NULL |  |
| 3 | `day_of_week` | `character varying(32)` | NOT NULL |  |
| 4 | `start_time` | `time without time zone` | NOT NULL |  |
| 5 | `end_time` | `time without time zone` | NOT NULL |  |
| 6 | `synced_at` | `timestamp with time zone` | NOT NULL |  |
| 7 | `id` | `uuid` | NOT NULL | PK |

Unique together: `(section_id, sis_schedule_id)`.

#### `public.instructor_assignments`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `instructor_id` | `uuid` | NOT NULL | PK, FK → `instructors.id` |
| 2 | `section_id` | `uuid` | NOT NULL | PK, FK → `course_sections.id` |
| 3 | `synced_at` | `timestamp with time zone` | NOT NULL |  |

Composite primary key: `(instructor_id, section_id)`.

#### `public.section_enrollments`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `section_id` | `uuid` | NOT NULL | FK → `course_sections.id` |
| 2 | `student_id` | `uuid` | NOT NULL | FK → `students.id` |
| 3 | `status` | `character varying(32)` | NOT NULL |  |
| 4 | `first_synced_at` | `timestamp with time zone` | NOT NULL |  |
| 5 | `dropped_at` | `timestamp with time zone` | NULL |  |
| 6 | `synced_at` | `timestamp with time zone` | NOT NULL |  |
| 7 | `id` | `uuid` | NOT NULL | PK |

Unique together: `(section_id, student_id)`.

### Face enrollment

#### `public.face_embeddings`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `student_id` | `uuid` | NOT NULL | FK → `students.id` |
| 2 | `embedding` | `vector(512)` | NOT NULL |  |
| 3 | `model_version` | `character varying(64)` | NOT NULL |  |
| 4 | `id` | `uuid` | NOT NULL | PK |
| 5 | `created_at` | `timestamp with time zone` | NOT NULL |  |

### Attendance

#### `public.attendance_sessions`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `university_id` | `uuid` | NOT NULL | FK → `universities.id` |
| 2 | `course_id` | `uuid` | NOT NULL | FK → `courses.id` |
| 3 | `section_ids` | `uuid[]` | NOT NULL |  |
| 4 | `instructor_id` | `uuid` | NULL | FK → `instructors.id` |
| 5 | `source` | `character varying(32)` | NOT NULL |  |
| 6 | `adhoc_session_id` | `uuid` | NULL | FK → `adhoc_attendance_sessions.id` |
| 7 | `session_date` | `date` | NOT NULL |  |
| 8 | `start_time` | `timestamp with time zone` | NOT NULL |  |
| 9 | `end_time` | `timestamp with time zone` | NOT NULL |  |
| 10 | `status` | `character varying(32)` | NOT NULL |  |
| 11 | `started_by` | `character varying(64)` | NOT NULL |  |
| 12 | `ended_at` | `timestamp with time zone` | NULL |  |
| 13 | `finalized_at` | `timestamp with time zone` | NULL |  |
| 14 | `finalized_by` | `character varying(64)` | NULL |  |
| 15 | `id` | `uuid` | NOT NULL | PK |
| 16 | `created_at` | `timestamp with time zone` | NOT NULL |  |

#### `public.adhoc_attendance_sessions`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `section_id` | `uuid` | NOT NULL | FK → `course_sections.id` |
| 2 | `instructor_id` | `uuid` | NOT NULL | FK → `instructors.id` |
| 3 | `date` | `date` | NOT NULL |  |
| 4 | `start_time` | `time without time zone` | NOT NULL |  |
| 5 | `end_time` | `time without time zone` | NOT NULL |  |
| 6 | `id` | `uuid` | NOT NULL | PK |
| 7 | `created_at` | `timestamp with time zone` | NOT NULL |  |

#### `public.attendance`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `session_id` | `uuid` | NOT NULL | FK → `attendance_sessions.id` |
| 2 | `student_id` | `uuid` | NOT NULL | FK → `students.id` |
| 3 | `section_id` | `uuid` | NOT NULL | FK → `course_sections.id` |
| 4 | `timestamp` | `timestamp with time zone` | NOT NULL |  |
| 5 | `status` | `character varying(32)` | NOT NULL |  |
| 6 | `confidence` | `double precision` | NULL |  |
| 7 | `marked_by` | `character varying(80)` | NOT NULL |  |
| 8 | `review_status` | `character varying(32)` | NOT NULL |  |
| 9 | `id` | `uuid` | NOT NULL | PK |
| 10 | `updated_at` | `timestamp with time zone` | NOT NULL |  |
| 11 | `created_at` | `timestamp with time zone` | NOT NULL |  |

Unique together: `(session_id, student_id)`.

### Exams and proctoring

#### `public.exam_sessions`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `university_id` | `uuid` | NOT NULL | FK → `universities.id` |
| 2 | `course_section_ids` | `uuid[]` | NOT NULL |  |
| 3 | `created_by` | `character varying(64)` | NOT NULL |  |
| 4 | `start_time` | `timestamp with time zone` | NOT NULL |  |
| 5 | `scheduled_end` | `timestamp with time zone` | NOT NULL |  |
| 6 | `grace_minutes` | `integer` | NOT NULL |  |
| 7 | `status` | `character varying(32)` | NOT NULL |  |
| 8 | `pre_attendance_closed_at` | `timestamp with time zone` | NULL |  |
| 9 | `ended_at` | `timestamp with time zone` | NULL |  |
| 10 | `id` | `uuid` | NOT NULL | PK |
| 11 | `created_at` | `timestamp with time zone` | NOT NULL |  |

#### `public.exam_pre_attendance`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `exam_session_id` | `uuid` | NOT NULL | FK → `exam_sessions.id` |
| 2 | `student_id` | `uuid` | NOT NULL | FK → `students.id` |
| 3 | `course_id` | `uuid` | NOT NULL | FK → `courses.id` |
| 4 | `section_id` | `uuid` | NOT NULL | FK → `course_sections.id` |
| 5 | `status` | `character varying(32)` | NOT NULL |  |
| 6 | `first_detected_at` | `timestamp with time zone` | NULL |  |
| 7 | `confidence` | `double precision` | NULL |  |
| 8 | `notified_at` | `timestamp with time zone` | NULL |  |
| 9 | `id` | `uuid` | NOT NULL | PK |

Unique together: `(exam_session_id, student_id)`.

#### `public.proctoring_events`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `exam_session_id` | `uuid` | NOT NULL | FK → `exam_sessions.id` |
| 2 | `student_id` | `uuid` | NULL | FK → `students.id` |
| 3 | `camera_id` | `character varying(64)` | NOT NULL |  |
| 4 | `event_type` | `character varying(32)` | NOT NULL |  |
| 5 | `confidence` | `double precision` | NOT NULL |  |
| 6 | `timestamp` | `timestamp with time zone` | NOT NULL |  |
| 7 | `ended_at` | `timestamp with time zone` | NULL |  |
| 8 | `review_status` | `character varying(32)` | NOT NULL |  |
| 9 | `reviewed_by` | `character varying(64)` | NULL |  |
| 10 | `reviewed_at` | `timestamp with time zone` | NULL |  |
| 11 | `details` | `jsonb` | NOT NULL |  |
| 12 | `id` | `uuid` | NOT NULL | PK |

#### `public.camera_tokens`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `exam_session_id` | `uuid` | NOT NULL | FK → `exam_sessions.id` |
| 2 | `code_hash` | `character varying(128)` | NOT NULL | UNIQUE |
| 3 | `label` | `character varying(100)` | NOT NULL |  |
| 4 | `created_by` | `character varying(64)` | NOT NULL |  |
| 5 | `expires_at` | `timestamp with time zone` | NOT NULL |  |
| 6 | `revoked_at` | `timestamp with time zone` | NULL |  |
| 7 | `id` | `uuid` | NOT NULL | PK |
| 8 | `created_at` | `timestamp with time zone` | NOT NULL |  |

### Absence automation

#### `public.absence_automation_config`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `course_id` | `uuid` | NOT NULL | FK → `courses.id`, UNIQUE |
| 2 | `warning_threshold` | `integer` | NOT NULL |  |
| 3 | `drop_threshold` | `integer` | NOT NULL |  |
| 4 | `re_ask_interval` | `integer` | NOT NULL |  |
| 5 | `updated_by` | `character varying(64)` | NOT NULL |  |
| 6 | `id` | `uuid` | NOT NULL | PK |
| 7 | `updated_at` | `timestamp with time zone` | NOT NULL |  |
| 8 | `created_at` | `timestamp with time zone` | NOT NULL |  |

#### `public.absence_automation_state`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `student_id` | `uuid` | NOT NULL | FK → `students.id` |
| 2 | `course_id` | `uuid` | NOT NULL | FK → `courses.id` |
| 3 | `semester_id` | `uuid` | NOT NULL | FK → `semesters.id` |
| 4 | `section_id` | `uuid` | NOT NULL | FK → `course_sections.id` |
| 5 | `warning_sent_at` | `timestamp with time zone` | NULL |  |
| 6 | `count_at_last_no` | `integer` | NULL |  |
| 7 | `dropped_at` | `timestamp with time zone` | NULL |  |
| 8 | `id` | `uuid` | NOT NULL | PK |
| 9 | `updated_at` | `timestamp with time zone` | NOT NULL |  |
| 10 | `created_at` | `timestamp with time zone` | NOT NULL |  |

Unique together: `(student_id, course_id, semester_id)`.

#### `public.drop_decision_prompts`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `student_id` | `uuid` | NOT NULL | FK → `students.id` |
| 2 | `course_id` | `uuid` | NOT NULL | FK → `courses.id` |
| 3 | `section_id` | `uuid` | NOT NULL | FK → `course_sections.id` |
| 4 | `semester_id` | `uuid` | NOT NULL | FK → `semesters.id` |
| 5 | `absence_count` | `integer` | NOT NULL |  |
| 6 | `status` | `character varying(32)` | NOT NULL |  |
| 7 | `last_error` | `text` | NULL |  |
| 8 | `decided_by` | `character varying(64)` | NULL |  |
| 9 | `decided_at` | `timestamp with time zone` | NULL |  |
| 10 | `reason` | `text` | NULL |  |
| 11 | `id` | `uuid` | NOT NULL | PK |
| 12 | `created_at` | `timestamp with time zone` | NOT NULL |  |

### Audit logs

#### `public.notifications_log`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `recipient_type` | `character varying(32)` | NOT NULL |  |
| 2 | `recipient_id` | `uuid` | NOT NULL |  |
| 3 | `recipient_address` | `character varying(320)` | NULL |  |
| 4 | `channel` | `character varying(32)` | NOT NULL |  |
| 5 | `type` | `character varying(32)` | NOT NULL |  |
| 6 | `status` | `character varying(32)` | NOT NULL |  |
| 7 | `error` | `text` | NULL |  |
| 8 | `dedupe_key` | `character varying(255)` | NOT NULL | UNIQUE |
| 9 | `related_course_id` | `uuid` | NULL | FK → `courses.id` |
| 10 | `related_student_id` | `uuid` | NULL | FK → `students.id` |
| 11 | `sent_at` | `timestamp with time zone` | NULL |  |
| 12 | `id` | `uuid` | NOT NULL | PK |
| 13 | `created_at` | `timestamp with time zone` | NOT NULL |  |

#### `public.manual_override_log`

| # | Column | Type | Null | Key |
|---|---|---|---|---|
| 1 | `performed_by` | `character varying(64)` | NOT NULL |  |
| 2 | `performed_by_role` | `character varying(32)` | NOT NULL |  |
| 3 | `action_type` | `character varying(64)` | NOT NULL |  |
| 4 | `target_record_id` | `character varying(64)` | NOT NULL |  |
| 5 | `reason` | `text` | NULL |  |
| 6 | `timestamp` | `timestamp with time zone` | NOT NULL |  |
| 7 | `details` | `jsonb` | NOT NULL |  |
| 8 | `id` | `uuid` | NOT NULL | PK |
