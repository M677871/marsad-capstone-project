# Assignment 1 — Data Modeling: Mrsad + Mock SIS

**Project:** Mrsad, an AI-assisted attendance and exam-proctoring platform, integrated over HTTP
with a Mock Student Information System (SIS) that the same team built. Two independent
databases, one senior project. This document models both.

Every entity, key, and constraint below is taken directly from the running schema — the
SQLAlchemy models in `marsad/backend/app/models/` and the Prisma schema in
`SIS/backend_sis/src/prisma/schema.prisma` — not a hypothetical design.

---

## 1. Scope

**Two systems, one integration contract:**

| System | Owns | Database |
|---|---|---|
| **Mrsad** ("our platform") | Attendance, exam proctoring, biometrics, absence automation, notifications | `mrsad` (Postgres + pgvector) |
| **Mock SIS** | Identity, enrollment, academic structure (the source of truth Mrsad reads from) | `sis` (Postgres) |

They share **no database and no code**. The only link is HTTP: Mrsad reads the SIS's REST API
and makes exactly **one write** back (`DELETE /sections/:id/roster/:studentId`, used only when
an instructor confirms a drop). Every Mrsad row that "is" a SIS entity (a student, a course...)
carries the SIS's id as an ordinary string column (`sis_student_id`, `sis_course_id`, ...) —
never a database foreign key, since foreign keys cannot cross a database boundary.

### Five concrete business rules the schema enforces

1. **A student is marked at most once per attendance session.** `UNIQUE(session_id, student_id)`
   on `attendance` (Mrsad) — the same shape as `UNIQUE(student_id, section_id)` on
   `section_enrollments` in both systems, preventing a duplicate roster row.
2. **Every AI-generated attendance mark must carry a confidence score; a human's never does.**
   `CHECK (marked_by <> 'ai' OR confidence IS NOT NULL)` on `attendance`.
3. **A proctoring event is reviewed if and only if a reviewer is recorded.** There is no state
   where `review_status` has moved on but `reviewed_by` is still null, or vice versa:
   `CHECK ((review_status = 'unreviewed') = (reviewed_by IS NULL))` on `proctoring_events`.
4. **A course's drop threshold can never sit below its warning threshold.**
   `CHECK (drop_threshold >= warning_threshold)` on `absence_automation_config` — the schema
   itself refuses a configuration the spec's state machine could never act on sanely.
5. **A student has at most one open drop-decision prompt per course per semester.** A partial
   unique index on `drop_decision_prompts`, `WHERE status IN ('pending','sis_failed')`, so a
   second prompt cannot be created while one is still awaiting an answer or a retry.

---

## 2. ERD 1 — Our Platform (Mrsad)

23 tables, one tenant boundary (`universities`). Grouped below by the six areas they serve;
Mermaid draws every relationship in one diagram.

```mermaid
erDiagram
    %% ---------- tenancy ----------
    PlatformAdmin |o--o{ University : onboards
    University ||--o{ Semester : has
    University ||--o{ Course : offers
    University ||--o{ Student : enrolls
    University ||--o{ Instructor : employs
    University ||--o{ CourseSection : scopes
    University ||--o{ AttendanceSession : scopes
    University ||--o{ ExamSession : scopes

    %% ---------- academic structure (synced reference data) ----------
    Course ||--o{ CourseSection : "grouped into"
    Semester ||--o{ CourseSection : "offered in"
    Instructor |o--o{ CourseSection : "is primary instructor of"
    CourseSection ||--o{ SectionSchedule : "meets per"
    Instructor ||--o{ InstructorAssignment : "formally teaches"
    CourseSection ||--o{ InstructorAssignment : "assigned via"
    Student ||--o{ SectionEnrollment : "enrolled via"
    CourseSection ||--o{ SectionEnrollment : rosters

    %% ---------- attendance ----------
    CourseSection ||--o{ AdhocAttendanceSession : "hosts extra"
    Instructor ||--o{ AdhocAttendanceSession : creates
    Course ||--o{ AttendanceSession : "held for"
    AttendanceSession }o..o{ CourseSection : "covers (array column, no DB FK)"
    Instructor |o--o{ AttendanceSession : starts
    AdhocAttendanceSession |o--o{ AttendanceSession : originates
    AttendanceSession ||--o{ Attendance : records
    Student ||--o{ Attendance : "marked in"
    CourseSection ||--o{ Attendance : "attributed to"

    %% ---------- biometrics ----------
    Student ||--o{ FaceEmbedding : enrolls

    %% ---------- exams & proctoring ----------
    ExamSession }o..o{ CourseSection : "covers (array column, no DB FK)"
    ExamSession ||--o{ ExamPreAttendance : registers
    Student ||--o{ ExamPreAttendance : sits
    Course ||--o{ ExamPreAttendance : "sat for"
    CourseSection ||--o{ ExamPreAttendance : "attributed to"
    ExamSession ||--o{ ProctoringEvent : raises
    Student |o--o{ ProctoringEvent : "flagged in (nullable: seat unknown)"
    ExamSession ||--o{ CameraToken : "pairs extra cameras via"

    %% ---------- absence automation (spec 4.6) ----------
    Course ||--o| AbsenceAutomationConfig : configures
    Student ||--o{ AbsenceAutomationState : tracks
    Course ||--o{ AbsenceAutomationState : within
    Semester ||--o{ AbsenceAutomationState : within
    CourseSection ||--o{ AbsenceAutomationState : within
    Student ||--o{ DropDecisionPrompt : concerns
    Course ||--o{ DropDecisionPrompt : within
    Semester ||--o{ DropDecisionPrompt : within
    CourseSection ||--o{ DropDecisionPrompt : within

    %% ---------- notifications & audit ----------
    Course |o--o{ NotificationLog : "about (nullable)"
    Student |o--o{ NotificationLog : "about (nullable)"

    University {
        uuid id PK
        string sis_university_id UK "cross-system reference, not FK"
        string name
        string timezone
        bool is_active
    }
    PlatformAdmin {
        uuid id PK
        string email UK
        string password_hash
    }
    Semester {
        uuid id PK
        uuid university_id FK
        string sis_semester_id
        string name
        date start_date
        date end_date
    }
    Course {
        uuid id PK
        uuid university_id FK
        string sis_course_id
        string course_code
        string course_name
    }
    Student {
        uuid id PK
        uuid university_id FK
        string sis_student_id
        string student_number UK
        string email
        string status
    }
    Instructor {
        uuid id PK
        uuid university_id FK
        string sis_instructor_id
        string name
        string email
    }
    CourseSection {
        uuid id PK
        uuid university_id FK "denormalized: avoids a join for tenant scoping"
        uuid course_id FK
        uuid semester_id FK
        uuid instructor_id FK "nullable"
        string section_name
    }
    SectionSchedule {
        uuid id PK
        uuid section_id FK
        string day_of_week
        time start_time
        time end_time
    }
    InstructorAssignment {
        uuid instructor_id PK "composite key; also FK to Instructor"
        uuid section_id PK "composite key; also FK to CourseSection"
    }
    SectionEnrollment {
        uuid id PK
        uuid section_id FK
        uuid student_id FK
        string status
        datetime dropped_at "nullable"
    }
    AdhocAttendanceSession {
        uuid id PK
        uuid section_id FK
        uuid instructor_id FK
        date date
        time start_time
        time end_time
    }
    AttendanceSession {
        uuid id PK
        uuid university_id FK
        uuid course_id FK
        uuid_array section_ids "one-or-more sections; array, not FK"
        uuid instructor_id FK "nullable"
        uuid adhoc_session_id FK "nullable"
        string status "active/ended/finalized"
    }
    Attendance {
        uuid id PK
        uuid session_id FK
        uuid student_id FK
        uuid section_id FK
        string status "present/absent"
        float confidence "nullable"
        string marked_by "either ai, or instructor plus their id"
        string review_status
    }
    FaceEmbedding {
        uuid id PK
        uuid student_id FK
        vector_512 embedding
        string model_version "checkpoint hash; never compared across versions"
    }
    ExamSession {
        uuid id PK
        uuid university_id FK
        uuid_array course_section_ids "one-or-more sections; array, not FK"
        datetime start_time
        datetime scheduled_end
        int grace_minutes
        string status
    }
    ExamPreAttendance {
        uuid id PK
        uuid exam_session_id FK
        uuid student_id FK
        uuid course_id FK
        uuid section_id FK
        string status "pending/present/absent"
    }
    ProctoringEvent {
        uuid id PK
        uuid exam_session_id FK
        uuid student_id FK "nullable: seat could not be attributed"
        string event_type
        float confidence
        string review_status
        string reviewed_by "nullable"
    }
    CameraToken {
        uuid id PK
        uuid exam_session_id FK
        string code_hash UK
        datetime expires_at
    }
    AbsenceAutomationConfig {
        uuid id PK
        uuid course_id FK "one config per course; UNIQUE"
        int warning_threshold
        int drop_threshold
        int re_ask_interval
    }
    AbsenceAutomationState {
        uuid id PK
        uuid student_id FK
        uuid course_id FK
        uuid semester_id FK
        uuid section_id FK
        datetime warning_sent_at "nullable; the absence COUNT itself is never stored"
        int count_at_last_no "nullable"
    }
    DropDecisionPrompt {
        uuid id PK
        uuid student_id FK
        uuid course_id FK
        uuid semester_id FK
        int absence_count
        string status "pending/yes/no/sis_failed"
    }
    NotificationLog {
        uuid id PK
        uuid related_course_id FK "nullable"
        uuid related_student_id FK "nullable"
        string channel "email/whatsapp"
        string status "pending/sent/failed"
        string dedupe_key UK "enforces exactly-once delivery"
    }
```

**Weak / dependent entities.** `SectionSchedule`, `FaceEmbedding`, and `CameraToken` have no
existence apart from their parent (`CourseSection`, `Student`, `ExamSession` respectively) and
are deleted with it (`ON DELETE CASCADE`) — the classic weak-entity pattern, even though each
still carries a surrogate key of its own.

**M–N resolved with associative entities (two examples).** `Instructor ↔ CourseSection`
(who may act on a section, distinct from the section's one denormalized "primary" instructor)
resolves through `InstructorAssignment`, whose primary key is the *pair*
`(instructor_id, section_id)` — no surrogate id at all, the textbook bridge table.
`Student ↔ CourseSection` (the roster) resolves the same way through `SectionEnrollment`.

---

## 3. ERD 2 — The Mock SIS

10 tables. Deliberately smaller: it holds identity and academic structure only, nothing
attendance- or AI-related.

```mermaid
erDiagram
    University ||--o{ Semester : has
    University ||--o{ User : has
    University ||--o{ Course : offers
    User ||--o| Student : "is a"
    User ||--o| Instructor : "is a"
    User ||--o| Director : "is a"
    Course ||--o{ CourseSection : "grouped into"
    Semester ||--o{ CourseSection : "offered in"
    Instructor |o--o{ CourseSection : "assigned to"
    CourseSection ||--o{ SectionSchedule : "meets per"
    CourseSection ||--o{ SectionEnrollment : rosters
    Student ||--o{ SectionEnrollment : "enrolled via"

    University {
        uuid id PK
        string name
        string logo_url "nullable; the only branding asset, fetched live by Mrsad"
    }
    Semester {
        uuid id PK
        uuid university_id FK
        string name
        date start_date
        date end_date
    }
    User {
        uuid id PK
        uuid university_id FK
        string email UK
        string password_hash
        string role "director/instructor/student"
        string phone "nullable; required for Mrsad's WhatsApp notices"
    }
    Student {
        uuid id PK
        uuid user_id FK "one profile per login; UNIQUE"
        string name
        string student_number
        string status
    }
    Instructor {
        uuid id PK
        uuid user_id FK "UNIQUE"
        string name
    }
    Director {
        uuid id PK
        uuid user_id FK "UNIQUE"
        string name
        string department "nullable"
    }
    Course {
        uuid id PK
        uuid university_id FK
        string course_code
        string course_name
    }
    CourseSection {
        uuid id PK
        uuid course_id FK
        uuid semester_id FK
        uuid instructor_id FK "nullable"
        string section_name
        string room "nullable"
    }
    SectionSchedule {
        uuid id PK
        uuid section_id FK
        string day_of_week
        time start_time
        time end_time
    }
    SectionEnrollment {
        uuid id PK
        uuid student_id FK
        uuid section_id FK
        string status "enrolled/dropped"
        datetime dropped_at "nullable"
    }
```

**Subtype pattern.** `User` is the single login identity for every role; `Student`, `Instructor`
and `Director` are three mutually exclusive "is a" profile tables, each a `1 : (0 or 1)` on
`user_id` (`@unique`). This is the assignment's optional subtype case, done without a
discriminator column — the *presence* of the profile row is the type tag.

**M–N resolved with an associative entity.** `Student ↔ CourseSection`, again via
`SectionEnrollment`, `UNIQUE(student_id, section_id)`. This is the SIS's own copy of the same
pattern Mrsad's `SectionEnrollment` mirrors — deliberately: Mrsad's copy is reference data kept
in sync, not a second design.

---

## 4. ERD 3 — Everything (both systems, and how they actually connect)

The two databases side by side, with the six **cross-database references** drawn as *dashed*
relationships — Mermaid's non-identifying-relationship style — because that is exactly what they
are: an ordinary string column that means "this row corresponds to that row in the other
service's database," enforced by application code and a `UNIQUE(university_id, sis_*_id)`
constraint on the Mrsad side, **never by a foreign key**. A foreign key cannot reach across a
network call.

```mermaid
erDiagram
    %% ================= Mock SIS =================
    SIS_University ||--o{ SIS_Semester : has
    SIS_University ||--o{ SIS_User : has
    SIS_University ||--o{ SIS_Course : offers
    SIS_User ||--o| SIS_Student : "is a"
    SIS_User ||--o| SIS_Instructor : "is a"
    SIS_User ||--o| SIS_Director : "is a"
    SIS_Course ||--o{ SIS_CourseSection : "grouped into"
    SIS_Semester ||--o{ SIS_CourseSection : "offered in"
    SIS_CourseSection ||--o{ SIS_SectionEnrollment : rosters
    SIS_Student ||--o{ SIS_SectionEnrollment : "enrolled via"

    %% ================= Mrsad =================
    MRSAD_University ||--o{ MRSAD_Student : enrolls
    MRSAD_University ||--o{ MRSAD_Instructor : employs
    MRSAD_University ||--o{ MRSAD_Course : offers
    MRSAD_University ||--o{ MRSAD_CourseSection : scopes
    MRSAD_Course ||--o{ MRSAD_CourseSection : "grouped into"
    MRSAD_CourseSection ||--o{ MRSAD_SectionEnrollment : rosters
    MRSAD_Student ||--o{ MRSAD_SectionEnrollment : "enrolled via"
    MRSAD_CourseSection ||--o{ MRSAD_AttendanceSession : "covered by (array)"
    MRSAD_AttendanceSession ||--o{ MRSAD_Attendance : records
    MRSAD_Student ||--o{ MRSAD_Attendance : "marked in"
    MRSAD_Student ||--o{ MRSAD_FaceEmbedding : enrolls
    MRSAD_CourseSection ||--o{ MRSAD_ExamSession : "covered by (array)"
    MRSAD_ExamSession ||--o{ MRSAD_ExamPreAttendance : registers
    MRSAD_ExamSession ||--o{ MRSAD_ProctoringEvent : raises
    MRSAD_Student ||--o{ MRSAD_ExamPreAttendance : sits
    MRSAD_Course ||--o| MRSAD_AbsenceAutomationConfig : configures
    MRSAD_Student ||--o{ MRSAD_AbsenceAutomationState : tracks
    MRSAD_Student ||--o{ MRSAD_DropDecisionPrompt : concerns
    MRSAD_Course ||--o{ MRSAD_NotificationLog : "about (nullable)"
    MRSAD_PlatformAdmin |o--o{ MRSAD_University : onboards

    %% ========== the ONLY links between the two databases ==========
    %% dashed = non-identifying: an ordinary column, checked by app code + a
    %% UNIQUE(university_id, sis_*_id) constraint on the Mrsad side — never a DB foreign key.
    SIS_University ||..o| MRSAD_University : "sis_university_id"
    SIS_Student ||..o| MRSAD_Student : "sis_student_id (synced on demand/lazily)"
    SIS_Instructor ||..o| MRSAD_Instructor : "sis_instructor_id"
    SIS_Course ||..o| MRSAD_Course : "sis_course_id"
    SIS_CourseSection ||..o| MRSAD_CourseSection : "sis_section_id"
    SIS_Semester ||..o| MRSAD_Semester : "sis_semester_id"

    SIS_University {
        uuid id PK
        string name
        string logo_url "the ONLY copy — Mrsad never stores it"
    }
    SIS_Student {
        uuid id PK
        uuid user_id FK
        string student_number
    }
    SIS_Course {
        uuid id PK
        string course_code
    }
    SIS_CourseSection {
        uuid id PK
        string section_name
    }
    SIS_Semester {
        uuid id PK
        string name
    }
    SIS_Instructor {
        uuid id PK
        string name
    }
    SIS_User { uuid id PK }
    SIS_Director { uuid id PK }
    SIS_SectionEnrollment { uuid id PK }

    MRSAD_University {
        uuid id PK
        string sis_university_id UK "the reference, not a FK"
    }
    MRSAD_Student {
        uuid id PK
        string sis_student_id "reference"
        string sis_user_id "reference, used for token → person"
    }
    MRSAD_Course { uuid id PK }
    MRSAD_CourseSection { uuid id PK }
    MRSAD_Instructor { uuid id PK }
    MRSAD_SectionEnrollment { uuid id PK }
    MRSAD_AttendanceSession { uuid id PK }
    MRSAD_Attendance { uuid id PK }
    MRSAD_FaceEmbedding { uuid id PK }
    MRSAD_ExamSession { uuid id PK }
    MRSAD_ExamPreAttendance { uuid id PK }
    MRSAD_ProctoringEvent { uuid id PK }
    MRSAD_AbsenceAutomationConfig { uuid id PK }
    MRSAD_AbsenceAutomationState { uuid id PK }
    MRSAD_DropDecisionPrompt { uuid id PK }
    MRSAD_NotificationLog { uuid id PK }
    MRSAD_PlatformAdmin { uuid id PK }
```

*(Attendance/exam/automation entities are drawn with only their `id` here, to keep the combined
picture legible — their full attribute sets are in ERD 1. Nothing about them changes.)*

**Reading this diagram is the point of the assignment.** A `UNIQUE(university_id, sis_student_id)`
constraint plus the sync job is *doing the job a foreign key would do*, across a boundary where a
foreign key is impossible. That is the one architectural fact this whole document exists to show.

---

## 5. Keys & Constraints

Every table's primary key is a surrogate UUID (`id`) except `InstructorAssignment`, whose PK is
the composite `(instructor_id, section_id)` — it has no independent identity, so it needs none.

| Table | Notable FK behavior | UNIQUE | CHECK |
|---|---|---|---|
| `attendance` | `session_id`, `student_id`, `section_id` all `RESTRICT` | `(session_id, student_id)` | `marked_by <> 'ai' OR confidence IS NOT NULL` |
| `attendance_sessions` | `instructor_id` nullable `RESTRICT` | — | `end_time > start_time`; `cardinality(section_ids) >= 1` |
| `proctoring_events` | `student_id` nullable `RESTRICT` | — | `(review_status='unreviewed') = (reviewed_by IS NULL)` |
| `exam_sessions` | — | — | `scheduled_end > start_time`; `grace_minutes >= 0`; `cardinality(course_section_ids) >= 1` |
| `camera_tokens` | `exam_session_id` `CASCADE` | `code_hash` | — |
| `face_embeddings` | `student_id` `CASCADE` | — | — (dimension fixed by the `vector(512)` column type) |
| `absence_automation_config` | `course_id` `RESTRICT` | `course_id` | `drop_threshold >= warning_threshold`; `warning_threshold >= 1`; `re_ask_interval >= 1` |
| `drop_decision_prompts` | all `RESTRICT` | partial: `(student_id, course_id, semester_id)` where `status IN ('pending','sis_failed')` | — |
| `notifications_log` | `related_course_id`, `related_student_id` nullable `RESTRICT` | `dedupe_key` | — |
| `section_enrollments` (both systems) | `RESTRICT` | `(section_id, student_id)` | — |
| `section_schedule` (both systems) | `section_id` `CASCADE` | `(section_id, day_of_week, start_time)` | `end_time > start_time` |
| SIS `users` | `university_id` `RESTRICT` | `email` | — |
| Mrsad `platform_admins` | — | `email` | — |

**Why `RESTRICT` almost everywhere.** Every synced/reference table (`students`, `courses`,
`course_sections`, ...) and every record-of-fact table (`attendance`, `proctoring_events`,
`notifications_log`, ...) uses `ON DELETE RESTRICT`. Attendance history, absence letters, and
proctoring flags are exactly the rows a "clean up the roster" operation must never be able to
silently erase. `CASCADE` is reserved for the handful of tables that are genuinely *part of* their
parent and meaningless alone (`section_schedule`, `face_embeddings`, `camera_tokens`,
`instructor_assignments`), and `SET NULL` for the one place where losing the link is fine
because the fact still needs to exist (`course_sections.instructor_id` — a section without a
primary instructor is still a section).

**NOT NULL vs nullable, by example.** `attendance.confidence` is nullable because a human's mark
has no model score; `proctoring_events.student_id` is nullable because a detection can arrive
before it is tied to a seat; `attendance_sessions.instructor_id` is nullable for the same reason
the field exists as an FK at all — an ad-hoc session may be attributed later. Everything else
that names a real fact (a status, a timestamp of record, a foreign key to the thing a row is
*about*) is `NOT NULL`.

---

## 6. Normalization

**3NF, by construction.** No table repeats a group of columns for a variable-length list (with
one documented exception below), and no non-key column depends on anything other than the whole
primary key. Concretely: `students.email` depends on `students.id` alone, not on any table it
joins to; `attendance.confidence` depends on `attendance.id`, not on `attendance.student_id`; a
student's name is stored exactly once (`students.name`), never copied onto `attendance` or
`section_enrollments`.

**A decomposition actually made, and why.** `absence_automation_config` (one row per **course** —
the thresholds) and `absence_automation_state` (one row per **student + course + semester** — the
running progress) started, in an earlier design, as one table. That table would have repeated
`warning_threshold` and `drop_threshold` on every student's row for that course — a non-key
attribute depending on only part of the natural key `(student_id, course_id, semester_id)`,
textbook 2NF violation. Splitting them means changing a course's threshold is a single-row
update, not an update anomaly waiting to happen across every enrolled student.

**A value deliberately never stored, for the same reason.** The absence *count* that drives the
whole warning/drop machine is not a column anywhere. It is `COUNT(*)` over final `attendance`
rows, computed every time (§6 sample query 3). Storing it would be a transitively-derived value
that a single corrected attendance record could silently make wrong — the same anomaly
normalization exists to prevent, just applied to a computed fact instead of a stored one.

**One documented denormalization, and why.** `course_sections.university_id` duplicates
information already reachable via `course_sections.course_id → courses.university_id`. It is
kept anyway — the code comment on the model is explicit: *"denormalized from the course so
tenant scoping never needs a join."* Every multi-tenant query in the system filters by
`university_id` first; without the duplicate column, that filter would need an extra join on
`courses` on every single query that touches a section, purely to re-derive a fact the row
already logically has. `attendance_sessions.university_id` and `exam_sessions.university_id`
repeat the same trade for the same reason.

**One deliberate repeating group, and why.** `attendance_sessions.section_ids` and
`exam_sessions.course_section_ids` are Postgres array columns, not a bridge table — the one place
this schema does not resolve an M–N with an associative entity. A combined class (two sections of
the same course, same time, same instructor) or a shared exam hall is created **once**, its
membership fixed at that moment, and read only as one unit — the roster query joins through
`section_id` on `attendance`/`exam_pre_attendance`, never through the array. A bridge table would
add a join to every read of something that is never queried by individual member. The `CHECK
(cardinality(...) >= 1)` constraint is the concession that keeps this honest: the array can never
be empty, so "covers zero sections" is not a state the database will hold.

---

## 7. Five Sample Queries

**1. Join across three tables** — the roster an instructor's Attendance page actually needs:
absent students in one finalized session, by name.
```sql
SELECT s.name, s.student_number, a.status, a.timestamp
FROM attendance a
JOIN students s ON s.id = a.student_id
JOIN attendance_sessions sess ON sess.id = a.session_id
WHERE sess.id = :session_id AND a.status = 'absent'
ORDER BY s.name;
```

**2. Aggregation** — the daily absence digest (spec §4.7 B): absences per course, per day, over
finalized sessions only.
```sql
SELECT c.course_code, sess.session_date, COUNT(*) AS absences
FROM attendance a
JOIN attendance_sessions sess ON sess.id = a.session_id
JOIN courses c ON c.id = sess.course_id
WHERE a.status = 'absent' AND sess.status = 'finalized'
GROUP BY c.course_code, sess.session_date
ORDER BY sess.session_date DESC;
```

**3. Business-rule query** — the absence automation's own derived count (spec §4.6): every
student who has already crossed their course's drop threshold, computed live rather than read
from a stored counter.
```sql
SELECT a.student_id, sess.course_id, COUNT(*) AS absence_count, cfg.drop_threshold
FROM attendance a
JOIN attendance_sessions sess ON sess.id = a.session_id AND sess.status = 'finalized'
JOIN absence_automation_config cfg ON cfg.course_id = sess.course_id
WHERE a.status = 'absent'
GROUP BY a.student_id, sess.course_id, cfg.drop_threshold
HAVING COUNT(*) >= cfg.drop_threshold;
```

**4. Lookup by a UNIQUE field** — the exactly-once delivery guarantee behind every warning
letter: has this exact notification already been logged?
```sql
SELECT status, error, sent_at
FROM notifications_log
WHERE dedupe_key = :dedupe_key;
```

**5. Write-path check** — before inserting a new drop-decision prompt, the same guard the
partial unique index backs: is one already open for this student, course and semester?
```sql
SELECT id FROM drop_decision_prompts
WHERE student_id = :student_id AND course_id = :course_id AND semester_id = :semester_id
  AND status IN ('pending', 'sis_failed');
```

**Bonus — two on the SIS side**, since it owns the roster these all depend on.

*Lookup by unique field:* `SELECT * FROM users WHERE email = :email;` — the first step of every
login. *Write-path check (idempotent drop):* before `DELETE`-ing a roster row, confirm it is
still enrolled — `SELECT status FROM section_enrollments WHERE student_id = :sid AND section_id
= :secid;` — the check that makes the drop endpoint safe to retry after a failure on the Mrsad
side.

---

## 8. Mini Data Dictionary

| Entity | System | One line |
|---|---|---|
| `University` | both | The tenant. SIS owns name/logo; Mrsad's copy only adds a timezone. |
| `User` | SIS | The one login identity per person; role decides which profile table applies. |
| `Student` / `Instructor` / `Director` | SIS | Role-specific profile, one row per `User`. |
| `Student` / `Instructor` | Mrsad | Synced copies, extended with a WhatsApp phone and status. |
| `CourseSection` | both | One offering of one course in one semester; Mrsad's copy adds `university_id` for query speed. |
| `SectionEnrollment` | both | The roster; a drop is a status change, never a delete. |
| `AttendanceSession` / `Attendance` | Mrsad | One taken register; one mark per student, human- or AI-sourced. |
| `FaceEmbedding` | Mrsad | A 512-d biometric vector, tagged with the model that produced it. |
| `ExamSession` / `ExamPreAttendance` / `ProctoringEvent` | Mrsad | Exam register, pre-attendance recognition, and instructor-reviewed flags. |
| `AbsenceAutomationConfig` / `...State` / `DropDecisionPrompt` | Mrsad | Per-course thresholds, per-student progress, and the instructor's Yes/No decision (spec §4.6). |
| `NotificationLog` | Mrsad | One row per delivery attempt; the record that nothing was ever silently unsent. |

---

## 9. System Design — Full Flow

```mermaid
flowchart TB
    subgraph Browsers["Browsers"]
        SISUI["SIS Admin UI<br/>(React)"]
        MDash["Mrsad Dashboard<br/>(React)"]
    end

    subgraph SISBackend["Mock SIS — Node/Express :4000"]
        SISAuth["Auth: RS256 JWT issuer<br/>/auth/login, /auth/public-key"]
        SISApi["REST API: roster, courses,<br/>sections, the one write"]
    end
    SISDB[("SIS Postgres")]

    subgraph MrsadBackend["Mrsad — FastAPI :8000"]
        MApi["REST API"]
        SisClient["sis_client.py<br/>(the ONLY bridge to the SIS)"]
        WS["WebSocket hub<br/>/ws/camera  /ws/events"]
        Ticker["Background ticker<br/>grace windows, session end"]
        Automation["Absence automation<br/>(spec 4.6 state machine)"]
    end
    MDB[("Mrsad Postgres<br/>+ pgvector")]

    subgraph ML["ML inference pool (CPU, spawned processes)"]
        MTCNN["MTCNN — face detect"]
        Embed["VGGFace2 embedder<br/>512-d vectors"]
        YOLO["YOLO11 — person / phone"]
    end

    subgraph Ext["External, push-only"]
        SMTP["SMTP — email"]
        Twilio["Twilio — WhatsApp"]
    end

    SISUI -- "CRUD, login" --> SISApi
    MDash -. "1. hosted-login redirect<br/>(browser only, spec 3.4/6.2)" .-> SISApi
    MDash -- "2. bearer-token API calls" --> MApi
    MDash == "3. camera frames / live events (WS)" ==> WS

    MApi -- "verify token, sync roster,<br/>DELETE roster (the one write)" --> SisClient
    SisClient -- "X-Service-Key + JWT" --> SISApi
    SISApi --> SISDB

    MApi --> MDB
    WS --> MApi
    WS -- "frames" --> ML
    ML -- "matches / detections" --> MApi
    Ticker --> MDB
    Ticker --> Automation
    Automation --> MDB
    Automation -- "push: warnings, exam-absence notices" --> SMTP
    Automation --> Twilio
```

**The flow, end to end:**

1. **Onboarding.** A Platform Admin registers a university by its SIS id; Mrsad syncs the roster
   (`sis_client.py`, read-only) into its own tables.
2. **Sign-in.** An instructor's browser is redirected to the SIS's own login page — Mrsad never
   sees the password — and returns with a signed RS256 token Mrsad verifies against the SIS's
   public key.
3. **A class period.** The dashboard shows today's session, auto-detected from the synced
   schedule. Starting it opens `/ws/camera`; frames stream to the ML pool (MTCNN → embedder,
   matched against `face_embeddings` in pgvector); marks and suggestions push back over
   `/ws/events`.
4. **Finalize.** The instructor commits the session. Every un-marked student becomes an `absent`
   row — the moment those rows exist, `absence_automation` runs: it counts (never stores) each
   student's absences and, past a threshold, pushes a warning by email/WhatsApp or raises a
   drop-decision prompt in the platform.
5. **An exam** follows the same camera pipeline plus YOLO for phone/person detection, its own
   grace-window ticker, and produces `proctoring_events` an instructor must review before they
   mean anything.
6. **Reports are pulled, never pushed** — a live query over `attendance`/`exam_pre_attendance`/
   `proctoring_events`, read whenever an instructor or director opens the page.
