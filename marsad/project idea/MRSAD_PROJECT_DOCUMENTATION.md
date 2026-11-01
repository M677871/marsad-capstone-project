# Mrsad — Project Documentation

*This document lives in the codebase as the source of truth for how the system is built and how its pieces fit together. Read this before touching any service.*

---

## 1. What Mrsad Is

Mrsad is an AI-assisted platform for automated classroom attendance and exam proctoring. It recognizes enrolled students passively from a classroom webcam (no action required from the student), and during exams performs an automatic pre-attendance check followed by continuous monitoring for a small set of well-defined, potentially suspicious behaviors — always surfaced to the instructor as a flag for review, never as an automatic accusation.

Mrsad is deliberately built as an **extension**, not a standalone platform. It owns no identity data and no login system of its own for university-scoped users. Every director, instructor, student, course, and section originates from a university's **Student Information System (SIS)** — for this project, a purpose-built **mock SIS** that stands in for a real one.

Accuracy is a first-class, actively-tracked requirement, not an afterthought: both the attendance recognition pipeline and the proctoring detectors are expected to be as reliable as the underlying models and evaluation process can make them, which is why a dedicated validation/evaluation methodology exists for the AI pipeline (Section 4.8) rather than shipping whatever the last training epoch happened to produce.

---

## 2. The Two-System Boundary — Read This First

This is the single most important architectural fact about the codebase: **Mrsad and the mock SIS are two completely separate systems**, in two separate technology stacks, communicating only over HTTP APIs.

```
┌─────────────────────────┐         HTTP only          ┌─────────────────────────┐
│        MOCK SIS           │◀───────────────────────▶│          MRSAD            │
│                            │   (auth + roster APIs)    │                            │
│  Node.js + Express          │                            │  Python + FastAPI          │
│  React (admin UI)           │                            │  React (dashboard)         │
│  Its own database            │                            │  Its own database           │
│                            │                            │  (PostgreSQL + pgvector)   │
└─────────────────────────┘                            └─────────────────────────┘
```

**No shared database. No shared code.** Nearly all interaction between the two systems is read-only from Mrsad's side (Section 3.5) — with exactly **one** documented exception, the student-drop write-back (Section 4.6), which is itself deliberate and narrowly scoped rather than an erosion of the boundary. This is intentional: it's what makes the claim "Mrsad can plug into any university's SIS" actually true rather than aspirational. If the mock SIS were ever swapped for a real university's SIS, nothing in Mrsad's codebase should need to change — only the base URL and public key Mrsad points at, plus confirmation that the real SIS exposes the same write endpoint for drops.

Why two different tech stacks (Node.js/React for the SIS, Python/FastAPI/React for Mrsad) rather than one unified stack: it reinforces the separation at the tooling level, not just the architecture level — nobody on the team can accidentally import SIS code into Mrsad or vice versa, because they're not even in the same language.

---

## 3. Mock SIS — Full Specification

### 3.1 Responsibilities

The mock SIS exists to simulate what a real university's SIS already provides. It owns:

- **Identity & authentication** — usernames, passwords, login, for Directors, Instructors, and Students
- **Roles** — Director/Admin, Instructor, Student, per university
- **Academic structure** — universities (including branding/logo), semesters, courses, sections, section rosters, instructor-course assignments, and each section's regular weekly meeting schedule (Section 4.11)
- **Enrollment records** — including honoring a drop request that originates in Mrsad (Section 4.6)

It explicitly does **not** own:

- **Biometric data of any kind** — no photos, no embeddings. This is not standard SIS functionality anywhere, and is intentionally out of scope so the "works with any real SIS" claim holds.
- **Attendance, proctoring, or notification data** — all of that belongs to Mrsad.
- **The UI/UX design language Mrsad uses.** The mock SIS's own admin interface is purely functional — a plain, data-entry-focused UI is entirely acceptable. None of the design requirements in Section 7 apply to it; Mrsad's design consistency requirements are specific to Mrsad's own frontend.

### 3.2 Tech Stack

| Layer | Technology |
|---|---|
| Backend | Node.js + Express |
| Database | PostgreSQL (simple relational schema — no vector types needed here) |
| ORM | **Mandatory — Prisma** (all database access goes through it; no raw SQL queries in application code). Prisma is preferred here over Sequelize for its type-safe schema-as-code workflow, which pairs well with a small, fast-moving mock service. |
| Auth | `jsonwebtoken` (RS256 — asymmetric signing, see 3.4) + `bcrypt` for password hashing |
| Frontend | React (a simple admin UI for data entry — not a polished product, just functional) |

### 3.3 Data Model

```
universities
  id, name, logo_url, created_at
  -- logo_url is what Mrsad's header renders dynamically (Section 7) —
  -- there is no per-university logo stored or hardcoded inside Mrsad itself

semesters
  id, university_id, name, start_date, end_date

users                         -- login identity, any role
  id, university_id, email, password_hash, role
  (role: "director" | "instructor" | "student")

students                      -- profile data for a user with role="student"
  id, user_id, name, student_number, status

instructors                   -- profile data for a user with role="instructor"
  id, user_id, name

directors                     -- profile data for a user with role="director"
  id, user_id, name, department

courses
  id, university_id, course_code, course_name

course_sections
  id, course_id, semester_id, section_name, instructor_id, room

section_schedule              -- the section's REGULAR weekly meeting time(s)
  id, section_id, day_of_week, start_time, end_time
  -- e.g. section_id=CSIS222-A, day_of_week="Friday", 08:00-09:30
  -- a section can have more than one row here (meets twice a week, etc.)

section_enrollments           -- the roster
  id, student_id, section_id, enrolled_at, status ("enrolled" | "dropped")
```

### 3.4 Authentication Design — What Mrsad Actually Depends On

This is the load-bearing part of the mock SIS. It must:

1. Accept a login (email + password), verify against `users`, and on success issue a **signed JWT** containing `user_id`, `role`, and `university_id`.
2. Sign that JWT with an **RS256 private key** (asymmetric — not a shared secret). This means the SIS holds the private key, and Mrsad only ever needs the corresponding **public key** to verify a token — it can confirm a token is genuine without ever being able to forge one itself. This is the standard trust model for federated login (OAuth 2.0 / OpenID-Connect-style) and is what makes the architecture actually secure rather than just conveniently structured.
3. Expose that public key at a fixed, documented endpoint so Mrsad can fetch and cache it.

```
POST /auth/login
  body: { email, password }
  → 200: { token: "<signed JWT>", user: { id, role, university_id } }
  → 401: invalid credentials

GET /auth/public-key
  → 200: { publicKey: "<PEM-formatted RSA public key>" }
```

This login flow is exclusively for **university-scoped** users (Director, Instructor, Student). Mrsad's own Platform Admin role is authenticated differently and never touches the SIS at all — see Section 4.2.

### 3.5 Roster / Data API — What Mrsad Syncs

```
GET  /universities/:id                       -- includes logo_url, name
GET  /universities/:id/students
GET  /universities/:id/instructors
GET  /universities/:id/courses
GET  /courses/:id/sections
GET  /sections/:id/roster                     -- list of enrolled student_ids
GET  /sections/:id/schedule                   -- regular weekly meeting time(s)
GET  /instructors/:id/assigned-sections
GET  /semesters?university_id=:id
```

All of the above are read-only from Mrsad's perspective — the mock SIS's own React admin UI is where a director actually creates/edits this data; Mrsad only ever reads it.

**The one deliberate exception — a write endpoint, used only by the drop-decision workflow (Section 4.6):**

```
DELETE /sections/:id/roster/:studentId
  → marks that section_enrollments row status="dropped"
  → 200: { success: true }
```

This is the **only** write operation Mrsad is ever permitted to call against the SIS, and it exists specifically because a "drop" is an official enrollment action that must be reflected in the university's real system of record — not something Mrsad can silently decide on its own behalf. Every other interaction stays strictly read-only.

### 3.6 Folder Structure

```
senior_project/
├── SIS/
│   ├── backend/
│   │   ├── src/
│   │   │   ├── routes/
│   │   │   │   ├── auth.routes.js
│   │   │   │   ├── universities.routes.js
│   │   │   │   ├── students.routes.js
│   │   │   │   ├── instructors.routes.js
│   │   │   │   ├── courses.routes.js
│   │   │   │   ├── sections.routes.js
│   │   │   │   └── enrollments.routes.js     -- includes the DELETE roster endpoint
│   │   │   ├── prisma/
│   │   │   │   └── schema.prisma             -- the ORM schema, source of truth for the DB
│   │   │   ├── middleware/
│   │   │   ├── utils/
│   │   │   │   └── jwt.js                    -- signing logic, RS256 keypair loading
│   │   │   └── app.js
│   │   ├── keys/
│   │   │   ├── private.pem                   -- NEVER committed — .gitignored
│   │   │   └── public.pem                    -- safe to expose via the API
│   │   ├── package.json
│   │   └── .env.example
│   └── frontend/
│       ├── src/
│       │   ├── pages/
│       │   │   ├── Login.jsx
│       │   │   ├── Universities.jsx
│       │   │   ├── Students.jsx
│       │   │   ├── Instructors.jsx
│       │   │   ├── Courses.jsx
│       │   │   └── Sections.jsx
│       │   └── App.jsx
│       └── package.json
└── marsad/
    └── ...  (see Section 4.10)
```

---

## 4. Mrsad — Full Specification

### 4.1 Roles

| Role | Scope | Authenticated via |
|---|---|---|
| Platform Admin | Manages university tenants at the platform level (branding, creation) | Mrsad's own local login — the one deliberate exception, see 4.2 |
| University Director/Admin | Full access within their university — any course, any section | SIS-federated token |
| Instructor | Only the courses/sections formally assigned to them | SIS-federated token |
| Student | Only their own attendance/exam records | SIS-federated token |

### 4.1.1 Every Automated Notification, at a Glance

Before the detailed workflows below, here is every automatic notification Mrsad sends, in one place — what triggers it, who receives it, and how:

| Trigger | Recipients | Channels | Push or In-Platform? |
|---|---|---|---|
| Student reaches `warning_threshold` absences in a course | Student + Instructor | Email + WhatsApp | Pushed |
| Student reaches `drop_threshold` absences | Instructor only (Yes/No decision) | In-platform alert | In-platform, not pushed |
| Instructor answers "No" to a drop prompt | Student | Email + WhatsApp | Pushed |
| Instructor answers "Yes" to a drop prompt | — (the student is dropped in both Mrsad AND the SIS, see 4.6) | — | System action, not a message |
| Student marked absent from an exam (post grace-window) | Student + Instructor | Email + WhatsApp | Pushed |
| A proctoring event is flagged during a live exam | Instructor | WebSocket (real-time) | In-platform, not pushed |
| Post-exam / daily / semester reports become available | Nobody — instructor opens them | — | Pulled, never pushed |

### 4.1.2 Login — Two Entry Points on Mrsad's Home Page

Mrsad's home/login page presents exactly **two** buttons, because it serves two fundamentally different kinds of user:

```
┌─────────────────────────────────────────────┐
│                                               │
│               [ Login with SIS ]             │  ← Directors, Instructors,
│                                               │     Students of any onboarded
│           [ Login as Admin ]                 │     university
│                                               │
│                                               │  ← Mrsad's own Platform Admin,
│                                               │     used to create/manage
│                                               │     universities
└─────────────────────────────────────────────┘
```

- **"Login with SIS"** redirects to the SIS's own login page (Section 3.4). Mrsad never sees the password; it only ever receives and verifies the signed token that comes back.
- **"Login as Admin"** is a completely separate flow, authenticating directly against Mrsad's own local `platform_admins` table (Section 4.2). This is the sole exception to "Mrsad has no local accounts" — and it exists precisely because the Platform Admin's job (onboarding a new university in the first place) has to happen *before* that university's SIS is even necessarily connected, so it cannot depend on SIS authentication at all.

### 4.2 Authentication on Mrsad's Side

For **University Director, Instructor, and Student** — the three SIS-federated roles — Mrsad has **no local username/password table**. Every request carries the JWT issued by the mock SIS. Mrsad:

1. Fetches and caches the SIS's public key (`GET /auth/public-key`)
2. Verifies every incoming token's signature against that key before trusting anything in it
3. Reads `role` and `university_id` directly from the verified token to drive RBAC — never from anything stored locally

**Platform Admin is the one deliberate exception.** Mrsad maintains a small `platform_admins` table of its own (hashed passwords via a standard library, e.g. `passlib`/`bcrypt`), used solely for the "Login as Admin" flow above. A Platform Admin's session is scoped to platform-level actions only (creating/branding universities) — it is never used to access any university's attendance, proctoring, or student data, which always requires an SIS-issued token instead.

```
mrsad/backend/app/core/sis_client.py
```
is the **only** module in the entire Mrsad codebase permitted to talk to the mock SIS. Every SIS interaction — token verification, roster sync, and the single drop write-back — goes through it. This keeps the integration boundary auditable in one place instead of scattered across the codebase.

### 4.3 Biometric Enrollment — Native to Mrsad

A student already exists in Mrsad's local database (synced from the SIS) before enrollment happens. Enrollment is a deliberate, one-time action performed *inside* Mrsad by a Director/Admin:

```
Director (authenticated via SIS token) selects an already-synced student
        │
        ▼
Captures photo(s) directly in Mrsad's enrollment UI
        │
        ▼
Face detected → fine-tuned embedder → 512-d embedding
        │
        ▼
Embedding stored in Mrsad's DB, linked to student_id — photo discarded
```

This never touches the SIS. Biometric data is exclusively Mrsad's responsibility, since photo storage is not standard SIS functionality — requiring it from every SIS would break the "works with any SIS" claim.

### 4.4 Attendance — Live, Section-Aware, Passive

```
Instructor opens "Attendance"
        │
        ▼
System auto-detects the matching session for right now (Section 4.11) —
no manual course-picking when an exact schedule match exists
        │
        ▼
Camera(s) sample frames continuously (~5 fps)
        │
        ▼
Face detected → embedding → cosine match against enrolled students
        │
        ▼
Matched student on the selected roster(s)?
  → already marked present this session? → ignore (dedup)
  → not yet marked → confirm across a few consecutive detections → mark present
```

No action is required from the student. Attendance for a combined session is recorded under each student's own actual section, not a merged blob — this keeps per-section history clean.

### 4.5 Exam Proctoring — Automatic Pre-Attendance, Then Continuous Monitoring

**Step 1 — Automatic pre-attendance (not a manual instructor action):**

1. Instructor clicks "Start Exam" for a chosen scope (one section, all sections of a course, or multiple courses combined into one exam hall session).
2. From that moment, the recognition pipeline runs continuously against every student on the exam's combined roster, exactly like a live attendance session.
3. A **grace window** applies — a configurable duration after exam start (default: 15 minutes) during which students can still arrive and be recognized normally.
4. When the grace window closes, the system finalizes pre-attendance: every roster student recognized at least once is marked **Present**; everyone else is marked **Absent**.
5. **For every student marked Absent, exactly one notification is sent immediately, to two recipients, on two channels:**
   - **Recipients:** the absent student, and the instructor of that student's specific course (not the whole combined roster's instructors generically — resolved correctly per student even in a combined multi-course exam hall)
   - **Channels:** Email and WhatsApp
   - **Content (student):** "You were marked absent for the [Course Name] exam on [date]."
   - **Content (instructor):** "[Student Name] ([Student ID]) was marked absent for the [Course Name] exam on [date]."
   - Logged in `notifications_log` with `type="exam_absence"`.

**Step 2 — Continuous monitoring, for the exam's remaining duration:**

Sampled frames are checked for three conditions, each requiring the condition to persist for several consecutive seconds before it counts (a single bad frame never triggers anything):

- Face not visible
- More than one person in frame
- Phone detected

When a condition persists long enough, a `proctoring_event` is created and pushed to the instructor in real time via WebSocket. The instructor reviews it — the system never declares cheating on its own; every event carries a `review_status` (unreviewed / confirmed / dismissed) that only the instructor can set.

### 4.6 Absence Automation — Warning & Drop Workflow, in Full Detail

This is one of Mrsad's most important automations, and every rule governing it must be unambiguous — laid out below exactly as it must be implemented.

**Configuration (set once per course, editable anytime):**

On a course settings page, the Instructor (or a Director/Advisor, who can override any instructor's setting within their department) sets three numbers:

| Setting | Meaning | Example |
|---|---|---|
| `warning_threshold` | Absence count at which a warning letter fires | 3 |
| `drop_threshold` | Absence count at which the instructor is asked whether to drop the student | 6 |
| `re_ask_interval` | After a "No" on the drop decision, how many further absences before asking again | 1 (ask again at every subsequent absence) |

**The trigger — runs every single time a student is marked absent in a course** (whether by the AI or by manual instructor override, per Section 4.4/RBAC manual-control rules):

```
Student marked absent in Course X
        │
        ▼
absence_count[student][course] += 1
        │
        ▼
absence_count == warning_threshold?
   YES → fire WARNING LETTER (below), exactly once ever for this
         student+course (never re-fires at the same threshold again)
        │
        ▼
absence_count == drop_threshold, OR
(absence_count > drop_threshold AND a previous "No" was given AND
 re_ask_interval has elapsed since)?
   YES → fire DROP DECISION PROMPT (below)
```

**WARNING LETTER — fires once, at `warning_threshold`:**

- **Recipients:** the student AND the instructor of that course/section
- **Channels:** Email AND WhatsApp, to both recipients
- **Content (student):** "Dear [Student Name], you have reached [N] absences in [Course Name] ([Course Code]). Continued absences may affect your standing in this course."
- **Content (instructor):** "[Student Name] ([Student ID]) has reached [N] absences in [Course Name]."
- Logged in `notifications_log` with `type="absence_warning"`.

**DROP DECISION PROMPT — fires at `drop_threshold`, and again per `re_ask_interval` if previously declined:**

- **Recipient:** the instructor **only** — delivered as an **in-platform prompt** (a WebSocket real-time alert plus a persistent item on their dashboard until acted on), **not** email or WhatsApp. This is a decision the instructor must actively make, not a notice to read later.
- **Prompt text:** "[Student Name] has reached [N] absences in [Course Name]. Drop this student from the course?" — with **Yes** / **No** buttons.
- **If the instructor selects YES — the student is dropped from BOTH systems, in this exact order:**
  1. Mrsad's backend calls the SIS's write endpoint: `DELETE /sections/:id/roster/:studentId`, marking the enrollment `status="dropped"` in the SIS — the university's actual system of record.
  2. Only once that call succeeds does Mrsad mark the student dropped in its own local reference data and stop tracking further absences for that student+course.
  3. The action is written to `manual_override_log`: who approved it, when, and an optional reason.
  4. If the SIS call fails (network error, SIS down, etc.), Mrsad does **not** silently mark the student dropped locally — the instructor sees a clear error and the drop must be retried, since a "dropped in Mrsad but still enrolled in the SIS" state would be a real data-integrity problem.
- **If the instructor selects NO:**
  1. The student is **not** dropped.
  2. A **reminder letter** (Email + WhatsApp) is sent to the student: "Dear [Student Name], you have reached [N] absences in [Course Name]. Please contact your instructor if you have questions about your attendance standing."
  3. The absence count keeps incrementing with any further absence.
  4. The Drop Decision Prompt fires again automatically once `re_ask_interval` further absences have occurred (default: the very next absence).

**Worked example, to remove any ambiguity:**

> Dr. Ahmad teaches CS401 and sets `warning_threshold = 3`, `drop_threshold = 6`, `re_ask_interval = 1`.
>
> - Student **Sara** is marked absent for the 3rd time in CS401 → Sara and Dr. Ahmad both receive a warning email and WhatsApp message immediately.
> - Sara is marked absent for the 6th time → Dr. Ahmad receives an in-platform prompt: *"Sara has 6 absences in CS401. Drop her?"*
>   - If Dr. Ahmad clicks **Yes** → Sara is dropped from CS401 in the SIS first, then in Mrsad, both logged.
>   - If Dr. Ahmad clicks **No** → Sara receives a reminder email and WhatsApp message, and Dr. Ahmad will be asked the same question again the moment Sara records her 7th absence.

### 4.7 Reporting — In-Platform Only, Never Pushed

**Hard rule distinguishing this from Section 4.5/4.6:** the warning letters, drop reminders, and exam-absence notices above are all **pushed** to people via email/WhatsApp the moment they happen. Everything in this section is the opposite — an instructor (or director) **pulls** these reports by opening the platform, **at any time, for any course they teach**. Nothing below is ever emailed or WhatsApped automatically.

**A. Post-Exam Report**
- **Trigger:** fires automatically the instant an exam session ends (either the instructor ends it manually, or its scheduled `end_time` passes).
- **Content, exactly three lists:**
  1. **Present** — every student confirmed present during the pre-attendance grace window (Section 4.5), with their detected timestamp
  2. **Absent** — every roster student never detected (the same group who already received the exam-absence email/WhatsApp in 4.5 — this report is where the instructor sees them consolidated, not a new notification)
  3. **Flagged for Review** — every student with ≥1 `proctoring_event` during the session, each shown with event type, timestamp, confidence, and current `review_status`
- **Access:** appears directly on that exam session's page the moment it's generated, and remains permanently accessible later through the Historical Dashboard (below) — an instructor can reopen any past exam's full report at any time.

**B. Daily Absence Digest**
- **Trigger:** compiled automatically once per day, per course, after that day's attendance sessions are finalized.
- **Content:** the list of students marked absent in that course, that specific day.
- **Access:** appears under that course's "Reports" tab. Not pushed anywhere — the instructor checks it when they choose to.

**C. End-of-Semester Absence Summary**
- **Trigger:** available on demand, at any point during or after a semester (not only once the semester technically ends) — it simply reflects the data recorded so far for the selected semester.
- **Content:** for the selected course and semester, every student with **≥1 recorded absence**, alongside their total absence count and attendance percentage for that course.
- **Access:** Reports tab, scoped to a specific semester + course selection.

**D. Historical Reports Dashboard**
- A dedicated section, separate from the live/real-time dashboard, where an instructor (or a director, scoped across their whole department) selects **Semester → Course**, and from there either:
  - views the daily/semester aggregate views (B and C above), or
  - opens any specific past exam or attendance session to re-view its full report (A above), exactly as it looked when first generated.

All four report types are implemented as **queries** over `attendance`, `exam_pre_attendance`, and `proctoring_events` — there is no separate "reports" table duplicating this data; the report is always a live read of the underlying records.

### 4.8 AI Pipeline

**Attendance (trained):** a `InceptionResnetV1` backbone (pretrained on VGGFace2), fine-tuned with an ArcFace-style angular-margin loss on a CASIA-WebFace subset, evaluated on LFW (verification accuracy, FAR/FRR, EER). Training happens offline on rented GPU compute (Colab); the deployed system performs inference only and needs no GPU.

**Proctoring (pretrained, not trained):** person and phone detection use a stock pretrained YOLO model (both classes already exist in COCO); the face-presence check reuses the same face detector used for attendance preprocessing. No training pipeline needed for this half of the system — a deliberate scope decision, not an oversight.

**Status:** the hardened training pipeline (identity-preserving validation split, best-checkpoint-by-validation-loss selection, calibrated ArcFace margin for a small identity count, differential learning rates, domain-appropriate augmentation) has been run, producing `marsad/ML/finetuned_facenet_arcface_final.pth`. Full LFW verification accuracy, FAR/FRR, and EER numbers for this checkpoint should be recorded here once the evaluation pass is complete, so this section stays an accurate, current record rather than a plan. Accuracy remains an explicit, ongoing requirement (Section 1) — if a future run underperforms the previous best checkpoint, the earlier checkpoint should be kept in production rather than replaced.

### 4.9 Data Model (single PostgreSQL + pgvector database)

```
-- synced from SIS (read-mostly, refreshed via sis_client.py)
students(id, sis_student_id, university_id, name, ...)
courses(id, sis_course_id, university_id, ...)
course_sections(id, sis_section_id, course_id, semester_id, instructor_id, room)
section_schedule(id, section_id, day_of_week, start_time, end_time)   -- synced from SIS
instructor_assignments(instructor_id, section_id)

-- owned entirely by Mrsad
platform_admins(id, email, password_hash)          -- the ONE local-account exception
adhoc_attendance_sessions(id, section_id, instructor_id, date, start_time, end_time)
  -- an instructor-created EXTRA session outside the regular SIS schedule
  -- (Section 4.11) — operational scheduling data, not official academic
  -- timetabling, so it stays in Mrsad rather than being written back to the SIS
face_embeddings(id, student_id, embedding VECTOR(512), created_at)
attendance_sessions(id, course_id, section_ids[], start_time, end_time)
attendance(id, session_id, student_id, section_id, timestamp, status, confidence, marked_by)
exam_sessions(id, course_section_ids[], start_time, end_time)
exam_pre_attendance(id, exam_session_id, student_id, course_id, status, notified_at)
proctoring_events(id, exam_session_id, student_id, camera_id, event_type, confidence, timestamp, review_status)
absence_automation_config(id, course_id, warning_threshold, drop_threshold, re_ask_interval)
notifications_log(id, recipient_id, channel, type, sent_at, related_course_id)
manual_override_log(id, performed_by, action_type, target_record_id, reason, timestamp)

-- NEVER stored here: passwords/credentials for university-scoped roles
-- (those belong to the SIS alone — platform_admins is the sole exception)
```

### 4.10 Folder Structure

```
senior_project/
├── SIS/                              -- see Section 3.6
└── marsad/
    ├── backend/
    │   ├── app/
    │   │   ├── api/                     -- auth, students, courses, attendance, exams, reports
    │   │   ├── models/                  -- SQLAlchemy ORM models (mandatory — see 4.10.1)
    │   │   │   └── embedding.py         -- uses pgvector's SQLAlchemy VECTOR type
    │   │   ├── services/
    │   │   │   ├── email_service.py
    │   │   │   ├── whatsapp_service.py  -- Twilio
    │   │   │   ├── absence_automation.py
    │   │   │   ├── scheduling_service.py  -- Section 4.11 auto-detection logic
    │   │   │   └── reporting_service.py
    │   │   ├── core/
    │   │   │   ├── sis_client.py        -- the ONLY SIS integration point (read + the one write)
    │   │   │   ├── auth.py              -- SIS token verification + platform_admin local auth
    │   │   │   └── database.py
    │   │   └── main.py
    │   ├── alembic/                     -- ORM migrations
    │   └── requirements.txt
    ├── ML/
    │   ├── recognition/
    │   │   ├── face_detector.py
    │   │   ├── embedder.py              -- loads finetuned_facenet_arcface_final.pth
    │   │   └── matcher.py               -- cosine similarity vs pgvector
    │   ├── proctoring/
    │   │   ├── object_detector.py       -- pretrained YOLO
    │   │   └── presence_checker.py
    │   ├── attendance_logic.py
    │   ├── proctoring_logic.py
    │   ├── senior.ipynb                 -- training/evaluation notebook
    │   └── finetuned_facenet_arcface_final.pth
    ├── frontend/
    │   ├── src/
    │   │   ├── pages/                   -- role-aware, driven by the SIS token
    │   │   ├── components/
    │   │   │   ├── Header.jsx           -- 5-button nav + dynamic university logo (Section 7)
    │   │   │   └── Footer.jsx
    │   │   └── hooks/
    │   │       └── useAuth.js           -- reads role/university_id from the verified token
    ├── docs/
    │   ├── MRSAD_PROJECT_DOCUMENTATION.md   -- this file
    │   └── dashboard_design_reference.png   -- Section 7 design reference
    └── docker-compose.yml
```

### 4.10.1 ORM — Mandatory for Both Systems

Every database interaction in the codebase goes through an ORM — no raw SQL strings in application code, on either side of the boundary:

- **Mrsad (Python/FastAPI):** SQLAlchemy, with Alembic managing migrations. The `face_embeddings.embedding` column uses `pgvector`'s SQLAlchemy integration (`pgvector.sqlalchemy.Vector`) so the vector column is defined as an ORM model field like any other, not hand-written SQL.
- **Mock SIS (Node.js/Express):** Prisma, with its schema (`schema.prisma`) as the single source of truth for the SIS database structure.

This is a hard project rule, not a preference: it keeps the entire data layer expressed as versioned, reviewable code rather than ad hoc queries scattered across the codebase.

### 4.11 Dynamic Scheduling, Session Auto-Detection & the Instructor Dashboard

Everything in this section follows one governing rule: **the instructor should never have to manually find or pick the right course/session — the system already knows, from the schedule, what's happening right now.**

**A. Regular weekly schedule (synced from the SIS):**

Each section has one or more `section_schedule` rows (Section 3.3): a day of week plus a start/end time — e.g., CSIS222's Section A meets Friday 08:00–09:30. This is official academic timetabling, so it lives in the SIS and is synced into Mrsad exactly like the rest of the roster data.

**B. Ad-hoc extra sessions (created directly in Mrsad by the instructor):**

Sometimes an instructor needs an attendance session outside the regular schedule — e.g., an extra Saturday 08:00–09:30 session for CSIS222. This is created inside Mrsad itself, not the SIS (it's operational scheduling for attendance-taking, not an official timetable change):

```
Instructor opens "Create Extra Session"
        │
        ▼
Chooses the course from a dropdown — populated ONLY with courses/
sections this instructor actually teaches (from instructor_assignments)
        │
        ▼
Picks a date + start/end time
        │
        ▼
Saved as an adhoc_attendance_session
```

**C. Attendance auto-detection — how "Attendance" behaves when opened:**

```
Instructor clicks "Attendance"
        │
        ▼
System computes: current day-of-week + current time
        │
        ▼
Does this match ANY of:
  (a) a section_schedule entry for a course this instructor teaches, or
  (b) an adhoc_attendance_session this instructor created,
  at exactly this day/time?
        │
   ┌────┴────┐
  YES        NO
   │           │
   ▼           ▼
Shows ONLY   Shows nothing to take attendance for —
that one     there is no session scheduled right now
matching
course/session
automatically —
no manual
course-picking
```

Example: it's Friday, 08:15. CSIS222 Section A is scheduled Friday 08:00–09:30. The instructor opens Attendance and sees only CSIS222 — not a list of all their courses to choose from.

**D. The main dashboard — today's events, live:**

The dashboard shows, for **today only**, every session (regular + ad-hoc) this instructor has: course name, time, and room. On a day with nothing scheduled (a weekend, a day off), the dashboard shows nothing — no placeholder, no empty list styling implying something's missing, just genuinely empty.

**The moment a session is completed, it disappears from the dashboard immediately** — either because its scheduled `end_time` has passed, or because the instructor explicitly ended the attendance/exam session early. Example: an instructor teaches Monday 08:00–09:30. At 09:31 (or the moment they click "End Session," if earlier), that entry is gone from their dashboard for the rest of the day — reopening the dashboard at 10:00 shows only what's still upcoming today, not what already happened.

### 4.12 Help / Onboarding

A dedicated **Help** section (Section 7 — one of the five header nav items) provides in-platform usage instructions: how to take attendance, how to start/monitor an exam, how absence automation and reporting work, and how to read a proctoring event. This exists so a new instructor can self-serve rather than needing a walkthrough from the development team.

---

## 5. Running Both Systems Locally

Since they're fully independent services, they're started independently:

```bash
# Terminal 1 — mock SIS backend
cd SIS/backend && npm install && npm run dev          # http://localhost:4000

# Terminal 2 — mock SIS frontend
cd SIS/frontend && npm install && npm run dev          # http://localhost:5173

# Terminal 3 — Mrsad backend
cd marsad/backend && pip install -r requirements.txt && uvicorn app.main:app --reload  # http://localhost:8000

# Terminal 4 — Mrsad frontend
cd marsad/frontend && npm install && npm run dev       # http://localhost:5174
```

Mrsad's `.env` must point at the mock SIS's base URL (`SIS_BASE_URL=http://localhost:4000`) — this is the primary configuration coupling between the two systems.

---

## 6. Architectural Principles (do not violate these while building)

1. **Separation of concerns at the system boundary** — the SIS owns identity/roster; Mrsad owns everything that happens during attendance/proctoring. No shared database, ever.
2. **Federated trust, not federated data** — for university-scoped roles, Mrsad verifies signed tokens and never stores a password. Platform Admin (Section 4.2) is the one deliberate, narrowly-scoped exception, required because platform-level actions must not depend on any single university's SIS being connected.
3. **Human-in-the-loop, everywhere** — the AI proposes (an identity match, a suspicious-event flag, a drop candidate); a human confirms every consequential action.
4. **One database, extended, not multiplied** — pgvector is a column type inside Mrsad's single PostgreSQL database, not a separate vector database.
5. **Training and inference are separate** — the model trains once, offline, on rented GPU compute; the deployed system runs inference only.
6. **Biometric data is exclusively Mrsad's responsibility** — never assumed to exist in any SIS, real or mock.
7. **All database access goes through an ORM** — SQLAlchemy in Mrsad, Prisma in the SIS. No raw SQL in application code, on either side.
8. **Everything user-facing is dynamic, never hardcoded** — university branding (logo), what a schedule shows, what's on the dashboard, and what course an instructor sees when taking attendance are all computed live from synced data and the current date/time, not fixed at build time.

---

## 7. Design

**Philosophy:** simple, effective, easy to use. Mrsad is a tool instructors use every day between classes — it should never require a manual to operate for its core flows (Section 4.12's Help section exists for the rest).

**Reference layout** — Mrsad's main dashboard should follow the same clean, uncluttered structure shown below (a real reference screenshot, not a mockup):

![Mrsad dashboard design reference](dashboard_design_reference.png)

*(Place the image file at `marsad/frontend/docs/dashboard_design_reference.png`, matching the path this document links to — it ships alongside this file.)*

**Header, exactly five navigation items** (replacing this reference's two-item nav):

```
[ University Logo ]     Dashboard   Attendance   Proctoring   Reports   Help          [ User Menu ](user main image, the balck/light(white) mode, signout (like the header in the attached image))
```

- The **university logo is never hardcoded** — it's fetched live from the SIS (`GET /universities/:id` → `logo_url`, Section 3.3/3.5) and rendered in the header, per Principle 8 above. A different university's Mrsad session shows a different logo automatically, with no code change.
- The five nav items map directly to Sections 4.4 (Attendance), 4.5 (Proctoring), 4.7 (Reports), and 4.12 (Help), plus the auto-populated Dashboard from Section 4.11.

**Footer:** required on every page (the reference screenshot doesn't show one — Mrsad adds one regardless), typically holding minimal, low-emphasis content (e.g., version info, a link to Help/support).

**Scope note:** none of this design language applies to the mock SIS's own frontend (Section 3.1) — that interface is intentionally plain and functional, since it's not the product being evaluated.
