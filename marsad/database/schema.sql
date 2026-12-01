-- Marsad database schema, for viewing as an ERD in pgAdmin. Reference only: the Alembic migrations are the source of truth.
--
-- Marsad's own database only: not the Mock SIS database. It includes Marsad's local copy of the
-- SIS reference data (universities, people, courses, sections, enrollments), which the sync
-- maintains, because Marsad's own tables hold foreign keys into it.
--
-- Schema only, no data. Generated, not hand-written: Alembic migrated an empty pgvector
-- database to head, then `pg_dump --schema-only --no-owner --no-privileges` dumped it (the
-- alembic_version bookkeeping table is left out). The migrations in marsad/backend/alembic/
-- remain the source of truth; regenerate this file after any schema change (README.md).
--
-- Needs PostgreSQL with the pgvector extension available (the project's pgvector/pgvector:pg17
-- image has it). Run it in an EMPTY database. It is one transaction: if anything fails,
-- nothing is left half-created.

BEGIN;

--
-- Name: vector; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;

--
-- Name: EXTENSION vector; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION vector IS 'vector data type and ivfflat and hnsw access methods';

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: absence_automation_config; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.absence_automation_config (
    course_id uuid NOT NULL,
    warning_threshold integer NOT NULL,
    drop_threshold integer NOT NULL,
    re_ask_interval integer DEFAULT 1 NOT NULL,
    updated_by character varying(64) NOT NULL,
    id uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_absence_automation_config_drop_after_warning CHECK ((drop_threshold >= warning_threshold)),
    CONSTRAINT ck_absence_automation_config_re_ask_positive CHECK ((re_ask_interval >= 1)),
    CONSTRAINT ck_absence_automation_config_warning_positive CHECK ((warning_threshold >= 1))
);

--
-- Name: absence_automation_state; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.absence_automation_state (
    student_id uuid NOT NULL,
    course_id uuid NOT NULL,
    semester_id uuid NOT NULL,
    section_id uuid NOT NULL,
    warning_sent_at timestamp with time zone,
    count_at_last_no integer,
    dropped_at timestamp with time zone,
    id uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

--
-- Name: adhoc_attendance_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.adhoc_attendance_sessions (
    section_id uuid NOT NULL,
    instructor_id uuid NOT NULL,
    date date NOT NULL,
    start_time time without time zone NOT NULL,
    end_time time without time zone NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_adhoc_attendance_sessions_end_after_start CHECK ((end_time > start_time))
);

--
-- Name: attendance; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.attendance (
    session_id uuid NOT NULL,
    student_id uuid NOT NULL,
    section_id uuid NOT NULL,
    "timestamp" timestamp with time zone NOT NULL,
    status character varying(32) NOT NULL,
    confidence double precision,
    marked_by character varying(80) NOT NULL,
    review_status character varying(32) NOT NULL,
    id uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_attendance_ai_mark_has_confidence CHECK ((((marked_by)::text <> 'ai'::text) OR (confidence IS NOT NULL))),
    CONSTRAINT ck_attendance_attendance_review_status CHECK (((review_status)::text = ANY ((ARRAY['unreviewed'::character varying, 'confirmed'::character varying, 'overridden'::character varying])::text[]))),
    CONSTRAINT ck_attendance_attendance_status CHECK (((status)::text = ANY ((ARRAY['present'::character varying, 'absent'::character varying])::text[])))
);

--
-- Name: attendance_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.attendance_sessions (
    university_id uuid NOT NULL,
    course_id uuid NOT NULL,
    section_ids uuid[] NOT NULL,
    instructor_id uuid,
    source character varying(32) NOT NULL,
    adhoc_session_id uuid,
    session_date date NOT NULL,
    start_time timestamp with time zone NOT NULL,
    end_time timestamp with time zone NOT NULL,
    status character varying(32) NOT NULL,
    started_by character varying(64) NOT NULL,
    ended_at timestamp with time zone,
    finalized_at timestamp with time zone,
    finalized_by character varying(64),
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_attendance_sessions_attendance_session_status CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'ended'::character varying, 'finalized'::character varying])::text[]))),
    CONSTRAINT ck_attendance_sessions_end_after_start CHECK ((end_time > start_time)),
    CONSTRAINT ck_attendance_sessions_has_sections CHECK ((cardinality(section_ids) >= 1)),
    CONSTRAINT ck_attendance_sessions_session_source CHECK (((source)::text = ANY ((ARRAY['schedule'::character varying, 'adhoc'::character varying])::text[])))
);

--
-- Name: camera_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.camera_tokens (
    exam_session_id uuid NOT NULL,
    code_hash character varying(128) NOT NULL,
    label character varying(100) NOT NULL,
    created_by character varying(64) NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

--
-- Name: confirmed_distinct_pairs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.confirmed_distinct_pairs (
    university_id uuid NOT NULL,
    student_a_id uuid NOT NULL,
    student_b_id uuid NOT NULL,
    confirmed_by character varying(64) NOT NULL,
    reason text NOT NULL,
    similarity double precision NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_confirmed_distinct_pairs_canonical_order CHECK ((student_a_id < student_b_id))
);

--
-- Name: course_sections; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.course_sections (
    university_id uuid NOT NULL,
    sis_section_id character varying(64) NOT NULL,
    course_id uuid NOT NULL,
    semester_id uuid NOT NULL,
    instructor_id uuid,
    section_name character varying(32) NOT NULL,
    room character varying(100),
    synced_at timestamp with time zone NOT NULL,
    id uuid NOT NULL
);

--
-- Name: courses; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.courses (
    university_id uuid NOT NULL,
    sis_course_id character varying(64) NOT NULL,
    course_code character varying(32) NOT NULL,
    course_name character varying(255) NOT NULL,
    synced_at timestamp with time zone NOT NULL,
    id uuid NOT NULL
);

--
-- Name: drop_decision_prompts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.drop_decision_prompts (
    student_id uuid NOT NULL,
    course_id uuid NOT NULL,
    section_id uuid NOT NULL,
    semester_id uuid NOT NULL,
    absence_count integer NOT NULL,
    status character varying(32) NOT NULL,
    last_error text,
    decided_by character varying(64),
    decided_at timestamp with time zone,
    reason text,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_drop_decision_prompts_drop_prompt_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'yes'::character varying, 'no'::character varying, 'sis_failed'::character varying])::text[])))
);

--
-- Name: exam_pre_attendance; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.exam_pre_attendance (
    exam_session_id uuid NOT NULL,
    student_id uuid NOT NULL,
    course_id uuid NOT NULL,
    section_id uuid NOT NULL,
    status character varying(32) NOT NULL,
    first_detected_at timestamp with time zone,
    confidence double precision,
    notified_at timestamp with time zone,
    id uuid NOT NULL,
    CONSTRAINT ck_exam_pre_attendance_pre_attendance_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'present'::character varying, 'absent'::character varying])::text[])))
);

--
-- Name: exam_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.exam_sessions (
    university_id uuid NOT NULL,
    course_section_ids uuid[] NOT NULL,
    created_by character varying(64) NOT NULL,
    start_time timestamp with time zone NOT NULL,
    scheduled_end timestamp with time zone NOT NULL,
    grace_minutes integer DEFAULT 15 NOT NULL,
    status character varying(32) NOT NULL,
    pre_attendance_closed_at timestamp with time zone,
    ended_at timestamp with time zone,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_exam_sessions_end_after_start CHECK ((scheduled_end > start_time)),
    CONSTRAINT ck_exam_sessions_exam_status CHECK (((status)::text = ANY ((ARRAY['pre_attendance'::character varying, 'monitoring'::character varying, 'ended'::character varying])::text[]))),
    CONSTRAINT ck_exam_sessions_grace_not_negative CHECK ((grace_minutes >= 0)),
    CONSTRAINT ck_exam_sessions_has_sections CHECK ((cardinality(course_section_ids) >= 1))
);

--
-- Name: face_embeddings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.face_embeddings (
    student_id uuid NOT NULL,
    embedding public.vector(512) NOT NULL,
    model_version character varying(64) NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

--
-- Name: face_photo_hashes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.face_photo_hashes (
    university_id uuid NOT NULL,
    student_id uuid NOT NULL,
    sha256 character varying(64) NOT NULL,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);

--
-- Name: instructor_assignments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.instructor_assignments (
    instructor_id uuid NOT NULL,
    section_id uuid NOT NULL,
    synced_at timestamp with time zone NOT NULL
);

--
-- Name: instructors; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.instructors (
    university_id uuid NOT NULL,
    sis_instructor_id character varying(64) NOT NULL,
    sis_user_id character varying(64) NOT NULL,
    name character varying(255) NOT NULL,
    email character varying(320) NOT NULL,
    phone character varying(32),
    synced_at timestamp with time zone NOT NULL,
    id uuid NOT NULL
);

--
-- Name: manual_override_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.manual_override_log (
    performed_by character varying(64) NOT NULL,
    performed_by_role character varying(32) NOT NULL,
    action_type character varying(64) NOT NULL,
    target_record_id character varying(64) NOT NULL,
    reason text,
    "timestamp" timestamp with time zone DEFAULT now() NOT NULL,
    details jsonb DEFAULT '{}'::jsonb NOT NULL,
    id uuid NOT NULL
);

--
-- Name: notifications_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.notifications_log (
    recipient_type character varying(32) NOT NULL,
    recipient_id uuid NOT NULL,
    recipient_address character varying(320),
    channel character varying(32) NOT NULL,
    type character varying(32) NOT NULL,
    status character varying(32) NOT NULL,
    error text,
    dedupe_key character varying(255) NOT NULL,
    related_course_id uuid,
    related_student_id uuid,
    sent_at timestamp with time zone,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    subject text,
    body text,
    CONSTRAINT ck_notifications_log_notification_channel CHECK (((channel)::text = ANY ((ARRAY['email'::character varying, 'whatsapp'::character varying])::text[]))),
    CONSTRAINT ck_notifications_log_notification_status CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, 'sent'::character varying, 'failed'::character varying])::text[]))),
    CONSTRAINT ck_notifications_log_notification_type CHECK (((type)::text = ANY ((ARRAY['absence_warning'::character varying, 'drop_reminder'::character varying, 'exam_absence'::character varying])::text[]))),
    CONSTRAINT ck_notifications_log_recipient_type CHECK (((recipient_type)::text = ANY ((ARRAY['student'::character varying, 'instructor'::character varying])::text[])))
);

--
-- Name: platform_admins; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.platform_admins (
    email character varying(320) NOT NULL,
    password_hash character varying(255) NOT NULL,
    last_login_at timestamp with time zone,
    id uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    display_name character varying(120),
    kind character varying(32) DEFAULT 'administrator'::character varying NOT NULL,
    added_by_id uuid,
    password_changed_at timestamp with time zone,
    CONSTRAINT ck_platform_admins_platform_account_kind CHECK (((kind)::text = ANY ((ARRAY['administrator'::character varying, 'partner'::character varying])::text[])))
);

--
-- Name: proctoring_clip_access_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.proctoring_clip_access_log (
    clip_id uuid NOT NULL,
    accessed_by character varying(64) NOT NULL,
    accessed_by_role character varying(32) NOT NULL,
    accessed_at timestamp with time zone NOT NULL,
    byte_start bigint NOT NULL,
    byte_end bigint NOT NULL,
    id uuid NOT NULL,
    CONSTRAINT ck_proctoring_clip_access_log_clip_viewer_role CHECK (((accessed_by_role)::text = ANY ((ARRAY['director'::character varying, 'instructor'::character varying, 'student'::character varying])::text[])))
);

--
-- Name: proctoring_clips; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.proctoring_clips (
    event_id uuid NOT NULL,
    exam_session_id uuid NOT NULL,
    recording_id uuid NOT NULL,
    camera_id character varying(64) NOT NULL,
    scope character varying(32) NOT NULL,
    status character varying(32) NOT NULL,
    storage_key character varying(200),
    started_at timestamp with time zone,
    ended_at timestamp with time zone,
    duration_seconds double precision,
    marker_seconds double precision,
    size_bytes bigint,
    failure_reason character varying(500),
    note character varying(300),
    purge_after timestamp with time zone NOT NULL,
    purged_at timestamp with time zone,
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_proctoring_clips_clip_scope CHECK (((scope)::text = ANY ((ARRAY['zone'::character varying, 'full'::character varying])::text[]))),
    CONSTRAINT ck_proctoring_clips_clip_status CHECK (((status)::text = ANY ((ARRAY['processing'::character varying, 'ready'::character varying, 'failed'::character varying, 'expired'::character varying])::text[]))),
    CONSTRAINT ck_proctoring_clips_failure_has_reason CHECK ((((status)::text <> 'failed'::text) OR (failure_reason IS NOT NULL))),
    CONSTRAINT ck_proctoring_clips_file_only_when_ready CHECK ((((status)::text = 'ready'::text) = (storage_key IS NOT NULL))),
    CONSTRAINT ck_proctoring_clips_purge_recorded CHECK ((((status)::text = 'expired'::text) = (purged_at IS NOT NULL))),
    CONSTRAINT ck_proctoring_clips_ready_is_described CHECK ((((status)::text <> 'ready'::text) OR ((started_at IS NOT NULL) AND (ended_at IS NOT NULL) AND (duration_seconds IS NOT NULL) AND (size_bytes IS NOT NULL))))
);

--
-- Name: proctoring_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.proctoring_events (
    exam_session_id uuid NOT NULL,
    student_id uuid,
    camera_id character varying(64) NOT NULL,
    event_type character varying(32) NOT NULL,
    confidence double precision,
    "timestamp" timestamp with time zone NOT NULL,
    ended_at timestamp with time zone,
    review_status character varying(32) NOT NULL,
    reviewed_by character varying(64),
    reviewed_at timestamp with time zone,
    details jsonb DEFAULT '{}'::jsonb NOT NULL,
    id uuid NOT NULL,
    flagged_by character varying(64),
    CONSTRAINT ck_proctoring_events_instructor_flag_has_author CHECK ((((event_type)::text = 'instructor_flag'::text) = (flagged_by IS NOT NULL))),
    CONSTRAINT ck_proctoring_events_model_event_has_confidence CHECK ((((event_type)::text = 'instructor_flag'::text) OR (confidence IS NOT NULL))),
    CONSTRAINT ck_proctoring_events_proctoring_event_type CHECK (((event_type)::text = ANY ((ARRAY['face_not_visible'::character varying, 'multiple_persons'::character varying, 'phone_detected'::character varying, 'instructor_flag'::character varying])::text[]))),
    CONSTRAINT ck_proctoring_events_proctoring_review_status CHECK (((review_status)::text = ANY ((ARRAY['unreviewed'::character varying, 'confirmed'::character varying, 'dismissed'::character varying])::text[]))),
    CONSTRAINT ck_proctoring_events_reviewer_recorded CHECK ((((review_status)::text = 'unreviewed'::text) = (reviewed_by IS NULL)))
);

--
-- Name: section_enrollments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.section_enrollments (
    section_id uuid NOT NULL,
    student_id uuid NOT NULL,
    status character varying(32) NOT NULL,
    first_synced_at timestamp with time zone NOT NULL,
    dropped_at timestamp with time zone,
    synced_at timestamp with time zone NOT NULL,
    id uuid NOT NULL,
    CONSTRAINT ck_section_enrollments_enrollment_status CHECK (((status)::text = ANY ((ARRAY['enrolled'::character varying, 'dropped'::character varying])::text[])))
);

--
-- Name: section_schedule; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.section_schedule (
    section_id uuid NOT NULL,
    sis_schedule_id character varying(64) NOT NULL,
    day_of_week character varying(32) NOT NULL,
    start_time time without time zone NOT NULL,
    end_time time without time zone NOT NULL,
    synced_at timestamp with time zone NOT NULL,
    id uuid NOT NULL,
    CONSTRAINT ck_section_schedule_day_of_week CHECK (((day_of_week)::text = ANY ((ARRAY['Monday'::character varying, 'Tuesday'::character varying, 'Wednesday'::character varying, 'Thursday'::character varying, 'Friday'::character varying, 'Saturday'::character varying, 'Sunday'::character varying])::text[]))),
    CONSTRAINT ck_section_schedule_end_after_start CHECK ((end_time > start_time))
);

--
-- Name: semesters; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.semesters (
    university_id uuid NOT NULL,
    sis_semester_id character varying(64) NOT NULL,
    name character varying(100) NOT NULL,
    start_date date NOT NULL,
    end_date date NOT NULL,
    synced_at timestamp with time zone NOT NULL,
    id uuid NOT NULL
);

--
-- Name: students; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.students (
    university_id uuid NOT NULL,
    sis_student_id character varying(64) NOT NULL,
    sis_user_id character varying(64) NOT NULL,
    name character varying(255) NOT NULL,
    student_number character varying(64) NOT NULL,
    email character varying(320) NOT NULL,
    phone character varying(32),
    status character varying(32) NOT NULL,
    synced_at timestamp with time zone NOT NULL,
    id uuid NOT NULL,
    CONSTRAINT ck_students_student_status CHECK (((status)::text = ANY ((ARRAY['active'::character varying, 'inactive'::character varying])::text[])))
);

--
-- Name: universities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.universities (
    sis_university_id character varying(64) NOT NULL,
    name character varying(255),
    timezone character varying(64) NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    onboarded_by uuid,
    last_sync_attempt_at timestamp with time zone,
    last_synced_at timestamp with time zone,
    last_sync_status character varying(32),
    last_sync_error text,
    id uuid NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_universities_sync_status CHECK (((last_sync_status)::text = ANY ((ARRAY['ok'::character varying, 'failed'::character varying])::text[])))
);

--
-- Name: absence_automation_config pk_absence_automation_config; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.absence_automation_config
    ADD CONSTRAINT pk_absence_automation_config PRIMARY KEY (id);

--
-- Name: absence_automation_state pk_absence_automation_state; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.absence_automation_state
    ADD CONSTRAINT pk_absence_automation_state PRIMARY KEY (id);

--
-- Name: adhoc_attendance_sessions pk_adhoc_attendance_sessions; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.adhoc_attendance_sessions
    ADD CONSTRAINT pk_adhoc_attendance_sessions PRIMARY KEY (id);

--
-- Name: attendance pk_attendance; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT pk_attendance PRIMARY KEY (id);

--
-- Name: attendance_sessions pk_attendance_sessions; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance_sessions
    ADD CONSTRAINT pk_attendance_sessions PRIMARY KEY (id);

--
-- Name: camera_tokens pk_camera_tokens; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.camera_tokens
    ADD CONSTRAINT pk_camera_tokens PRIMARY KEY (id);

--
-- Name: confirmed_distinct_pairs pk_confirmed_distinct_pairs; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.confirmed_distinct_pairs
    ADD CONSTRAINT pk_confirmed_distinct_pairs PRIMARY KEY (id);

--
-- Name: course_sections pk_course_sections; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_sections
    ADD CONSTRAINT pk_course_sections PRIMARY KEY (id);

--
-- Name: courses pk_courses; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT pk_courses PRIMARY KEY (id);

--
-- Name: drop_decision_prompts pk_drop_decision_prompts; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drop_decision_prompts
    ADD CONSTRAINT pk_drop_decision_prompts PRIMARY KEY (id);

--
-- Name: exam_pre_attendance pk_exam_pre_attendance; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exam_pre_attendance
    ADD CONSTRAINT pk_exam_pre_attendance PRIMARY KEY (id);

--
-- Name: exam_sessions pk_exam_sessions; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exam_sessions
    ADD CONSTRAINT pk_exam_sessions PRIMARY KEY (id);

--
-- Name: face_embeddings pk_face_embeddings; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.face_embeddings
    ADD CONSTRAINT pk_face_embeddings PRIMARY KEY (id);

--
-- Name: face_photo_hashes pk_face_photo_hashes; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.face_photo_hashes
    ADD CONSTRAINT pk_face_photo_hashes PRIMARY KEY (id);

--
-- Name: instructor_assignments pk_instructor_assignments; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.instructor_assignments
    ADD CONSTRAINT pk_instructor_assignments PRIMARY KEY (instructor_id, section_id);

--
-- Name: instructors pk_instructors; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.instructors
    ADD CONSTRAINT pk_instructors PRIMARY KEY (id);

--
-- Name: manual_override_log pk_manual_override_log; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.manual_override_log
    ADD CONSTRAINT pk_manual_override_log PRIMARY KEY (id);

--
-- Name: notifications_log pk_notifications_log; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications_log
    ADD CONSTRAINT pk_notifications_log PRIMARY KEY (id);

--
-- Name: platform_admins pk_platform_admins; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_admins
    ADD CONSTRAINT pk_platform_admins PRIMARY KEY (id);

--
-- Name: proctoring_clip_access_log pk_proctoring_clip_access_log; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proctoring_clip_access_log
    ADD CONSTRAINT pk_proctoring_clip_access_log PRIMARY KEY (id);

--
-- Name: proctoring_clips pk_proctoring_clips; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proctoring_clips
    ADD CONSTRAINT pk_proctoring_clips PRIMARY KEY (id);

--
-- Name: proctoring_events pk_proctoring_events; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proctoring_events
    ADD CONSTRAINT pk_proctoring_events PRIMARY KEY (id);

--
-- Name: section_enrollments pk_section_enrollments; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.section_enrollments
    ADD CONSTRAINT pk_section_enrollments PRIMARY KEY (id);

--
-- Name: section_schedule pk_section_schedule; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.section_schedule
    ADD CONSTRAINT pk_section_schedule PRIMARY KEY (id);

--
-- Name: semesters pk_semesters; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.semesters
    ADD CONSTRAINT pk_semesters PRIMARY KEY (id);

--
-- Name: students pk_students; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.students
    ADD CONSTRAINT pk_students PRIMARY KEY (id);

--
-- Name: universities pk_universities; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.universities
    ADD CONSTRAINT pk_universities PRIMARY KEY (id);

--
-- Name: absence_automation_config uq_absence_automation_config_course_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.absence_automation_config
    ADD CONSTRAINT uq_absence_automation_config_course_id UNIQUE (course_id);

--
-- Name: absence_automation_state uq_absence_automation_state_student_id_course_id_semester_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.absence_automation_state
    ADD CONSTRAINT uq_absence_automation_state_student_id_course_id_semester_id UNIQUE (student_id, course_id, semester_id);

--
-- Name: attendance uq_attendance_session_id_student_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT uq_attendance_session_id_student_id UNIQUE (session_id, student_id);

--
-- Name: camera_tokens uq_camera_tokens_code_hash; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.camera_tokens
    ADD CONSTRAINT uq_camera_tokens_code_hash UNIQUE (code_hash);

--
-- Name: confirmed_distinct_pairs uq_confirmed_distinct_pairs_pair; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.confirmed_distinct_pairs
    ADD CONSTRAINT uq_confirmed_distinct_pairs_pair UNIQUE (university_id, student_a_id, student_b_id);

--
-- Name: course_sections uq_course_sections_university_id_sis_section_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_sections
    ADD CONSTRAINT uq_course_sections_university_id_sis_section_id UNIQUE (university_id, sis_section_id);

--
-- Name: courses uq_courses_university_id_sis_course_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT uq_courses_university_id_sis_course_id UNIQUE (university_id, sis_course_id);

--
-- Name: exam_pre_attendance uq_exam_pre_attendance_exam_session_id_student_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exam_pre_attendance
    ADD CONSTRAINT uq_exam_pre_attendance_exam_session_id_student_id UNIQUE (exam_session_id, student_id);

--
-- Name: face_photo_hashes uq_face_photo_hashes_university_id_sha256; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.face_photo_hashes
    ADD CONSTRAINT uq_face_photo_hashes_university_id_sha256 UNIQUE (university_id, sha256);

--
-- Name: instructors uq_instructors_university_id_sis_instructor_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.instructors
    ADD CONSTRAINT uq_instructors_university_id_sis_instructor_id UNIQUE (university_id, sis_instructor_id);

--
-- Name: notifications_log uq_notifications_log_dedupe_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications_log
    ADD CONSTRAINT uq_notifications_log_dedupe_key UNIQUE (dedupe_key);

--
-- Name: platform_admins uq_platform_admins_email; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_admins
    ADD CONSTRAINT uq_platform_admins_email UNIQUE (email);

--
-- Name: proctoring_clips uq_proctoring_clips_event_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proctoring_clips
    ADD CONSTRAINT uq_proctoring_clips_event_id UNIQUE (event_id);

--
-- Name: section_enrollments uq_section_enrollments_section_id_student_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.section_enrollments
    ADD CONSTRAINT uq_section_enrollments_section_id_student_id UNIQUE (section_id, student_id);

--
-- Name: section_schedule uq_section_schedule_section_id_sis_schedule_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.section_schedule
    ADD CONSTRAINT uq_section_schedule_section_id_sis_schedule_id UNIQUE (section_id, sis_schedule_id);

--
-- Name: semesters uq_semesters_university_id_sis_semester_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.semesters
    ADD CONSTRAINT uq_semesters_university_id_sis_semester_id UNIQUE (university_id, sis_semester_id);

--
-- Name: students uq_students_university_id_sis_student_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.students
    ADD CONSTRAINT uq_students_university_id_sis_student_id UNIQUE (university_id, sis_student_id);

--
-- Name: universities uq_universities_sis_university_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.universities
    ADD CONSTRAINT uq_universities_sis_university_id UNIQUE (sis_university_id);

--
-- Name: ix_adhoc_attendance_sessions_instructor_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_adhoc_attendance_sessions_instructor_date ON public.adhoc_attendance_sessions USING btree (instructor_id, date);

--
-- Name: ix_attendance_sessions_course_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_attendance_sessions_course_date ON public.attendance_sessions USING btree (course_id, session_date);

--
-- Name: ix_attendance_sessions_instructor_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_attendance_sessions_instructor_status ON public.attendance_sessions USING btree (instructor_id, status);

--
-- Name: ix_attendance_student_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_attendance_student_status ON public.attendance USING btree (student_id, status);

--
-- Name: ix_camera_tokens_exam_session_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_camera_tokens_exam_session_id ON public.camera_tokens USING btree (exam_session_id);

--
-- Name: ix_confirmed_distinct_pairs_student_b_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_confirmed_distinct_pairs_student_b_id ON public.confirmed_distinct_pairs USING btree (student_b_id);

--
-- Name: ix_course_sections_course_semester; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_course_sections_course_semester ON public.course_sections USING btree (course_id, semester_id);

--
-- Name: ix_course_sections_instructor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_course_sections_instructor_id ON public.course_sections USING btree (instructor_id);

--
-- Name: ix_exam_pre_attendance_student_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_exam_pre_attendance_student_status ON public.exam_pre_attendance USING btree (student_id, status);

--
-- Name: ix_exam_sessions_university_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_exam_sessions_university_status ON public.exam_sessions USING btree (university_id, status);

--
-- Name: ix_face_embeddings_embedding_hnsw; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_face_embeddings_embedding_hnsw ON public.face_embeddings USING hnsw (embedding public.vector_cosine_ops) WITH (m='16', ef_construction='64');

--
-- Name: ix_face_embeddings_student_model; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_face_embeddings_student_model ON public.face_embeddings USING btree (student_id, model_version);

--
-- Name: ix_face_photo_hashes_student_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_face_photo_hashes_student_id ON public.face_photo_hashes USING btree (student_id);

--
-- Name: ix_instructor_assignments_section_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_instructor_assignments_section_id ON public.instructor_assignments USING btree (section_id);

--
-- Name: ix_instructors_university_sis_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_instructors_university_sis_user ON public.instructors USING btree (university_id, sis_user_id);

--
-- Name: ix_manual_override_log_target; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_manual_override_log_target ON public.manual_override_log USING btree (target_record_id);

--
-- Name: ix_notifications_log_course_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_notifications_log_course_created ON public.notifications_log USING btree (related_course_id, created_at);

--
-- Name: ix_proctoring_clip_access_log_clip_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_proctoring_clip_access_log_clip_at ON public.proctoring_clip_access_log USING btree (clip_id, accessed_at);

--
-- Name: ix_proctoring_clips_recording_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_proctoring_clips_recording_id ON public.proctoring_clips USING btree (recording_id);

--
-- Name: ix_proctoring_clips_status_purge_after; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_proctoring_clips_status_purge_after ON public.proctoring_clips USING btree (status, purge_after);

--
-- Name: ix_proctoring_clips_storage_key; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_proctoring_clips_storage_key ON public.proctoring_clips USING btree (storage_key);

--
-- Name: ix_proctoring_events_exam_timestamp; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_proctoring_events_exam_timestamp ON public.proctoring_events USING btree (exam_session_id, "timestamp");

--
-- Name: ix_proctoring_events_student; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_proctoring_events_student ON public.proctoring_events USING btree (student_id);

--
-- Name: ix_section_enrollments_student_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_section_enrollments_student_status ON public.section_enrollments USING btree (student_id, status);

--
-- Name: ix_students_university_sis_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_students_university_sis_user ON public.students USING btree (university_id, sis_user_id);

--
-- Name: uq_attendance_sessions_open_meeting; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_attendance_sessions_open_meeting ON public.attendance_sessions USING btree (course_id, session_date, start_time) WHERE ((status)::text <> 'finalized'::text);


--
-- Name: uq_drop_decision_prompts_open; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_drop_decision_prompts_open ON public.drop_decision_prompts USING btree (student_id, course_id, semester_id) WHERE ((status)::text = ANY ((ARRAY['pending'::character varying, 'sis_failed'::character varying])::text[]));

--
-- Name: absence_automation_config fk_absence_automation_config_course_id_courses; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.absence_automation_config
    ADD CONSTRAINT fk_absence_automation_config_course_id_courses FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE RESTRICT;

--
-- Name: absence_automation_state fk_absence_automation_state_course_id_courses; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.absence_automation_state
    ADD CONSTRAINT fk_absence_automation_state_course_id_courses FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE RESTRICT;

--
-- Name: absence_automation_state fk_absence_automation_state_section_id_course_sections; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.absence_automation_state
    ADD CONSTRAINT fk_absence_automation_state_section_id_course_sections FOREIGN KEY (section_id) REFERENCES public.course_sections(id) ON DELETE RESTRICT;

--
-- Name: absence_automation_state fk_absence_automation_state_semester_id_semesters; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.absence_automation_state
    ADD CONSTRAINT fk_absence_automation_state_semester_id_semesters FOREIGN KEY (semester_id) REFERENCES public.semesters(id) ON DELETE RESTRICT;

--
-- Name: absence_automation_state fk_absence_automation_state_student_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.absence_automation_state
    ADD CONSTRAINT fk_absence_automation_state_student_id_students FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE RESTRICT;

--
-- Name: adhoc_attendance_sessions fk_adhoc_attendance_sessions_instructor_id_instructors; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.adhoc_attendance_sessions
    ADD CONSTRAINT fk_adhoc_attendance_sessions_instructor_id_instructors FOREIGN KEY (instructor_id) REFERENCES public.instructors(id) ON DELETE RESTRICT;

--
-- Name: adhoc_attendance_sessions fk_adhoc_attendance_sessions_section_id_course_sections; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.adhoc_attendance_sessions
    ADD CONSTRAINT fk_adhoc_attendance_sessions_section_id_course_sections FOREIGN KEY (section_id) REFERENCES public.course_sections(id) ON DELETE RESTRICT;

--
-- Name: attendance fk_attendance_section_id_course_sections; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT fk_attendance_section_id_course_sections FOREIGN KEY (section_id) REFERENCES public.course_sections(id) ON DELETE RESTRICT;

--
-- Name: attendance fk_attendance_session_id_attendance_sessions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT fk_attendance_session_id_attendance_sessions FOREIGN KEY (session_id) REFERENCES public.attendance_sessions(id) ON DELETE RESTRICT;

--
-- Name: attendance_sessions fk_attendance_sessions_adhoc_session_id_adhoc_attendanc_7c39; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance_sessions
    ADD CONSTRAINT fk_attendance_sessions_adhoc_session_id_adhoc_attendanc_7c39 FOREIGN KEY (adhoc_session_id) REFERENCES public.adhoc_attendance_sessions(id) ON DELETE RESTRICT;

--
-- Name: attendance_sessions fk_attendance_sessions_course_id_courses; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance_sessions
    ADD CONSTRAINT fk_attendance_sessions_course_id_courses FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE RESTRICT;

--
-- Name: attendance_sessions fk_attendance_sessions_instructor_id_instructors; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance_sessions
    ADD CONSTRAINT fk_attendance_sessions_instructor_id_instructors FOREIGN KEY (instructor_id) REFERENCES public.instructors(id) ON DELETE RESTRICT;

--
-- Name: attendance_sessions fk_attendance_sessions_university_id_universities; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance_sessions
    ADD CONSTRAINT fk_attendance_sessions_university_id_universities FOREIGN KEY (university_id) REFERENCES public.universities(id) ON DELETE RESTRICT;

--
-- Name: attendance fk_attendance_student_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT fk_attendance_student_id_students FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE RESTRICT;

--
-- Name: camera_tokens fk_camera_tokens_exam_session_id_exam_sessions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.camera_tokens
    ADD CONSTRAINT fk_camera_tokens_exam_session_id_exam_sessions FOREIGN KEY (exam_session_id) REFERENCES public.exam_sessions(id) ON DELETE CASCADE;

--
-- Name: confirmed_distinct_pairs fk_confirmed_distinct_pairs_student_a_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.confirmed_distinct_pairs
    ADD CONSTRAINT fk_confirmed_distinct_pairs_student_a_id_students FOREIGN KEY (student_a_id) REFERENCES public.students(id) ON DELETE CASCADE;

--
-- Name: confirmed_distinct_pairs fk_confirmed_distinct_pairs_student_b_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.confirmed_distinct_pairs
    ADD CONSTRAINT fk_confirmed_distinct_pairs_student_b_id_students FOREIGN KEY (student_b_id) REFERENCES public.students(id) ON DELETE CASCADE;

--
-- Name: confirmed_distinct_pairs fk_confirmed_distinct_pairs_university_id_universities; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.confirmed_distinct_pairs
    ADD CONSTRAINT fk_confirmed_distinct_pairs_university_id_universities FOREIGN KEY (university_id) REFERENCES public.universities(id) ON DELETE RESTRICT;

--
-- Name: course_sections fk_course_sections_course_id_courses; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_sections
    ADD CONSTRAINT fk_course_sections_course_id_courses FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE RESTRICT;

--
-- Name: course_sections fk_course_sections_instructor_id_instructors; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_sections
    ADD CONSTRAINT fk_course_sections_instructor_id_instructors FOREIGN KEY (instructor_id) REFERENCES public.instructors(id) ON DELETE SET NULL;

--
-- Name: course_sections fk_course_sections_semester_id_semesters; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_sections
    ADD CONSTRAINT fk_course_sections_semester_id_semesters FOREIGN KEY (semester_id) REFERENCES public.semesters(id) ON DELETE RESTRICT;

--
-- Name: course_sections fk_course_sections_university_id_universities; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.course_sections
    ADD CONSTRAINT fk_course_sections_university_id_universities FOREIGN KEY (university_id) REFERENCES public.universities(id) ON DELETE RESTRICT;

--
-- Name: courses fk_courses_university_id_universities; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.courses
    ADD CONSTRAINT fk_courses_university_id_universities FOREIGN KEY (university_id) REFERENCES public.universities(id) ON DELETE RESTRICT;

--
-- Name: drop_decision_prompts fk_drop_decision_prompts_course_id_courses; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drop_decision_prompts
    ADD CONSTRAINT fk_drop_decision_prompts_course_id_courses FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE RESTRICT;

--
-- Name: drop_decision_prompts fk_drop_decision_prompts_section_id_course_sections; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drop_decision_prompts
    ADD CONSTRAINT fk_drop_decision_prompts_section_id_course_sections FOREIGN KEY (section_id) REFERENCES public.course_sections(id) ON DELETE RESTRICT;

--
-- Name: drop_decision_prompts fk_drop_decision_prompts_semester_id_semesters; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drop_decision_prompts
    ADD CONSTRAINT fk_drop_decision_prompts_semester_id_semesters FOREIGN KEY (semester_id) REFERENCES public.semesters(id) ON DELETE RESTRICT;

--
-- Name: drop_decision_prompts fk_drop_decision_prompts_student_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.drop_decision_prompts
    ADD CONSTRAINT fk_drop_decision_prompts_student_id_students FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE RESTRICT;

--
-- Name: exam_pre_attendance fk_exam_pre_attendance_course_id_courses; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exam_pre_attendance
    ADD CONSTRAINT fk_exam_pre_attendance_course_id_courses FOREIGN KEY (course_id) REFERENCES public.courses(id) ON DELETE RESTRICT;

--
-- Name: exam_pre_attendance fk_exam_pre_attendance_exam_session_id_exam_sessions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exam_pre_attendance
    ADD CONSTRAINT fk_exam_pre_attendance_exam_session_id_exam_sessions FOREIGN KEY (exam_session_id) REFERENCES public.exam_sessions(id) ON DELETE RESTRICT;

--
-- Name: exam_pre_attendance fk_exam_pre_attendance_section_id_course_sections; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exam_pre_attendance
    ADD CONSTRAINT fk_exam_pre_attendance_section_id_course_sections FOREIGN KEY (section_id) REFERENCES public.course_sections(id) ON DELETE RESTRICT;

--
-- Name: exam_pre_attendance fk_exam_pre_attendance_student_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exam_pre_attendance
    ADD CONSTRAINT fk_exam_pre_attendance_student_id_students FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE RESTRICT;

--
-- Name: exam_sessions fk_exam_sessions_university_id_universities; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.exam_sessions
    ADD CONSTRAINT fk_exam_sessions_university_id_universities FOREIGN KEY (university_id) REFERENCES public.universities(id) ON DELETE RESTRICT;

--
-- Name: face_embeddings fk_face_embeddings_student_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.face_embeddings
    ADD CONSTRAINT fk_face_embeddings_student_id_students FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE CASCADE;

--
-- Name: face_photo_hashes fk_face_photo_hashes_student_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.face_photo_hashes
    ADD CONSTRAINT fk_face_photo_hashes_student_id_students FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE CASCADE;

--
-- Name: face_photo_hashes fk_face_photo_hashes_university_id_universities; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.face_photo_hashes
    ADD CONSTRAINT fk_face_photo_hashes_university_id_universities FOREIGN KEY (university_id) REFERENCES public.universities(id) ON DELETE RESTRICT;

--
-- Name: instructor_assignments fk_instructor_assignments_instructor_id_instructors; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.instructor_assignments
    ADD CONSTRAINT fk_instructor_assignments_instructor_id_instructors FOREIGN KEY (instructor_id) REFERENCES public.instructors(id) ON DELETE CASCADE;

--
-- Name: instructor_assignments fk_instructor_assignments_section_id_course_sections; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.instructor_assignments
    ADD CONSTRAINT fk_instructor_assignments_section_id_course_sections FOREIGN KEY (section_id) REFERENCES public.course_sections(id) ON DELETE CASCADE;

--
-- Name: instructors fk_instructors_university_id_universities; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.instructors
    ADD CONSTRAINT fk_instructors_university_id_universities FOREIGN KEY (university_id) REFERENCES public.universities(id) ON DELETE RESTRICT;

--
-- Name: notifications_log fk_notifications_log_related_course_id_courses; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications_log
    ADD CONSTRAINT fk_notifications_log_related_course_id_courses FOREIGN KEY (related_course_id) REFERENCES public.courses(id) ON DELETE RESTRICT;

--
-- Name: notifications_log fk_notifications_log_related_student_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.notifications_log
    ADD CONSTRAINT fk_notifications_log_related_student_id_students FOREIGN KEY (related_student_id) REFERENCES public.students(id) ON DELETE RESTRICT;

--
-- Name: platform_admins fk_platform_admins_added_by_id_platform_admins; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.platform_admins
    ADD CONSTRAINT fk_platform_admins_added_by_id_platform_admins FOREIGN KEY (added_by_id) REFERENCES public.platform_admins(id) ON DELETE SET NULL;

--
-- Name: proctoring_clip_access_log fk_proctoring_clip_access_log_clip_id_proctoring_clips; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proctoring_clip_access_log
    ADD CONSTRAINT fk_proctoring_clip_access_log_clip_id_proctoring_clips FOREIGN KEY (clip_id) REFERENCES public.proctoring_clips(id) ON DELETE RESTRICT;

--
-- Name: proctoring_clips fk_proctoring_clips_event_id_proctoring_events; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proctoring_clips
    ADD CONSTRAINT fk_proctoring_clips_event_id_proctoring_events FOREIGN KEY (event_id) REFERENCES public.proctoring_events(id) ON DELETE RESTRICT;

--
-- Name: proctoring_clips fk_proctoring_clips_exam_session_id_exam_sessions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proctoring_clips
    ADD CONSTRAINT fk_proctoring_clips_exam_session_id_exam_sessions FOREIGN KEY (exam_session_id) REFERENCES public.exam_sessions(id) ON DELETE RESTRICT;

--
-- Name: proctoring_events fk_proctoring_events_exam_session_id_exam_sessions; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proctoring_events
    ADD CONSTRAINT fk_proctoring_events_exam_session_id_exam_sessions FOREIGN KEY (exam_session_id) REFERENCES public.exam_sessions(id) ON DELETE RESTRICT;

--
-- Name: proctoring_events fk_proctoring_events_student_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.proctoring_events
    ADD CONSTRAINT fk_proctoring_events_student_id_students FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE RESTRICT;

--
-- Name: section_enrollments fk_section_enrollments_section_id_course_sections; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.section_enrollments
    ADD CONSTRAINT fk_section_enrollments_section_id_course_sections FOREIGN KEY (section_id) REFERENCES public.course_sections(id) ON DELETE RESTRICT;

--
-- Name: section_enrollments fk_section_enrollments_student_id_students; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.section_enrollments
    ADD CONSTRAINT fk_section_enrollments_student_id_students FOREIGN KEY (student_id) REFERENCES public.students(id) ON DELETE RESTRICT;

--
-- Name: section_schedule fk_section_schedule_section_id_course_sections; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.section_schedule
    ADD CONSTRAINT fk_section_schedule_section_id_course_sections FOREIGN KEY (section_id) REFERENCES public.course_sections(id) ON DELETE CASCADE;

--
-- Name: semesters fk_semesters_university_id_universities; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.semesters
    ADD CONSTRAINT fk_semesters_university_id_universities FOREIGN KEY (university_id) REFERENCES public.universities(id) ON DELETE RESTRICT;

--
-- Name: students fk_students_university_id_universities; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.students
    ADD CONSTRAINT fk_students_university_id_universities FOREIGN KEY (university_id) REFERENCES public.universities(id) ON DELETE RESTRICT;

--
-- Name: universities fk_universities_onboarded_by_platform_admins; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.universities
    ADD CONSTRAINT fk_universities_onboarded_by_platform_admins FOREIGN KEY (onboarded_by) REFERENCES public.platform_admins(id) ON DELETE SET NULL;

COMMIT;
