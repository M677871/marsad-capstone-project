# Mrsad + Mock SIS — Implementation Plan

*This is the living plan. The requirements come from
`marsad/project idea/MRSAD_PROJECT_DOCUMENTATION.md` (the "spec"), which is read-only. What has
actually been built is in [ARCHITECTURE.md](ARCHITECTURE.md), and the current state is in
[PROGRESS.md](PROGRESS.md). When a decision changes, update this file and add the change to §16.*

---

## 1. Understanding of the Project

**Mrsad** is an AI-assisted platform for university classes. It does four things:
- It takes attendance **passively**, by recognizing enrolled students' faces from a classroom
  webcam.
- It **proctors in-person exams**. It first takes automatic attendance within a grace window,
  then watches continuously for three flagged behaviors: face not visible, more than one person,
  and phone visible.
- It runs **absence automation**: warning letters, drop decision prompts, and the drop write-back
  to the SIS.
- It provides **pulled reports**: post-exam, daily digest, semester summary, and history.

Mrsad is an **extension**, not a standalone platform:
- It owns no identity data. Directors, instructors, students, courses, sections, schedules, and
  rosters all come from a university **SIS**.
- For this project that SIS is a **mock SIS** we also build, on a different stack.
- The two systems talk only over HTTP.

A human confirms every consequential action. The AI proposes and the instructor decides.

## 2. Current Repository State (Phase 0 investigation, 2026-09-17)

| Area | State |
|---|---|
| `SIS/backend_sis/`, `SIS/frontend_sis/`, `SIS/docs/` | Only `.gitkeep`. Nothing is built. |
| `marsad/backend/`, `marsad/frontend/` | Only `.gitkeep`. There is also an untracked copy of the design reference at `frontend/docs/`. |
| `marsad/docs/architecture/` | `system-architecture.png`, the team's original design diagram (offline training → a separate AI worker → FastAPI/WebSocket → Postgres + pgvector, Twilio/SMTP). `system_architecture.md` only embeds that image. |
| `marsad/ML/senior.ipynb` | Colab notebook. Cell 0: v1 ArcFace fine-tune. Cells 1–2: LFW download and evaluation. Cell 3: the hardened v2 pipeline (per-identity validation split, best checkpoint chosen by validation loss, ArcFace s=32 with margin 0→0.35 warmup, AdamW with separate learning rates, webcam-style augmentation, EER). |
| `marsad/ML/finetuned_facenet_arcface_final.pth` | 112 MB. A **bare `InceptionResnetV1(classify=False)` `state_dict`** that still contains the VGGFace2 `logits.*` keys. It is **gitignored** (`*.pth`), so fresh clones must get it separately. |
| Recorded v2 metrics (from the notebook) | LFW 10-fold **87.90% ± 1.67%**, **EER 12.32% at cosine 0.218**. FAR/FRR at 0.30: 4.93% / 22.93%. **The evaluation used no face detection or alignment**: 250×250 LFW images were resized straight to 160×160. |
| Git history | The proposal PDF and its generator script (`test.py`) and the v1 training/eval scripts were committed earlier and are deleted, uncommitted, in the working tree. The proposal adds context: in-person exams use classroom-installed cameras, the MVP is single-camera, and multi-camera identity fusion is out of scope. |
| Local tooling | Python 3.13.7 (`py` launcher), Node 22.13, npm 10.9, Docker 29 with Compose (Desktop installed, not running at investigation time), local PostgreSQL 17 on :5432 **without pgvector**, and an old 2 GB Quadro GPU, so inference is CPU-only. |

**Path decision.** The spec says `SIS/backend`, `SIS/frontend`, and `mrsad/`. The repository has
`SIS/backend_sis`, `SIS/frontend_sis`, and `marsad/`, and **we use the names on disk.**

## 3. Product Decisions Confirmed by the Team (Phase 0)

| # | Question | Decision |
|---|---|---|
| D1 | Camera setup for exam proctoring | **Shared room cameras.** Each recognized student gets a tracked seat zone, and the three checks run per zone. This matches the proposal's classroom-installed cameras. |
| D2 | How frames reach the backend | **Browser webcam → WebSocket.** Camera pages call `getUserMedia` and stream JPEG frames to the backend, where inference runs in a separate process pool. |
| D3 | When regular-class absences become final | **After the instructor clicks Finalize.** AI results are a draft until then. Exams keep the spec's behavior: absences are final and notified when the grace window closes. |

## 4. Architecture Overview

```mermaid
flowchart LR
  subgraph SIS["Mock SIS (Node)"]
    SISFE["SIS Admin UI<br/>React :5173<br/>+ hosted login page"]
    SISAPI["SIS API<br/>Express + Prisma :4000"]
    SISDB[("SIS DB<br/>postgres:17 :5433")]
    SISFE --> SISAPI --> SISDB
  end

  subgraph MRSAD["Mrsad (Python)"]
    FE["Mrsad Dashboard<br/>React :5174"]
    API["FastAPI :8000<br/>REST + /ws/events + /ws/camera"]
    POOL["Inference process pool<br/>mrsad_ml: MTCNN, embedder, YOLO"]
    TICK["Background ticker<br/>(asyncio, in lifespan)"]
    DB[("Mrsad DB<br/>pgvector/pg17 :5434")]
    FE -- "REST + WebSocket" --> API
    API <--> POOL
    TICK --> DB
    API --> DB
  end

  API -- "sis_client.py only<br/>reads + 1 write (drop)" --> SISAPI
  FE -. "Login with SIS redirect" .-> SISFE
  API --> SMTP["SMTP"]
  API --> TW["Twilio WhatsApp"]
```

**Services and ports**

| Service | Stack | Port |
|---|---|---|
| SIS API | Node 22, Express (ESM), Prisma, jsonwebtoken RS256, bcrypt, zod | 4000 |
| SIS UI | React + Vite (plain) | 5173 |
| SIS DB | `postgres:17` (`SIS/docker-compose.yml`) | 5433 |
| Mrsad API | Python 3.13, FastAPI, async SQLAlchemy 2 + asyncpg, Alembic, pgvector, PyJWT, bcrypt | 8000 |
| Mrsad UI | React + Vite, React Router, TanStack Query, CSS Modules + design tokens | 5174 |
| Mrsad DB | `pgvector/pgvector:pg17` (`marsad/docker-compose.yml`) | 5434 |
| Mailpit (dev only) | A real local SMTP server that captures mail. Opt-in only; `.env.example` leaves SMTP empty. It is **added to `marsad/docker-compose.yml` in Phase 7**, when it is first used and its image tag can be verified. | 1025 / 8025 |

**Major components in Mrsad**

| Component | Location | Responsibility |
|---|---|---|
| `core/sis_client.py` | backend | The only SIS integration: public key, roster reads, drop write |
| `core/auth.py` | backend | Verifies SIS JWTs, handles Platform Admin auth, provides RBAC dependencies |
| `core/database.py` | backend | Async engine and session |
| `models/` | backend | SQLAlchemy models, including `embedding.py` with the `Vector(512)` column |
| `services/sync_service.py` | backend | Upserts SIS data into the local reference tables |
| `services/scheduling_service.py` | backend | Detects the current session and builds today's dashboard (§4.11) |
| `services/attendance_service.py` | backend | Session lifecycle, marks, finalization, overrides |
| `services/exam_service.py` | backend | Exam lifecycle, grace window, pre-attendance, events |
| `services/absence_automation.py` | backend | The §4.6 state machine |
| `services/email_service.py`, `whatsapp_service.py` | backend | Real SMTP and Twilio sends, with every attempt logged |
| `services/reporting_service.py` | backend | Report queries (nothing is stored in a separate reports table) |
| `realtime/` | backend | In-process WebSocket hub (`/ws/events`) and camera ingestion (`/ws/camera`) |
| `workers/inference.py` | backend | Process pool that loads `mrsad_ml` models once per process |
| `workers/ticker.py` | backend | Time-based state changes, restart-safe |
| `recognition/` | ML | `face_detector.py` (MTCNN), `embedder.py` (checkpoint), `matcher.py` (pgvector) |
| `proctoring/` | ML | `object_detector.py` (YOLO), `presence_checker.py` |
| `attendance_logic.py`, `proctoring_logic.py`, `tracking.py` | ML | Pure, unit-tested decision logic |

## 5. Database Strategy

- **Two separate database containers and no shared database.** Each has its own `_test` database
  for automated tests.
- **Access is through the ORM only.** Schema changes go through Prisma migrations in the SIS and
  Alembic migrations in Mrsad.
- **IDs:** UUID primary keys in both systems. Mrsad keeps the SIS identifiers (`sis_*_id`) as
  unique, indexed columns.
- **Timestamps:** stored as UTC `timestamptz`. Local times such as schedule times use `time`
  and are read in the university's IANA timezone.

### 5.1 SIS schema (spec §3.3)
- `universities(id, name, logo_url, created_at)`
- `semesters(id, university_id, name, start_date, end_date)`
- `users(id, university_id, email UNIQUE, password_hash, role, phone NULL)` (**`phone` is
  added**; see §16 D-SIS-1)
- `students(id, user_id UNIQUE, name, student_number, status)`
- `instructors(id, user_id UNIQUE, name)`
- `directors(id, user_id UNIQUE, name, department)`
- `courses(id, university_id, course_code, course_name)`, unique on `(university_id, course_code)`
- `course_sections(id, course_id, semester_id, section_name, instructor_id, room)`
- `section_schedule(id, section_id, day_of_week, start_time, end_time)`
- `section_enrollments(id, student_id, section_id, enrolled_at, status enrolled|dropped)`, unique
  on `(student_id, section_id)`

### 5.2 Mrsad schema (spec §4.9 plus the additions the workflows need)
**Synced from the SIS:**

| Table | Notes |
|---|---|
| `universities` | **Added.** The tenant: `sis_university_id` UNIQUE, cached `name`, `timezone` (IANA), `is_active`, `last_synced_at`. **The logo is never stored**; it is fetched live. |
| `semesters` | **Added.** `sis_semester_id`, `university_id`, name, start and end dates |
| `students` | `sis_student_id`, `sis_user_id`, `university_id`, name, student_number, email, phone, status |
| `instructors` | **Added.** `sis_instructor_id`, `sis_user_id`, `university_id`, name, email, phone |
| `courses` | `sis_course_id`, `university_id`, code, name |
| `course_sections` | `sis_section_id`, course_id, semester_id, instructor_id, section_name, room |
| `section_schedule` | section_id, day_of_week, start_time, end_time |
| `instructor_assignments` | instructor_id, section_id |
| `section_enrollments` | **Added.** section_id, student_id, status, `dropped_at`. This is the local reference data a drop updates. |

**Owned entirely by Mrsad:**

| Table | Notes |
|---|---|
| `platform_admins` | id, email, password_hash. The one local-account exception. |
| `adhoc_attendance_sessions` | section_id, instructor_id, date, start_time, end_time |
| `face_embeddings` | student_id, `embedding Vector(512)`, **`model_version`** (checkpoint SHA-256), created_at |
| `attendance_sessions` | course_id, `section_ids[]`, instructor_id, source (`schedule` or `adhoc`), start_time, end_time, **status** (`active` → `ended` → `finalized`), ended_at, finalized_at, finalized_by |
| `attendance` | session_id, student_id, section_id, timestamp, status (`present` or `absent`), confidence, `marked_by` (`ai` or `instructor:<id>`), **`review_status`** (`unreviewed`, `confirmed`, or `overridden`). Unique on `(session_id, student_id)`. |
| `exam_sessions` | `course_section_ids[]`, created_by, start_time, **scheduled_end**, **grace_minutes** (default 15), **status** (`pre_attendance` → `monitoring` → `ended`), pre_attendance_closed_at, ended_at |
| `exam_pre_attendance` | exam_session_id, student_id, course_id, section_id, status, first_detected_at, confidence, notified_at |
| `proctoring_events` | exam_session_id, student_id **NULL** (for events with no assigned student), camera_id, event_type, confidence, timestamp, **ended_at**, review_status (`unreviewed`, `confirmed`, `dismissed`), reviewed_by, reviewed_at, details JSONB |
| `camera_tokens` | **Added.** exam_session_id, short code hash, label, expires_at, revoked_at. Used to pair extra room cameras. |
| `absence_automation_config` | course_id UNIQUE, warning_threshold, drop_threshold, re_ask_interval (default 1), updated_by |
| `absence_automation_state` | **Added.** (student_id, course_id, semester_id) UNIQUE, section_id, warning_sent_at, count_at_last_no, dropped_at |
| `drop_decision_prompts` | **Added.** student_id, course_id, section_id, semester_id, absence_count, status (`pending`, `yes`, `no`, `sis_failed`), last_error, created_at, decided_by, decided_at, reason |
| `notifications_log` | recipient_id, recipient_type, channel, type, sent_at, related_course_id, plus the added **status** (`sent` or `failed`), **error**, **recipient_address**, **dedupe_key UNIQUE** |
| `manual_override_log` | performed_by, action_type, target_record_id, reason, timestamp, details JSONB |

**As built in Phase 3** (migration `ac018e9d954b`; the complete list is in ARCHITECTURE.md §3):
- **All 23 tables above exist.** Plus these details:
  - `sis_*_id` columns are opaque `String(64)`, unique per university (D-DB-6).
  - Enums are VARCHAR + CHECK (D-DB-7).
  - `universities` has `last_sync_attempt_at`, `last_synced_at`, `last_sync_status`,
    `last_sync_error`; `name` is nullable until the first sync.
  - `section_schedule.sis_schedule_id`.
  - `section_enrollments.first_synced_at`.
  - `attendance_sessions.university_id`, `session_date`, `started_by`.
  - `exam_pre_attendance.status` also allows `pending`; `notifications_log.status` also allows
    `pending`.
  - Actor columns hold SIS user ids.
- **CHECK constraints encode the human-in-the-loop invariants:** an AI attendance mark must have
  a confidence, and a reviewed proctoring event must record its reviewer.
- **A partial unique index** allows only one open drop prompt per student + course + semester.

**Rules:**
- **Absence counts are derived, not stored:** count the final `attendance` rows with status
  absent, plus the final `exam_pre_attendance` rows with status absent, for the student within
  the course's sections in that semester.
- **The vector extension** is created in the first Alembic migration. That is DDL in a migration,
  not application code.
- **Vector search** goes through the ORM (`Vector.cosine_distance()`) and filters by roster and
  `model_version`. The rosters are small, so an exact search is enough. An HNSW index
  (`vector_cosine_ops`) is created for scale.

## 6. Authentication & Authorization Strategy

### 6.1 SIS token issuance (spec §3.4)
- **`POST /auth/login`**
  - Body: `{ email, password, redirect_uri? }`.
  - Checks the password with bcrypt, then signs the JWT.
  - Returns `{ token, user: { id, role, university_id } }`, or 401.
- **JWT claims:**
  - `sub` and `user_id`, `role`, `university_id`
  - `iss=mrsad-mock-sis`, `aud=["mock-sis","mrsad"]`. The SIS admin UI uses the same token on
    the SIS API. Mrsad verifies `aud=mrsad`.
  - `iat`, and `exp` 8 hours later
  - Signed **RS256**, 2048-bit key.
- **`GET /auth/public-key`** returns `{ publicKey }` as PEM.
- **Keys** live in `SIS/backend_sis/keys/`, are gitignored, and are created with
  `npm run keys:generate`.

### 6.2 "Login with SIS" redirect flow (spec §4.1.2: Mrsad never sees the password)
```mermaid
sequenceDiagram
  participant U as Browser
  participant M as Mrsad UI
  participant SF as SIS UI (hosted login)
  participant SA as SIS API
  participant MA as Mrsad API
  U->>M: click "Login with SIS"
  M->>M: create state nonce (sessionStorage)
  M->>SF: redirect /login?redirect_uri=MRSAD/auth/callback&state=…
  U->>SF: email + password
  SF->>SA: POST /auth/login {email, password, redirect_uri}
  SA->>SA: check redirect_uri against ALLOWED_REDIRECT_URIS
  SA-->>SF: {token, user}
  SF->>M: redirect MRSAD/auth/callback#token=…&state=…
  M->>M: check state, strip fragment, keep token in memory + sessionStorage
  M->>MA: GET /api/me (Authorization: Bearer token)
  MA->>MA: verify RS256/iss/aud/exp, check tenant active, resolve profile
  MA-->>M: {role, name, university, profile}
```

**Why a fragment and an allowlist:**
- The URL fragment is never sent to any server, so the token stays out of access logs.
- The allowlist stops the token being sent to an attacker-controlled site.

**SIS side, as built in Phase 2** (`SIS/frontend_sis`; details in `SIS/CLAUDE.md`):
- **Refuses malformed links** without showing the form: a `redirect_uri` that isn't http(s),
  contains a fragment or credentials, or a `state` that is missing or longer than 512
  characters.
- **Always asks for credentials** and sends `redirect_uri` verbatim; the API enforces the
  allowlist.
- **Returns with `location.replace(redirect_uri + "#token=…&state=…")`**, which keeps the login
  page out of history and stores no SIS session.
- **The page can't be framed:** `X-Frame-Options: DENY`, `frame-ancestors 'none'`, and
  `Referrer-Policy: no-referrer`.
- **Verified cross-system:** a token obtained through the real browser flow was accepted by the
  real Mrsad API on `/api/me`.

**Trade-off:** keeping the token in sessionStorage exposes it to XSS. We accept that for this
project. The mitigations are a strict CSP in production, no third-party scripts, and the 8-hour
expiry.

### 6.3 Mrsad verification (`core/auth.py`)
1. `sis_client.get_public_key()` fetches and caches the key. If a signature fails, it refetches
   **once**, rate-limited, to handle key rotation.
2. Decode with `algorithms=["RS256"]` only, and require `iss`, `aud`, and `exp`.
3. The token's `university_id` must be an onboarded tenant with `is_active=true`. Otherwise
   return 403, "University not onboarded".
4. Resolve the profile by `sis_user_id` and role. If it isn't found, run a lazy sync for that
   university once, then retry. If it is still missing, return 403.
5. **RBAC:**
   - **Director:** anything within their `university_id`.
   - **Instructor:** only sections in `instructor_assignments`.
   - **Student:** only their own records.

### 6.4 Platform Admin (spec §4.2)
- **Account:** a row in `platform_admins` with a `bcrypt` hash. We use `bcrypt` directly because
  passlib is unmaintained and breaks with bcrypt ≥ 4.1.
- **Login:** `POST /api/admin/auth/login` returns a Mrsad-issued HS256 JWT with `iss=mrsad`,
  `scope=platform_admin`, and `exp` = 8 hours. The secret comes from `ADMIN_JWT_SECRET`. The
  endpoint has a simple in-memory rate limit.
- **Token separation:** `require_platform_admin` accepts only admin tokens, and
  `require_university_user` accepts only SIS tokens. **Neither route type accepts the other token.**
- **Bootstrap:** `python -m app.cli create-platform-admin --email …` prompts for the password.
  No default credentials exist anywhere.

### 6.5 Service-to-service
- **Every Mrsad → SIS request** carries `X-Service-Key`, set from `SIS_SERVICE_KEY` in both
  services. SIS read endpoints accept either the service key or a user JWT scoped to that user's
  university.
- **`DELETE /sections/:id/roster/:studentId`:** Mrsad always sends the service key **and**
  forwards the acting user's SIS JWT as `Authorization`. The SIS then checks independently:
  - The user must be the **instructor assigned to that section, together with the service
    key**, or a **director of that university**. A director is also accepted without the key,
    so the SIS admin UI can drop students directly.
  - The service key alone returns 401. Instructors can't write to the SIS directly.
  - Result: defense in depth for the only write.

## 7. API Strategy

### 7.1 SIS API (spec §3.5, plus the CRUD the admin UI needs)
**Public or Mrsad-facing** (built in Phase 1; the exact contract is in `SIS/CLAUDE.md`):
- `POST /auth/login`, `GET /auth/public-key`, `GET /auth/me`, `GET /health`, `GET /static/*`
  (served logos)
- `GET /universities/:id`, `/universities/:id/students`, `/universities/:id/instructors`,
  `/universities/:id/courses`
- `GET /courses/:id/sections`, `/sections/:id/schedule`, `/instructors/:id/assigned-sections`,
  `/semesters?university_id=`
- `GET /sections/:id/roster` returns a JSON array of enrolled `student_id`s (spec wording).
  `GET /sections/:id/enrollments` returns every record, including drops, for sync.
- `DELETE /sections/:id/roster/:studentId`

The roster and list responses include the fields Mrsad syncs: `user_id`, `email`, `phone`, and
status.

**Director-only CRUD** (used by the SIS admin UI):
- `POST /semesters`, `PATCH /semesters/:id`
- `POST /universities/:id/{students,instructors,courses}` (students and instructors also get a
  login user)
- `GET`/`PATCH /students/:id`, `GET`/`PATCH /instructors/:id`
- `GET`/`PATCH`/`DELETE /courses/:id` (DELETE returns 409 while sections exist)
- `POST /courses/:id/sections`
- `GET`/`PATCH`/`DELETE /sections/:id` (DELETE returns 409 while enrollment history exists)
- `POST /sections/:id/schedule`, `DELETE /sections/:id/schedule/:scheduleId`
- `POST /sections/:id/roster` (enroll, or re-enroll; idempotent)
- `PATCH /universities/:id` (name, logo_url)
- Students are deactivated (`status`), never deleted.

**Errors** use the shape `{ error: { code, message } }`, and zod validates every request body.

### 7.2 Mrsad REST API (prefix `/api`)
| Area | Routes (planned) | Who |
|---|---|---|
| Identity | `GET /me`, `GET /branding` (name + `logo_url` via `sis_client`, short TTL cache), `GET /sections[?semester_id=]` (sections visible to the caller; added in Phase 3) | SIS users |
| Admin | `POST /admin/auth/login`; `GET/POST/PATCH /admin/universities` (onboard, timezone, activate); `POST /admin/universities/:id/sync` | Platform Admin |
| Sync | `POST /sync` (sync my university now) | Director |
| Scheduling (built in Phase 4) | `GET /dashboard/today` (today only, unfinished only; any university role); `GET /attendance/current` (the one session happening now, or nothing; instructor/director); `GET/POST/DELETE /adhoc-sessions` (create is instructor/director, scoped to sections they can see) | Instructor, Director; students see `/dashboard/today` for their enrolled sections |
| Enrollment (built in Phase 5) | `GET /students` (the director's university, with each student's enrollment state); `POST /students/:id/face-enrollment` (multipart photos, held in memory, never written); `POST /students/:id/face-enrollment/verify` (one capture, matched against the whole university); `DELETE /students/:id/face-enrollment` | Director |
| Attendance (built in Phase 6) | `POST /attendance/sessions` (start the detected session, idempotent); `GET /attendance/sessions/:id` (live state: roster, records, suggestions, not-yet-seen); `POST /attendance/sessions/:id/end`; `GET /attendance/pending-finalization`; `POST /attendance/sessions/:id/finalize`; `PATCH /attendance/sessions/:id/records/:studentId` (override, logged); `POST /attendance/sessions/:id/records/:studentId/confirm`; `POST /attendance/sessions/:id/suggestions/:studentId` `{decision: confirm\|reject}` | Instructor, Director |
| Automation (built in Phase 7) | `GET /courses/:id/automation-config` (any role) and `PUT` (director only); `GET /drop-prompts` (open ones, including `sis_failed`); `POST /drop-prompts/:id/decision` `{decision: yes\|no, reason?}`; `GET /notifications` (the log, failures included); `GET /notifications/channels` (what is configured) | Instructor, Director |
| Exams | `POST /exams` (scope: section ids, duration, grace); `GET /exams/:id`; `POST /exams/:id/end`; `POST /exams/:id/camera-codes`; `PATCH /exams/:id/events/:eventId` `{review_status}` | Instructor, Director |
| Reports | `GET /reports/exams/:id`; `GET /reports/daily?course_id&date`; `GET /reports/semester?course_id&semester_id`; `GET /reports/history?semester_id&course_id` | Instructor, Director; Student (own records only via `GET /me/records`) |
| Notifications | `GET /notifications?course_id` (the log, including failures) | Instructor, Director |
| Health | `GET /health`. Phase 3 reports the database and SIS reachability; the ML-loaded and SMTP/Twilio-configured flags are added in the phases that build them | Public (no secrets) |

### 7.3 WebSockets
**`/ws/events`** (instructors and directors):
- The first message is `{type:"auth", token}`.
- The server pushes:
  - `attendance.marked`, `attendance.suggestion`, `attendance.session_state`
  - `exam.pre_attendance`, `exam.state`, `proctoring.event` (created or updated)
  - `drop_prompt.created`, `notification.failed`
- Messages go only to users allowed to see the section.

**`/ws/camera`** (camera pages):
- The first message is `{type:"auth", token}` with a user JWT, or `{type:"camera_code", code}`
  for a paired exam camera.
- Then `{type:"bind", session_kind: attendance|exam, session_id, camera_label}`.
- Each frame is a binary message: 4-byte header length + JSON `{seq, captured_at, w, h}` + JPEG
  bytes.
- The server replies `{type:"ack", seq, processed: bool, faces: n}`. The client sends the next
  frame only after the ack.
- The server keeps at most one frame in flight per camera, plus the latest pending frame. Older
  pending frames are replaced.

## 8. Inter-Service Communication

| From → To | Channel | Purpose |
|---|---|---|
| Mrsad UI → SIS UI | Browser redirect | Hosted login |
| Mrsad API → SIS API | HTTPS via `sis_client.py` (httpx async, timeouts, clear errors) | Public key, roster/schedule/semester reads, the one drop write |
| Mrsad UI ↔ Mrsad API | REST + WebSocket | Everything else |
| Mrsad API ↔ inference pool | `ProcessPoolExecutor` (spawn) | Frame bytes in; detections and embeddings out |
| Mrsad API → SMTP / Twilio | Network | Pushed notices |

**Sync triggers:**
- tenant onboarding;
- a periodic ticker (`SIS_SYNC_INTERVAL_MINUTES`, default 15);
- the director's "Sync now";
- a lazy sync when an unknown user logs in.

**How sync works** (built in Phase 3, `services/sync_service.py`):
- It uses **only spec §3.5 endpoints** (D-SYNC-1).
- **Two stages:**
  1. It fetches a **complete snapshot** first, with bounded concurrency and no database writes.
  2. It applies the snapshot in **one transaction**, holding a row lock on the university
     (D-SYNC-2).
- **Any failure** (SIS unreachable, SIS error, contract mismatch) rolls back everything. Only the
  failure is recorded on the university row.
- **Upserts** are keyed by `sis_*_id`.
- **Enrollments:** a local enrollment missing from the SIS roster is marked `dropped`; one that
  reappears is re-enrolled.
- **Schedules and instructor assignments** mirror the SIS exactly, because they are current
  configuration, not history.
- **Nothing with history is ever hard-deleted.**
- **Concurrent syncs** of one university are coalesced by an in-process lock.

## 9. Core Workflows (Data Flow)

### 9.1 Biometric enrollment (spec §4.3)
1. The director selects a synced student and captures three to five photos in the browser.
2. The photos go as a multipart POST and are **held only in memory**.
3. The inference pool checks each photo:
   - MTCNN must find **exactly one** face per photo, above a minimum size and detection
     probability;
   - the embedder turns it into a 512-dimension vector;
   - the photos must be consistent with each other (pairwise similarity ≥ `ENROLL_CONSISTENCY`),
     which rejects a batch that mixes people.
4. The embeddings are stored with `model_version`. The image bytes are discarded and never
   written to disk, the database, or logs.

### 9.2 Live attendance (spec §4.4 and §4.11; decisions D2 and D3)
1. The instructor opens Attendance. `GET /attendance/current` runs `scheduling_service` for "now"
   in the tenant timezone.
   - If exactly one match is found, the page shows that session (combined if several of the
     instructor's sections of the same course overlap).
   - If there is no match, the page shows nothing.
2. **Start** creates the `attendance_session` (status `active`). The page opens its camera and
   `/ws/camera`.
3. For each frame, the pool runs MTCNN on all faces and embeds them as one batch. `matcher.py`
   runs a pgvector cosine search limited to the session's roster students and the current
   `model_version`, and returns the top two.
4. `attendance_logic.py` decides:
   - **Accept:** score ≥ `MATCH_ACCEPT`, and (top − second) ≥ `MATCH_MARGIN`. The student needs
     **K accepts within T seconds**.
     - When that is met, insert `attendance(present, confidence, marked_by=ai,
       review_status=unreviewed)` under the student's **own section**.
     - Then push `attendance.marked`.
     - A student already marked is ignored.
   - **Suggest:** `MATCH_REVIEW` ≤ score < `MATCH_ACCEPT`. Push `attendance.suggestion`. The
     instructor confirms or rejects, and nothing is marked automatically.
5. **The session ends** when the instructor clicks End or the ticker sees `end_time` pass. Its
   status becomes `ended`, and it leaves the dashboard immediately.
6. **Review and Finalize (D3):**
   - The instructor sees who is present (with confidence) and who is absent (roster students
     without a present mark). They can override any record, and each override is logged.
   - **Finalize** writes the absent rows and sets status to `finalized`.
   - Then the absence automation runs for each final absence (§9.4).
   - Unfinalized sessions stay listed on the Attendance page.

### 9.3 Exam proctoring with room cameras (spec §4.5; decision D1)
1. **Start Exam:** the instructor chooses the scope (one section, every section of a course, or
   several courses), the duration, and the grace period (default 15 minutes). The session's
   status becomes `pre_attendance`.
   - The instructor's page acts as the first camera.
   - Extra room cameras pair using a short exam code (`camera_tokens`).
2. **Pre-attendance:** the same recognition pipeline runs against the combined roster, and the
   first recognition sets `first_detected_at` and `confidence`.
   - While this runs, `tracking.py` ties each recognized face to the person box that contains
     it. That box becomes the student's **seat zone**, smoothed over time and re-confirmed by
     later recognitions.
3. **Grace window closes** (the ticker): recognized students become present and everyone else
   absent. The status becomes `monitoring`.
   - **Each absent student** receives exactly one notice (`dedupe_key`), by email and WhatsApp,
     to two recipients: the student, and **the instructor of that student's own section**. It is
     logged as `exam_absence`.
   - Each absence then passes through the absence automation (§9.4), because exam absences count
     toward the totals.
4. **Monitoring:** the pool also runs YOLO for persons and phones.
   - `proctoring_logic.py` checks each seat zone, and a check must hold for a configurable number
     of **seconds** before it counts:
     - **Face not visible:** the person box is present with no face inside. The default is a
       long duration, because students look down while writing.
     - **More than one person:** two or more person boxes sit inside the zone.
     - **Phone:** a phone box overlaps the zone.
   - One event is created per occurrence and updated until the condition clears.
   - There is a cooldown per (student, type), and duplicates are merged across cameras.
   - A detection that can't be tied to a seat zone is stored with `student_id=NULL` and the
     `camera_id`.
   - Each event is pushed live as `proctoring.event`.
5. **Review:** only the instructor sets `confirmed` or `dismissed`.
6. **End:** by hand or at `scheduled_end` (the ticker). The status becomes `ended`, and the
   post-exam report is available immediately.

### 9.4 Absence automation (spec §4.6)
The state machine is written exactly in the root `CLAUDE.md` §4. How it is built:
- It runs in the same database transaction that makes the absence final, and it locks the
  `absence_automation_state` row (`SELECT … FOR UPDATE` through the ORM).
- Notices are recorded as `notifications_log` rows with a `dedupe_key`. After the commit they
  are sent in the background, and each row's status is updated to `sent` or `failed`.
- **Drop prompt, Yes:**
  1. `sis_client.drop_enrollment(section, student, acting_user_token)`.
  2. On 200, one transaction: `section_enrollments.status=dropped`, `absence_automation_state.dropped_at`,
     prompt set to `yes`, and a `manual_override_log` row.
  3. On any failure, only the prompt changes: `status=sis_failed` with `last_error`. The API
     returns 502 with a clear message, and the instructor can retry.
- **Drop prompt, No:** the prompt is set to `no`, `count_at_last_no=count`, a reminder notice is
  sent to the student, and the decision is written to `manual_override_log`.

### 9.5 Notifications
**Message text:** the templates copy the spec's wording word for word.

**Email:** `aiosmtplib`, using the `SMTP_HOST`, `PORT`, `USER`, `PASSWORD`, `FROM`, and
`STARTTLS` settings.

**WhatsApp:**
- Uses the Twilio REST SDK, run in a thread, with `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, and
  `TWILIO_WHATSAPP_FROM`.
- Sends to `whatsapp:<E.164>`.

**Failures are always visible:**
- When a setting is missing, or the recipient has no email or phone, the attempt is logged as
  `failed` with the reason. Nothing is sent, and it is **never** logged as sent.
- The startup log warns about each channel that is not configured, and `/health` reports it.
- Failures are shown in the UI through `notification.failed` and the notifications log.

## 10. ML Integration Strategy (spec §4.8; inference only)

**Package:**
- `marsad/ML/pyproject.toml` publishes the package `mrsad_ml`, mapped to `marsad/ML/`.
- The backend installs it in editable mode.
- The notebook and the checkpoint stay where they are.

**The embedder (`recognition/embedder.py`):**
- Builds `InceptionResnetV1(pretrained=None, classify=False)`.
- Loads the checkpoint with `torch.load(path, map_location="cpu", weights_only=True)`.
- **Drops only the `logits.*` keys, then calls `load_state_dict(strict=True)`.**
  - The notebook's `strict=False` load could have hidden a mismatch.
  - Any unexpected or missing key is a fatal error.
- Runs with `eval()` and `torch.inference_mode()`, with the torch thread count configurable.
- Normalizes input as `(x/255 − 0.5) / 0.5`, exactly as in training (`Normalize(0.5, 0.5)`).
- `model_version` is the SHA-256 of the checkpoint file.

**Face detection (`recognition/face_detector.py`):**
- facenet-pytorch `MTCNN(image_size=160, keep_all=True, post_process=False)`. Its weights ship
  with the package, so it works offline.
- `margin` and `min_face_size` are settings calibrated in Phase 5.
- Detections that are too small or have low probability are rejected.

**Matching (`recognition/matcher.py`):**
- Runs one ORM query per face over the roster students' embeddings with the current
  `model_version`, ordered by cosine distance.
- The best score across a student's enrollment photos is that student's score.
- The top two students are returned.

**Thresholds:**
- `MATCH_ACCEPT`, `MATCH_REVIEW`, `MATCH_MARGIN`, `CONFIRM_K`, and `CONFIRM_WINDOW_S` are all
  settings.
- Their starting values come from the Phase 5 aligned evaluation and are recorded in
  `docs/ML_EVALUATION.md`.
- The notebook's EER threshold of 0.218 was measured **without alignment**, so we don't reuse it
  as is.

**Proctoring (`proctoring/object_detector.py`):**
- Ultralytics `YOLO(YOLO_WEIGHTS)`, default `yolo11n.pt`, keeping only COCO class 0 (person) and
  67 (cell phone).
- Confidence thresholds are settings.
- The weights file is downloaded once. If it is missing and there is no network, startup fails
  with a clear error.
- The licence is AGPL-3.0. That is acceptable for this academic project, and the decision is
  recorded.

**Face presence (`proctoring/presence_checker.py`):** reuses the MTCNN detections from the same
frame, with no second detector.

**Pure logic (unit-tested with synthetic detection sequences, no model needed):**
- `attendance_logic.py`, `proctoring_logic.py`, `tracking.py`.

**Serving:**
- `workers/inference.py` runs a `ProcessPoolExecutor(max_workers=INFERENCE_WORKERS)` with the
  spawn start method, and an initializer loads the models once per process.
- Inference is stateless. All tracking and decision state lives in the API process, per camera
  or session.
- If a model isn't available, the ML endpoints return 503 with the reason, and `/health` shows
  it.

**Dependencies:**
- torch and torchvision as CPU wheels (from the PyTorch index, set in the requirements file).
- `facenet-pytorch` is installed with `pip install --no-deps -r requirements-nodeps.txt`. Its
  pinned dependencies (torch<2.3, numpy<2) can't install on Python 3.13.
  - The notebook used the same workaround.
  - The checkpoint was produced on Colab with Python 3.13 and a modern torch, so this combination
    is known to work.

**Evaluation (Phase 5, inference only):**
- `ML/evaluation/evaluate_lfw_aligned.py` downloads LFW through scikit-learn's fetcher (no
  credentials).
- It runs MTCNN alignment, then computes 10-fold accuracy, EER, and FAR/FRR for **the fine-tuned
  checkpoint and stock VGGFace2**.
- It also scans the MTCNN margin setting.
- Results go to `docs/ML_EVALUATION.md`. **If the fine-tuned checkpoint scores lower, that goes to
  the team as a decision.** Spec §4.8 says to keep the better checkpoint, and switching is only a
  config change.
- **Done in Phase 5, and it did score lower** (92.18% vs 96.93%; 53% vs 93% TAR at FAR = 0.1%).
  The decision is open with the team as D-ML-7; nothing was switched.

## 11. Frontend Structure

### 11.1 Mrsad (`marsad/frontend`) — shell and scheduling built in Phase 4
```
src/
  main.jsx, App.jsx, router.jsx
  api/            client.js (fetch wrapper with bearer token, typed errors), ws.js (events + camera)
  hooks/          useAuth.js (reads role/university from /api/me, which uses the verified token), useTheme.js, useCamera.js
  components/     Header.jsx, Footer.jsx, UserMenu.jsx, Card.jsx, StatusPill.jsx, SectionLabel.jsx, ...
  pages/          Home.jsx (2 buttons), AuthCallback.jsx, AdminLogin.jsx, admin/Universities.jsx,
                  Dashboard.jsx, Attendance.jsx, AttendanceReview.jsx, Proctoring.jsx, ExamLive.jsx,
                  CameraStation.jsx (paired exam camera), Reports/*.jsx, Enrollment.jsx,
                  CourseSettings.jsx, Help.jsx
  styles/         tokens.css (light/dark variables), global.css
```
**State:**
- TanStack Query holds server data.
- React context holds auth and theme.
- WebSocket events update the query cache.

**Header:**
- the logo from `/api/branding`, never a hardcoded image;
- five nav items: Dashboard, Attendance, Proctoring, Reports, Help;
- a user menu with an initials avatar, a light/dark toggle, and sign out.

**Footer:** on every page.

**Style tokens** (from the reference image):
- Off-white background (~`#F8F7F4`), white cards with a thin warm-grey border, ~16 px radius.
- Small uppercase labels with letter-spacing, and green status pills on a pale green background.
  The reference's teal accent was replaced, at the team's request, by black on the light theme and
  white on the dark one.
- A large greeting, "Good morning, {name}."
- The Jost font, self-hosted with `@fontsource/jost`.
- **Where the image and the spec disagree, the spec wins.** An empty dashboard is truly empty.

**Roles:**
- **Platform Admin:** a separate, smaller admin console.
- **SIS users:** the same five nav items, with content scoped by role.
- **Students:** Dashboard, Attendance, Proctoring, and Reports show only their own records.

**Built in Phase 4** (React 19 + Vite 8 + `react-router` 7 + TanStack Query):
- `Home` (the two logins), `AuthCallback` (state check, fragment stripped), `AdminLogin` and
  `admin/AdminConsole` (onboard, sync, activate/deactivate), `Shell` (header + footer),
  `Dashboard`, `Attendance` (auto-detected session and extra sessions), `Help`, and honest
  placeholders for `Proctoring` and `Reports`.
- `auth/sisLogin.js` holds Mrsad's half of the §6.2 handshake; `hooks/useTheme.js` the
  light/dark preference; `styles/tokens.css` the design tokens.
- **Deferred to their own phases:** `api/ws.js`, `useCamera`, `AttendanceReview`,
  `ExamLive`, `CameraStation`, `Enrollment`, `CourseSettings`, and the report pages.
- **Pages that are not built yet say so** and name the phase, rather than rendering an empty
  screen that looks broken.

### 11.2 SIS (`SIS/frontend_sis`) — built in Phase 2
- **Stack:** plain React 19 + Vite 8 + `react-router` 7, with plain `fetch`
  (`src/api/client.js`).
- **Pages:**
  - `Login.jsx`: the director console sign-in, and the hosted login for Mrsad (handles
    `redirect_uri` and `state`; §6.2).
  - `Universities.jsx`: the director's own university (name and logo URL) **plus semesters**.
    Sections need a semester, and §11.2 has no separate semester page.
  - `Students.jsx`: create, edit, deactivate, reset password.
  - `Instructors.jsx`: create, edit, and view assigned sections.
  - `Courses.jsx`: create, edit, delete (a 409 while sections exist is shown to the user).
  - `Sections.jsx`: choose a course and semester; create, edit, delete sections (instructor,
    room); the **weekly schedule** (add and remove slots); the **roster** (enroll, drop with
    confirmation, re-enroll). The selection is kept in the URL.
- **Access:** the console is for directors only. `RequireDirector` checks `/auth/me`, and a
  401 signs the user out.
- **Design:** simple tables and forms. None of Mrsad's design language is used.
- **API changes:** none were needed. The Phase 1 director CRUD API covered everything.

## 12. Phases & Dependencies

```mermaid
flowchart LR
  P0[0 Docs] --> P1[1 Infra + SIS backend]
  P1 --> P2[2 SIS frontend]
  P1 --> P3[3 Mrsad backend foundation]
  P2 --> P4[4 Mrsad frontend shell + scheduling]
  P3 --> P4
  P3 --> P5[5 ML serving + enrollment]
  P4 --> P5
  P5 --> P6[6 Live attendance]
  P6 --> P7[7 Absence automation + notifications]
  P6 --> P8[8 Exam proctoring]
  P7 --> P8
  P8 --> P9[9 Reporting]
  P9 --> P10[10 Hardening]
```

| # | Scope | Exit criteria (plus the §13 definition of done) |
|---|---|---|
| 0 | These docs and the three `CLAUDE.md` files | Docs committed |
| 1 | Both compose files; SIS Prisma schema, migrations, and seed; key generation; auth routes with redirect allowlist; §3.5 read API; the idempotent DELETE roster endpoint; director CRUD API; service-key and JWT middleware; Vitest + supertest; ESLint | Scripted flow: log in → verify the JWT with the public key → read the roster → drop → the SIS DB row shows `dropped` |
| 2 | SIS admin UI including hosted login; Vitest + RTL; build | Manual pass: log in, create a course, section, schedule, and enrollment; the redirect login lands on an allowlisted URI |
| 3 | Mrsad app layout; settings; all models and migrations; `sis_client`; `auth` with RBAC; admin CLI and login; tenant onboarding; sync; `/me`; `/branding`; `/health`; pytest (real pgvector test DB), ruff, mypy | A real SIS token works on `/api/me`; sync copies the seed data; tokens are refused on the wrong route type; migrations apply cleanly on a fresh DB |
| 4 | Mrsad UI shell (tokens, themes, Home, callback, admin console, Header and Footer, Help skeleton); `scheduling_service` (frozen-clock tests); dashboard; ad-hoc sessions; Attendance auto-detect view; Vitest + RTL; ESLint; Playwright login test across both systems | Playwright: Login with SIS → dashboard shows the SIS-sourced logo and today's seeded session |
| 5 | `mrsad_ml` embedder, detector, matcher; model tests; aligned LFW evaluation → `ML_EVALUATION.md`; enrollment API and UI | Strict checkpoint load, 512-d unit vectors; recorded metrics; a real capture enrolls and a second capture matches |
| 6 | `/ws/camera` and the inference pool; confirmation logic; `/ws/events`; end, review, Finalize; overrides | Chromium fake-camera `.y4m` test (LFW identities, real model): the right students are marked present and Finalize writes absences. CPU throughput recorded |
| 7 | Automation config UI; state machine; email and WhatsApp; drop prompts; Yes/No paths; logs | Tests for every branch of the worked example; email checked through Mailpit; Twilio with no credentials logs `failed`; Yes with the SIS up drops in the SIS then Mrsad; Yes with the SIS down changes nothing locally |
| 8 | Exam start and scope; room-camera pre-attendance; grace-window close and notices; YOLO + tracker + zones; events and review; end; camera pairing | Fake-camera clips for phone and extra person produce events; absent notices go to the right section instructor in a combined exam |
| 9 | Four report types; student self-view; director scope | Reports match the records in the database; RBAC tests |
| 10 | Help content; Playwright e2e across both systems; security review; optional full-stack compose; final docs | All suites green; security checklist done |

Every phase ends with a **checkpoint**: verify, update PROGRESS.md and ARCHITECTURE.md, report,
then **stop**.

## 13. Testing Strategy

**Definition of done** (applies to every phase):
- Affected services start without errors.
- Migrations apply cleanly to a **fresh** database. The agent checks this by running
  `prisma migrate deploy` or `alembic upgrade head` against a **throwaway container**, never by
  wiping a team database. Prisma blocks `migrate reset` when an AI agent runs it, and the guard
  must not be bypassed.
- The phase's main workflow is verified end-to-end against **real** running services.
- Tests, linting, type checks, and the build pass.
- PROGRESS.md reflects the true state.

| Layer | Tooling | Notes |
|---|---|---|
| SIS API | Vitest + supertest, ESLint | Real Postgres `sis_test` database. `migrate deploy` runs once per run, tables are cleared through the ORM per file, and setup refuses any database not ending in `_test` |
| SIS UI | Vitest + RTL (jsdom), ESLint, `vite build`, Playwright (`e2e/`) | Component tests replace `fetch` with an in-memory API. The Playwright specs drive the real UI against a real SIS API: `hosted-login.spec.js` only reads (safe against the dev database); `admin-flow.spec.js` creates data and **skips unless `E2E_ALLOW_MUTATIONS=1`**, so it is run against a disposable, seeded Postgres container |
| Mrsad API | pytest + pytest-asyncio + httpx `AsyncClient`, ruff, mypy (strict) | Real pgvector `mrsad_test` database (`alembic upgrade head`, rows deleted before each test, refuses any database not ending in `_test`). **`tests/fake_sis.py`** is a respx double of the documented SIS contract, used for controlled scenarios: key rotation, outages, contract violations. **`tests/live`** (marker `sis_live`) runs against the **real** mock SIS and its seed data, and is skipped with the reason shown when the SIS is unreachable. A clock injected into services freezes time for scheduling and ticker tests |
| ML logic | pytest, synthetic detection sequences | Pure functions; no model needed |
| ML models | pytest marker `model` | Skipped with a visible reason when the checkpoint is absent. Checks: strict load, shape, unit norm, determinism |
| Mrsad UI | Vitest + RTL (jsdom), ESLint, `vite build`, Playwright (`e2e/`) | Component tests replace `fetch` with an in-memory API. Since Phase 10 the Playwright suite is `e2e/full-chain.spec.js`, the whole platform in ten serial steps against every real service, and `e2e/security.spec.js`, which is read-only (ARCHITECTURE.md §10.6). The chain writes to both systems, so it **skips unless `E2E_ALLOW_MUTATIONS=1`** and, for its SIS drop, `E2E_ALLOW_SIS_MUTATIONS=1`. It is run against disposable databases for both systems |
| End-to-end | Playwright (Chromium) | Covers both systems. For camera flows, Chromium runs with `--use-fake-device-for-media-stream --use-file-for-fake-video-capture=<y4m>`, built locally from LFW identities and never committed. **This is the real model on a synthetic camera feed**, not a fake result. Since Phase 10 there are two videos of one identity: its first photographs for enrollment by camera, and the rest for the classroom and exam cameras. The suite ran against the **production builds** served by the production nginx configs |

## 14. Local Development Strategy

- **Databases:**
  - `docker compose -f SIS/docker-compose.yml up -d` starts the SIS database on port 5433.
  - `docker compose -f marsad/docker-compose.yml up -d` starts the Mrsad database on port 5434,
    plus Mailpit under an opt-in `dev-mail` profile.
- **SIS** (the exact, verified commands are in `SIS/CLAUDE.md`):
  - `cd SIS/backend_sis && npm i && npm run keys:generate && npm run db:migrate && npm run db:seed && npm run dev`
  - `cd SIS/frontend_sis && npm i && npm run dev` (Phase 2)
- **Mrsad backend:** `py -3.13 -m venv .venv`, then install `requirements.txt`,
  `requirements-nodeps.txt` (with `--no-deps`), `requirements-dev.txt`, and `-e ../ML`. Then
  `alembic upgrade head`, `python -m app.cli create-platform-admin`, and
  `uvicorn app.main:app --reload --workers 1`.
- **Mrsad frontend:** `cd marsad/frontend && npm i && npm run dev` (port 5174).
- **Model weights:** since D-ML-7 Mrsad runs on stock VGGFace2, whose weights facenet-pytorch
  downloads once into torch's cache (`~/.cache/torch/checkpoints/`). YOLO's `yolo11n.pt` is
  resolved from the API's working directory (`marsad/backend/`). The fine-tuned checkpoint is
  only needed with `FACE_CHECKPOINT_SOURCE=finetuned` and `FACE_CHECKPOINT_PATH`. None of these
  files is in git.
- **Configuration:** every service has a `.env.example` listing each variable, marked required
  or optional. SMTP and Twilio are empty by default, so those sends **fail loudly**.
- **Commands:** the exact, verified commands go into the nested `CLAUDE.md` files as each phase
  lands.

## 15. Deployment Considerations

- **HTTPS is required** outside localhost:
  - `getUserMedia` needs a secure context;
  - the SIS redirect and tokens must not travel in plain text.
- **Backend worker count:** run Mrsad with a **single uvicorn worker**, since the WebSocket hub,
  the ticker, and camera tracking state live in memory. Scaling out means Redis pub/sub for
  events, a leader lock for the ticker, and sticky camera connections.
- **Inference hardware:** CPU. Throughput is measured in Phase 6 and Phase 8. Size
  `INFERENCE_WORKERS` to the available cores. Frames that fall behind are dropped (latest frame
  wins), so the system degrades gracefully.
- **Separate deployments:** each system has its own container image and database. Mrsad needs
  only `SIS_BASE_URL`, `SIS_FRONTEND_URL`, and `SIS_SERVICE_KEY` to reach the SIS.
- **Secrets:** the SIS private key, `ADMIN_JWT_SECRET`, the service key, and the SMTP and Twilio
  credentials come from the deployment's secret store. Never bake them into images.
- **Model weights:** the checkpoint and YOLO weights are mounted or downloaded at deploy time.
  They are not in git.
- **CORS:** allowlist origins, with Mrsad's API accepting only the Mrsad UI origin. Since
  Phase 10 both APIs refuse to start with anything but exact origins (D-SEC-3).
- **Static hosting (Phase 10):** serve each UI's `dist/` with its `deploy/nginx.conf`, which sends
  the anti-framing, no-referrer and nosniff headers and the SPA fallback (D-SEC-6). (Mrsad's moved to
  `frontend/nginx.conf` on 2026-10-26, FRONTEND_STRUCTURE_PLAN.md; the SIS's is unchanged.)
- **Reverse proxies:** the login and pairing limiters key on the client address, so uvicorn has
  to trust the proxy's `X-Forwarded-For` (`--forwarded-allow-ips`).
- **The full checklist** is in ARCHITECTURE.md §10.7.

## 16. Key Technical Decisions

| ID | Decision | Why |
|---|---|---|
| D1–D3 | See §3 | Confirmed by the team |
| D-PATH | Use the directory names on disk (`marsad/`, `SIS/backend_sis`, `SIS/frontend_sis`) | They already exist and the team created them |
| D-SIS-1 | Add `users.phone` to the SIS | Spec WhatsApp notices need a phone number, and contact data belongs in the SIS, not in Mrsad |
| D-SIS-2 | Prisma 7 with `prisma.config.js`, the `@prisma/adapter-pg` driver adapter, and the legacy `prisma-client-js` generator | Prisma 7 requires a driver adapter. The spec's SIS is plain JavaScript, and the new generator only emits TypeScript |
| D-SIS-3 | Snake_case Prisma field names that mirror the spec's columns | API JSON matches the spec contract with no mapping layer |
| D-SIS-4 | Drop endpoint accepts a director (with or without the service key) or the assigned instructor with the service key | Mrsad's path gets two independent checks, directors can still manage enrollments in the SIS UI, and instructors never write to the SIS directly |
| D-SIS-5 | Test database is migrated with `migrate deploy` and cleared through the ORM; there is no destructive reset | Safe to run repeatedly; also respects Prisma's guard against AI agents running resets |
| D-SIS-6 | Seed fixture uses the reserved `.example` email domain, no phone numbers, and a password from `SEED_PASSWORD` | No real person can be messaged, and no credentials are committed |
| D-AUTH-1 | Redirect login returns the token in the URL fragment, with an allowlisted `redirect_uri` and a `state` nonce | Mrsad never sees the password, the token stays out of server logs, and it prevents open-redirect token theft |
| D-AUTH-2 | Service key on all Mrsad→SIS calls, plus the acting user's JWT on the drop | Authenticates server-to-server calls, and gives the only write two independent checks |
| D-AUTH-3 | `bcrypt` directly, not passlib | passlib is unmaintained and incompatible with bcrypt ≥ 4.1 |
| D-AUTH-4 | Platform Admin tokens are HS256 with `iss=mrsad`, verified by separate dependencies | The two token types can never be used in place of each other |
| D-DB-1 | Mrsad tables added: `universities`, `instructors`, `semesters`, `section_enrollments`, `absence_automation_state`, `drop_decision_prompts`, `camera_tokens` | Each one is needed by a spec workflow: tenants, instructor notices, semester scoping, local drop, re-ask state, prompt persistence, extra cameras |
| D-DB-2 | Absence count is derived from final records, not a stored counter | Overrides can't make it drift |
| D-DB-3 | Absences are counted per student + course + semester | A retake starts from zero |
| D-DB-4 | `face_embeddings.model_version` | Embeddings from different checkpoints must never be compared |
| D-DB-5 | Async SQLAlchemy + asyncpg | The FastAPI app is async-first because of the WebSockets |
| D-DB-6 | SIS identifiers stored as opaque `String(64)`, unique per university | Mrsad makes no assumption about a real SIS's id format |
| D-DB-7 | Enums stored as VARCHAR + CHECK (`native_enum=False`), constraint names from a naming convention | Adding a value is a simple migration, and names stay stable and reviewable |
| D-DB-8 | Explicit `flush()` between parent and child groups when inserting | Most models have plain foreign keys without `relationship()`, which the unit of work does not order |
| D-SYNC-1 | Sync reads only spec §3.5 endpoints (roster, not the SIS `/enrollments` extension) | Keeps the "plugs into any SIS" claim true |
| D-SYNC-2 | Fetch a full snapshot, then apply it in one locked transaction; a failure writes only the error on the university row | Mrsad never holds a half-synced roster |
| D-ID-1 | Directors have no local row. Their role comes from the verified token and their display name from SIS `/auth/me` | The §3.5 API exposes no directors, and scoping only needs the token |
| D-AUTH-5 | The SIS public key is cached (TTL), refetched once on a signature failure (rate-limited), and served stale during an outage | Handles key rotation without letting a bad token trigger a flood of refetches; sessions keep working briefly while the SIS is down |
| D-BRAND-1 | Branding (name and `logo_url`) cached for a short TTL, with the last SIS value served during an outage | The header never hardcodes a logo and stays up when the SIS briefly isn't |
| D-SISUI-1 | Hosted login: strict client-side link validation, `state` required, always ask for credentials, fragment-only token, `location.replace`, no SIS session stored, anti-framing headers | Prevents malformed or open-redirect links, keeps the token out of servers and history, and prevents clickjacking of the password form |
| D-SISUI-2 | `react-router` pinned to 7.x; no data-fetching library in the SIS UI | v8 needs Node ≥ 22.22 (this machine runs 22.13), and the admin UI is deliberately simple |
| D-SISUI-3 | Semester management lives on the University page | Sections need semesters, and the §11.2 page list has no Semesters page |
| D-SISUI-4 | End-to-end specs that create data require `E2E_ALLOW_MUTATIONS=1` and are run against a disposable, seeded database | Team dev data (and Mrsad's synced counts) are never polluted by test runs |
| D-UI-1 | Mrsad's callback stores the token in `sessionStorage`, checks the `state` nonce, consumes it once, and strips the fragment with `history.replaceState` | Completes §6.2 on Mrsad's side: a forged or replayed callback is refused and the token does not linger in the address bar or history |
| D-UI-2 | Scheduling reads take `now` as an argument; only the API layer calls `datetime.now` | Frozen-clock tests are possible without patching the clock, as Phase 4's exit criteria require |
| D-UI-3 | A day with no sessions renders nothing at all — no placeholder card or empty-state art | Spec §4.11 D says an empty day is genuinely empty; the reference image's placeholder card loses to the spec |
| D-UI-4 | Pages for unbuilt features state what is missing and which phase brings it | The "no fakes" rule: an empty shell would look like a broken feature |
| D-UI-5 | The Platform Admin console is a visually distinct surface (dark header, no five-item nav, no university logo) and signing out of it returns to the home page | Different role and scope; nothing about it should look like a university's workspace |
| D-UI-6 | Ad-hoc sessions may not be created in the past, and a section with no instructor is refused with a clear message | `adhoc_attendance_sessions.instructor_id` is required, and a past extra session cannot be attended |
| D-TEST-2 | Cross-system e2e derives expectations (university name, logo URL, instructor name) from the SIS at run time instead of hardcoding them | The SIS owns that data and a director can change it; the Phase 4 run caught exactly this when the university had been renamed |
| D-TEST-1 | Contract double (respx) for controlled scenarios, plus live tests against the real SIS | Edge cases stay deterministic, and integration is proven against the real API |
| D-AUTO-1 | Warning fires at `count ≥ threshold` and at most once, not `==` | Same result under +1 counting; still fires once if the threshold is lowered mid-semester |
| D-AUTO-2 | An exam pre-attendance absence counts toward the course's absence totals and goes through the automation, in addition to its own exam-absence notice | Spec §4.6 triggers on "every single time a student is marked absent in a course" |
| D-SCHED-1 | Per-tenant IANA timezone, set by the Platform Admin | "What's happening now" depends on local time, and the SIS model has no timezone |
| D-SCHED-2 | Overlapping sections of the same course taught by the same instructor form one combined session | Spec §4.4 combined sessions. Records stay per section |
| D-ML-1 | Drop `logits.*`, then load with `strict=True` | Fail loudly instead of silently loading the wrong weights |
| D-ML-2 | Two thresholds (accept and review) plus a runner-up margin and K-of-T confirmation | Keeps the human in the loop for borderline matches and cuts false accepts |
| D-ML-3 | Inference runs in a process pool (spawn), not a separate service with a broker | Enough for single-node CPU inference without Redis; the upgrade path is documented |
| D-ML-4 | Ultralytics YOLO (`yolo11n.pt`), AGPL-3.0 | Spec asks for stock pretrained YOLO; the licence is acceptable for academic use |
| D-RT-1 | FastAPI native WebSockets with an in-process hub; auth in the first message | No extra infrastructure, and tokens stay out of URLs |
| D-JOB-1 | An asyncio ticker whose state lives in the database, not APScheduler or Celery | Safe across restarts, applies each change only once, and adds no dependencies |
| D-NOTIF-1 | Every notification attempt logged with status and a unique `dedupe_key` | Enforces "exactly once" and "fail loudly" |
| D-FE-1 | JavaScript/JSX (as named in the spec), CSS Modules with tokens, TanStack Query | Matches the spec's file names, keeps theming simple, and handles server state well |
| D-DIR-1 | Directors get university-wide scope | The spec's roles table says so, and SIS courses have no department field |
| D-ADMIN-1 | Platform Admin "branding" means onboarding a tenant and setting its timezone; the logo stays in the SIS | Spec §7 and Principle 8 put the logo in the SIS |
| D-PROC-1 | Proctoring checks run per seat zone and are measured in seconds; events with no assigned student are allowed; no snapshots are stored | Follows D1; timing survives variable frame rates; the spec's data model stores no images |
| D-ML-5 | The matching **decision** (accept/review/reject, and the runner-up margin) lives in `mrsad_ml.recognition.matcher` as pure logic; the pgvector search lives in `backend/app/services/recognition_service.py` | All database access goes through the backend's ORM (root CLAUDE.md). Splitting them keeps the rule testable with no database and no model, and keeps one place where thresholds are applied |
| D-ML-6 | `model_version` is the checkpoint file's raw SHA-256, with no prefix naming the model | It is exactly 64 characters, which is what `face_embeddings.model_version` holds. Two checkpoints cannot collide, and ML_EVALUATION.md records which hash is which |
| D-ML-7 | **Decided (2026-09-18): Mrsad runs on stock VGGFace2.** It beat the fine-tuned checkpoint on every aligned-LFW measure (96.9% vs 92.2%; 93% vs 53% TAR at FAR = 0.1%), so `FACE_CHECKPOINT_SOURCE=vggface2` with its own thresholds (0.47 / 0.39) | Spec §4.8 keeps the better checkpoint; the team made the call. The fine-tuned checkpoint and its thresholds stay documented, so the switch is reversible |
| D-ML-12 | A checkpoint change is treated as invalidating **all** stored embeddings: a startup warning counts them, `GET /api/students` returns `stale_students`, and the enrollment page shows a banner | Stale embeddings never mis-match (every query filters on `model_version`) — they silently stop matching, which is the failure nobody notices until a session comes up empty |
| D-ML-13 | No training, fine-tuning or notebook execution happens locally. Mrsad writes the notebook for Colab GPU, the team runs it, and hands back the weights | The team's machine has no usable GPU, and training is not something to attempt blind on CPU |
| D-ML-8 | An enrollment batch is accepted only if **every pair** of its photos agrees, not the average | An average lets one photo of a different person hide behind several good ones, which would attach the wrong face to a student permanently |
| D-ML-9 | Enrollment verification searches the **whole university**, not just the student being checked | Checking only the expected student would confirm an enrollment that actually matches somebody else — the exact failure the check exists to catch |
| D-ML-10 | The LFW evaluation falls back to a centre crop when MTCNN finds nothing, and reports how often (0.025%) | Dropping those pairs would quietly change the protocol and make the accuracy incomparable with published LFW numbers |
| D-ML-11 | `MTCNN_MARGIN` stays at 20, the value the full evaluation was run at, even though the 600-pair margin scan slightly favoured 32 | The thresholds must describe the configuration they were measured on; 600 pairs cannot separate half a point |
| D-UI-7 | Face enrollment is reached from the director's user menu, not the navigation bar | Spec §7 fixes the nav at five items for every role, and enrollment is a director-only administrative action |
| D-ATT-1 | The per-session live state (K-of-T counts, suggestions, roster map) lives in memory and is **never persisted** | It is half-formed AI guesswork; writing it would contradict D3. A restart costs a few seconds of re-counting while the students are still in the room |
| D-ATT-2 | The camera socket acks every frame and the client sends the next only after the ack | Back-pressure: a slow CPU lowers the frame rate instead of growing a queue of stale frames, and attendance gains nothing from a ten-second-old frame |
| D-ATT-3 | WebSocket authentication is the **first message**, never a query parameter | Browsers cannot set headers on a WS handshake, and a token in the URL lands in access logs and `document.referrer` — the same reason §6.2 uses a fragment |
| D-ATT-4 | The ticker ends overdue sessions but **never finalizes** them | Ending stops the cameras; finalizing creates absences, and D3 makes that a human act |
| D-ATT-5 | An instructor's override clears the model's `confidence` and sets `marked_by=instructor:<id>`; confirming an AI mark leaves it attributed to the AI | A human agreeing is not a human observation, and the model's certainty must not be attached to a human's decision |
| D-ATT-6 | The event hub drops events for a subscriber that is not keeping up, rather than buffering without limit | One slow browser must not be able to grow a queue until the process dies; the UI re-reads authoritative state from REST on reconnect |
| D-ATT-7 | A single injected clock (`app.state.clock`) is the only source of "now" in the API | Scheduling and session expiry are the two questions this platform answers; testing them against a wall clock would make the suite depend on the day of the week |
| D-TEST-3 | The camera end-to-end test replaces only the *sensor*: Chromium reads a Y4M built from real LFW photographs, and enrollment uses different photographs than the video | Everything downstream — getUserMedia, the socket, MTCNN, the embedder, pgvector, K-of-T, Finalize — is real, and the model is never matching a face against itself |
| D-AUTO-3 | The absence **count is derived** from finalized attendance rows on every run, never stored as a counter | A stored tally drifts the first time an instructor corrects a record, and every threshold in §4.6 hangs off that number being right |
| D-AUTO-4 | The state machine runs **inside the transaction that finalizes the session**, with the state row locked (`SELECT … FOR UPDATE`) | An absence and the decision it triggers can never disagree, and two sessions finalized at once cannot both send the same warning |
| D-AUTO-5 | Notices are **queued inside that transaction and sent after the commit** | A mail server being down must not roll back an absence; a crash between the two leaves a visible `pending` row rather than an unrecorded send |
| D-AUTO-6 | The warning's dedupe scope includes the **student**, not just the course | The instructor's copy is about one student; keying it on the course alone silently swallowed every student after the first (found by the live run) |
| D-AUTO-7 | `should_warn` uses `>=`, not `==` | Identical under one-at-a-time counting, but a director lowering the threshold mid-semester must not leave students who silently skipped their warning |
| D-NOTIF-2 | A missing credential is a **`failed` log row**, never a skip or a silent success; the channel names exactly which settings are absent | "Nothing is ever reported as sent when it was not" is the whole contract of the notification log |
| D-NOTIF-3 | `Channel.send()` has exactly two outcomes: it returns, or it raises `DeliveryError` | No third "we tried" state can creep in, so every call site has to record success or failure |
| D-EXAM-1 | A student enrolled in **two of an exam's sections** is refused by name (422 `student_in_two_sections`) and nothing is created | Nobody sits two papers at once. Silently keeping one section would count the absence against the wrong course and send the notice to the wrong instructor — exactly what spec §4.5's per-student resolution exists to prevent |
| D-EXAM-2 | Closing the grace window is reached by three paths (the ticker, Close early, and ending the exam while it is still open) and all three call one function | A student who never arrived must never be left `pending` and untold, whichever way the exam finishes |
| D-EXAM-3 | Everything an exam absence sets off — the §4.5 notice, the §4.6 warning letter, and the drop prompt — is returned in **one** `AbsenceFallout` and delivered by the caller after its commit | Two collections meant three callers delivered one and dropped the other: the warning letters sat `pending` for ever. Found by the Phase 8 live run |
| D-EXAM-4 | The drop-prompt live alert is published through one shared `drop_decisions.publish_prompt`, used by Finalize and by every exam path | §4.6 says a prompt is an alert *and* a dashboard item. An absence reaching the threshold in an exam hall is no different from one in a lecture |
| D-EXAM-5 | Monitoring **does not embed faces**; only pre-attendance does | Once the register is settled the checks need to know a face is *there*, not whose it is. Embedding every face in every frame is the expensive half of the pipeline — worth about 2× (docs/proctoring_throughput.json) |
| D-EXAM-6 | A camera pairing code is hashed, shown once, expires (`CAMERA_CODE_MINUTES`), and grants only "stream into this one exam" | A tablet on a shelf has no SIS account and should not have one. A paired device is told the exam id, its label, status and end time — never the roster, names or events |
| D-EXAM-7 | `/ws/camera` accepts either a user token or a pairing code as its first message, and the two are **not** equivalent | The code is a device credential, not a login: it can stream and nothing else. Keeping them distinct at the socket is what makes that true |
| D-PROC-2 | Room-camera throughput is **measured**, not extrapolated from Phase 6's single-face number | 16 seats runs at 0.90 fps against 7.1 fps for one face. Carrying the single-face figure into a deployment plan would have been wrong by roughly 8× |
| D-REP-1 | Reports are live queries with no reports table, no cache and no stored totals | Spec §4.7 says so, and it is what makes an old report trustworthy: a record corrected later changes what the report says, because the report was never a document |
| D-REP-2 | The semester summary's absence count **is** `absence_automation.final_absence_count`, the same function §4.6 uses | A second count would eventually disagree with a warning letter a student had already received, and nothing would say which was wrong |
| D-REP-3 | The attendance rate's denominator is the student's **own** settled records, not the number of sessions the course held | A student who enrolled in week five did not miss weeks one to four. Numerator and denominator come from the same rows, so they cannot disagree; the total is always shown beside the percentage |
| D-REP-4 | The daily digest reports how many of that day's sessions are **not yet finalized** | Absences do not exist until Finalize (D3), so an empty digest would otherwise be indistinguishable from "you have not finished taking attendance" |
| D-REP-5 | Proctoring events with no student appear in their own group rather than being dropped from the post-exam report | Phase 8 deliberately refuses to guess whose they are; the report is the one place anybody would ever learn the camera saw something |
| D-REP-6 | Which students appear is scoped to the caller's sections; each student's **count** is the course-wide total | Scope decides whose data you may read; the count is the number §4.6 acted on, and an instructor asking why a letter went out has to see that same figure |
| D-REP-7 | A report for an exam still running is readable but marked `provisional` | It is a query, so it works; but the register is not settled until the grace window closes, and the lists must not read as final |
| D-REP-8 | `GET /api/me/records` takes no student id, and the payload names no student at all | "Students see only their own records" becomes a property of the endpoint's shape rather than a check that could be forgotten |
| D-REP-9 | The absence count is **batched in the automation itself**: `final_absence_counts(student_ids, …)` holds the one definition, and `final_absence_count` is a one-line call into it (Reports workspace, 2026-10-06) | A roster-wide report otherwise costs two queries per student, and a batched count written in reporting would be the second definition D-REP-2 forbids. The state machine's own tests and an equivalence test pin it |
| D-REP-10 | The workspace's Overview keeps the spec's **semester summary (§4.7 C) and daily digest (§4.7 B)** under the new tiles | The spec names those reports. The new tabs extend them; they replace nothing the spec requires |
| D-REP-11 | A matrix cell is **overridden** when `review_status = overridden` — not whenever `marked_by` names an instructor | Finalize also records the unseen as absent in the instructor's name (`confirmed`). Calling those overrides would hide the corrections among them |
| D-REP-12 | **Exports run through the same service functions and access checks as the view**, carry only the visible columns, and never write a formula: text starting with `= + - @` gets a leading `'`, and Excel cells are always text | An export must not see more than the screen, and a name typed into the SIS must not run as a formula in somebody's spreadsheet |
| D-REP-13 | **XlsxWriter** for the Excel export | Pure Python, no dependencies, write-only (all an export needs), and actively maintained. openpyxl has had no release since 2024 |
| D-REP-14 | Workspace tables **page, sort and search on the server, in memory, per course scope** | Sorting by the official count needs that count. A database ORDER BY could only see it through a second definition. One course in one semester is small: 40 × 30 answers in about 0.1 s |
| D-CLIP-1 | **Evidence clips** (2026-10-07, the team's request): a flagged moment keeps a short video for the instructor to watch before deciding. Only frames inside a flagged window are ever written; exam frames otherwise sit in a per-camera **in-memory** ring buffer and age out; lecture frames are never buffered | A person deciding a flag needs to see what happened (spec §6.3, human in the loop). This replaces the earlier "no frames or snapshots are stored" rule for exams only, and keeps nothing beyond that moment |
| D-CLIP-2 | **One clip row per event**; overlapping events of one student on one camera share a **recording** (`recording_id`, one file) | Retention follows each event's own review, and each event needs its own marker; one file avoids copies of the same footage |
| D-CLIP-3 | The window starts at the condition's **onset** (the event's timestamp) minus the pre-roll and ends at its clear plus the post-roll, under a hard cap; a newcomer joins a recording only if the merged clip keeps **every** moment's post-roll under the cap | The brief. A late event never becomes a stub at the end of somebody else's clip |
| D-CLIP-4 | **The live alert never waits**: the clip starts after the event is committed and published, in its own session, with its failures swallowed. Encoding runs **one clip at a time in a worker thread**, ffmpeg at below-normal priority with one decode and one encode thread, `CLIP_FPS` default 5 | Measured: about 1 s of CPU per typical clip; 5 fps keeps every real frame of a 1-6 fps camera without decoding each one many times |
| D-CLIP-5 | **ffmpeg from the pinned `imageio-ffmpeg` wheel** (a static GPL build with libx264, verified by running it), `CLIP_FFMPEG_PATH` to override; a missing or libx264-less ffmpeg is a loud startup error and every clip fails with that reason | No system install to remember, and nothing pretends a clip exists. Licence: the GPL binary runs as a separate process; H.264 patent licensing is a deployer's question, recorded like D-ML-4 |
| D-CLIP-6 | **H.264, `yuv420p` limited range, `+faststart`, constant frame rate by sample-and-hold** from the server receive times | Plays in every browser and can start before it has fully arrived. JPEG frames are full range, so without the conversion the file is `yuvj420p`. Sample-and-hold makes a gap a held picture, never a jump in time |
| D-CLIP-7 | **Scope `zone` by default**: the seat zone plus half its size on each side; `full` is a setting; a flag with no student is always full frame | The brief: other students are not recorded needlessly |
| D-CLIP-8 | **Who may watch**: the flagged student's **own section's** instructor and the university's directors; for a flag with no student, any instructor of the exam; **never a student**; one rule for metadata and stream; the event list says `can_watch` | Least privilege for video of a person, while the invigilator of a shared hall still sees that a flag exists |
| D-CLIP-9 | **No public or long-lived URL**: the token stays in the `Authorization` header; the UI downloads in byte ranges and plays a `blob:` URL; every request that serves bytes is logged | The project never puts a credential in a URL (D-ATT-3): a signed link would put a bearer token in access logs and browser history |
| D-CLIP-10 | **Retention per event, following the review**: unreviewed 90 days from the event, confirmed 90 days from the confirmation, dismissed 7 days from the dismissal — **defaults awaiting the university's sign-off**. The purge deletes the file first and marks the row second; a shared file goes only when no event needs it; a failed deletion is retried | The brief. A row never claims a deletion that did not happen |
| D-CLIP-11 | **"Flag incident"** creates an `instructor_flag` event: `confidence` NULL and `flagged_by` set (both enforced by CHECKs), starting `unreviewed`; its moment is the newest frame the camera had sent; refused when no camera streams or the student has no seat zone | No fake confidence for a person's judgement; a clip needs frames. The flag is reviewed like any other |
| D-CLIP-12 | Built in the **target feature structure** (`features/proctoring/clips`) although proctoring itself has not moved (refactor Step 3h); the old modules call it through four guarded hooks | The brief, and it keeps 3h a pure move of the old modules |
| D-SIS-7 | On a failed SIS drop, **only the prompt changes** (`sis_failed` + the reason); the enrollment, the automation state and the audit log are untouched | "Dropped in Mrsad but still enrolled in the SIS" is the data-integrity failure the spec names; the SIS endpoint is idempotent, so retrying is safe |
| D-SEC-1 | A failure limiter counts an attempt **when it is admitted**, not when its outcome is known. Checking a key never creates it, and a key whose failures have aged out is deleted | Counting after bcrypt let a concurrent burst pass the check before any of it was counted: 20 guesses got through a limit of 5 (measured in Phase 10). Keys that are never created cannot be used to grow memory |
| D-SEC-2 | Camera pairing is capped at 10 wrong codes per client in 10 minutes, on the HTTP path **and** the socket path, and the bcrypt comparisons run in a thread | It is the one unauthenticated endpoint that does expensive work. On the event loop, four wrong codes made an unrelated 7 ms request wait 1,377 ms; in a thread it takes 30 ms |
| D-SEC-3 | `CORS_ORIGINS` accepts exact origins only (`scheme://host[:port]`) on both APIs and refuses `*` at start-up. The WebSockets check `Origin` against the same list before accepting | Starlette fails open on `*`, and an entry with a slash or a path never matches and fails confusingly in a browser. CORS does not cover WebSockets, so without the check any page could open a socket to the API |
| D-SEC-4 | httpx and httpcore log at WARNING | At INFO every Mrsad → SIS request line went to the log, a student's id on a drop included, and it told an operator nothing the audit tables do not. This answers the question left open in Phase 3 |
| D-SEC-5 | Unhandled database and validation errors are logged by kind, SQLSTATE, constraint and fields, with the frames and without the message. The SIS does the same for Prisma and Postgres errors. Notification failures are logged by row id | Postgres's DETAIL line quotes the row even with `hide_parameters`, and a Prisma validation error prints the whole invocation, including a password hash. The full reason for a failed notice stays on its access-controlled row |
| D-SEC-6 | Production headers for both UIs ship as `deploy/nginx.conf` (Mrsad's at `frontend/nginx.conf` since 2026-10-26). The Mrsad API adds nosniff, anti-framing, no-referrer and `no-store` to every response, and serves no OpenAPI docs in production | The requirement was documented for four phases but met nowhere. A config file verified in a container is something a deployer can use; a sentence in a doc is not |
| D-SEC-7 | No full-stack compose file | The Mrsad image would carry several GB of ML dependencies and weights that are not in git, and the first run's order (keypair, migrations, seed, admin, shared service key) is clearer as a documented runbook than hidden in compose |
| D-RT-2 | A WebSocket client that leaves early, before its first message or with a frame still in flight, ends the handler quietly | Every "End session" click closes the camera with a frame in flight. Treating that as a crash put a full traceback in the log on a normal user action |
| D-EXAM-8 | Ended exams that still hold unreviewed events are listed (`GET /api/exams/awaiting-review`) until every flag is reviewed | Only an instructor sets `review_status`. An exam leaving the running list at its end must not leave its flags with no page to review them on |
| D-UI-8 | The Help page is written per role, describes only built behaviour, and tests pin the wording the invariants rely on | A student has no use for the drop walkthrough. Help that drifts from the platform is worse than none, and the tests catch the drift that would matter |
| D-UI-9 | Drop prompts are grouped by course on the dashboard; the decision stays per student, with no bulk action | A whole class can cross the threshold on one day. Each Yes removes a person from a course at the registrar, which is not something to do in one click for forty people |
| D-TEST-4 | One serial full-chain Playwright spec plus a read-only security spec replace the Phase 4 and Phase 6 one-offs, and run against the production builds behind the production nginx configs | Each phase's exit test only proved its own step, and the Phase 4 spec had rotted: it still expected Proctoring to be unbuilt. One chain proves the steps compose, and running it on the production build proves the deploy configs too |

## 17. Risks & Mitigations

| # | Risk | Mitigation |
|---|---|---|
| R1 | The fine-tuned model may generalize worse than stock VGGFace2 (87.9% on LFW without alignment, against the ~99% usually seen with alignment) | Phase 5 aligned comparison; the team decides the checkpoint on evidence; checkpoint path is config |
| R2 | The notebook's `strict=False` load hid mismatches | D-ML-1 |
| R3 | CPU throughput on 1080p room frames may be only 1–2 fps | Seconds-based checks, latest frame wins, batched embeddings, configurable capture resolution; measured and documented |
| R4 | Students looking down at the paper trigger "face not visible" | Long default duration; check runs only when a person box is present; documented limitation; always human-reviewed |
| R5 | Occlusion or crowding in room cameras attributes events to the wrong student | Seat zones re-confirmed by recognition; events with no assigned student allowed; human review; multi-camera fusion out of scope |
| R6 | `getUserMedia` only works over a secure context | localhost in dev; TLS required for deployment (§15) |
| R7 | Twilio WhatsApp outside the sandbox needs approved templates | Sandbox for the demo; template setup documented |
| R8 | facenet-pytorch's pinned dependencies conflict with Python 3.13 | `--no-deps` install, as proven in the notebook environment |
| R9 | Docker Desktop not running; local Postgres on :5432 | Start Desktop in Phase 1; use ports 5433 and 5434 |
| R10 | Single worker limits scale | Documented; Redis upgrade path |
| R11 | Timezone or DST bugs in auto-detection | Tenant IANA timezone, UTC storage, frozen-clock tests including DST edges |
| R12 | Stale SIS data | Sync on onboarding, periodic, on demand, and lazily for unknown users |
| R13 | Biometric privacy | Photos processed only in memory; embeddings deletable per student; no proctoring snapshots |
| R14 | A drop that happens in one system but not the other | SIS first; local change only after a 200; idempotent SIS endpoint; `sis_failed` retry state |
| R15 | Checkpoint missing from fresh clones | Clear startup and health error; setup docs describe how to obtain the file |
| R17 | During an SIS outage the cached public key is used even after its TTL, so a key the SIS rotated during the outage cannot be picked up until it recovers | Tokens still require a valid RS256 signature from the SIS keypair and must not be expired (8-hour lifetime); normal refetch resumes when the SIS recovers |
| R18 | Live tests depend on the SIS dev seed (account emails, names) | They skip with a clear reason if the SIS is unreachable or a seed login fails; expected sync counts are read from the SIS itself |
| R19 | The hosted login page's anti-framing and no-referrer headers are set by Vite (dev and preview) only | **Closed in Phase 10:** each UI ships `deploy/nginx.conf`, verified in a container, which sends them in production (D-SEC-6). A deployment that uses another server must send the same headers |
| R20 | The mock SIS's own `POST /auth/login` has no rate limit | It is a stand-in for a university's SIS, which brings its own; Mrsad never sees these passwords. Recorded, not built |
| R21 | The admin login limiter keys on client **and** email, so one client can try one password against many emails | There are a handful of admin accounts and their emails are not published; each email is still capped. A per-client ceiling is the upgrade if that changes |
| R22 | Behind a reverse proxy, both limiters see the proxy's address unless uvicorn trusts its `X-Forwarded-For` | Documented as a deployment requirement (ARCHITECTURE.md §10.7): `--forwarded-allow-ips=<proxy>` |
| R16 | `npm audit` reports 4 high-severity advisories in the **Prisma CLI**, a dev-only tool (`mysql2`, unused because we use Postgres; `deepmerge-ts` in its config loader). npm's only proposed fix is a downgrade to Prisma 6 | None are in the runtime dependency tree. Re-check when Prisma 7.x patches them; don't downgrade |

## 18. Out of Scope (from the spec and proposal)

- Retraining the model.
- Multi-camera identity fusion.
- Head-pose or gaze proctoring.
- Storing proctoring snapshots.
- Any SIS feature beyond what Mrsad consumes and what the admin UI needs to enter that data.
