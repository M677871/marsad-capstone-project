# Marsad diagrams

Marsad is an AI-assisted platform for **classroom attendance** and **exam proctoring**, built as an
extension of a university's Student Information System (SIS). A camera drafts the register and flags
exam situations; a person always makes the result final. This folder documents it as diagrams, one
per `.svg` file, rendered from Mermaid and checked against the code. Each SVG opens on its own in a
browser, VS Code or GitHub, and its clickable nodes link to the related diagrams.

## Opening the diagrams

Open any `.svg` in a browser, in VS Code or on GitHub. In a browser, clicking a linked node opens the
related diagram (for example, the database in the system architecture opens the ERD overview).

The Mermaid sources were moved to `marsad/_cleanup_trash/mmd-sources/` (not in git) on 2026-11-29.
The database schema as SQL is in `marsad/database/schema.sql`.

## Legend

| Element | Shape | Colour |
|---|---|---|
| Users / roles | stadium or circle | purple |
| Frontend (React) | rounded rectangle | blue |
| Backend (FastAPI) | rectangle | green |
| AI/ML models (MTCNN, InceptionResnetV1, YOLO11n) | hexagon | orange |
| Databases (PostgreSQL, pgvector) | cylinder | teal |
| External services (SIS, SMTP, Twilio, AWS, GitHub) | box with double sides | grey |
| Real-time: WebSockets, events | parallelogram | yellow |
| Decisions | rhombus | pink |
| Errors, alerts, proctoring flags | red border | red |
| Start / end (activity diagrams) | circle | dark slate |
| ERD tables carrying the tenant key `university_id` | purple border | teal |

## Diagrams

| Folder | Subfolder | Contents |
|---|---|---|
| `context/` | `system-context/` | context diagram |
| | `data-flow/` | DFD level 0, DFD level 1 |
| `use-cases/` | `overview/` | all roles |
| | `by-role/` | Platform Admin, Director, Instructor, Student |
| | `navigation/` | navigation by role |
| `architecture/` | `system/` | system architecture |
| | `backend/` | backend components, backend feature dependencies |
| | `frontend/` | frontend architecture |
| | `security/` | request scoping and tenancy |
| | `deployment/` | local Docker, AWS |
| | `testing/` | testing layers |
| `behavior/` | `activity/` | attendance, face enrollment, proctored exam, absence threshold, reports, sign-in, camera pairing, SIS sync, notifications, SIS-hosted sign-in |
| | `sequence/` | login, attendance, cheating alert, absence notification, WebSocket protocol |
| | `state/` | attendance session, attendance record, exam, proctoring flag, evidence clip, drop prompt, student enrollment |
| `database/` | `overview/` | ERD overview (all 27 tables, keys, 52 foreign keys) |
| | `domains/` | one ERD per domain: users and tenancy, courses and timetable, attendance, biometrics, proctoring, notifications |
| | `sis/` | the mock SIS's schema and what Marsad mirrors from it |
| `ai-ml/` | `face-recognition/` | face recognition pipeline |
| | `proctoring/` | proctoring detection pipeline |
| `classes/` | `tenancy/`, `attendance/`, `proctoring/` | model classes for each domain |
| `screenshots/` | `sign-in/`, `platform-admin/`, `director/`, `instructor/`, `student/` | UI screenshots, by role (to be updated) |

## RBAC matrix

✅ allowed, scope in brackets · — not allowed.

| Permission | Platform Admin | Director | Instructor | Student | Paired camera |
|---|---|---|---|---|---|
| Sign in on Marsad's page | ✅ local account | ✅ SIS | ✅ SIS | ✅ SIS | — |
| Onboard, activate, deactivate universities; set timezone | ✅ | — | — | — | — |
| Sync from the SIS | ✅ any university | ✅ own university | — | — | — |
| List platform accounts, add a partner, change own account | ✅ | — | — | — | — |
| Change or remove another platform account | — | — | — | — | — |
| See university data | — | ✅ university | ✅ own sections | ✅ own record | — |
| Enroll, verify, remove faces | — | ✅ | — | — | — |
| Read course absence thresholds | — | ✅ | ✅ | ✅ | — |
| Change course absence thresholds | — | ✅ | — | — | — |
| Take attendance, Finalize, extra sessions | — | ✅ university | ✅ own sections | — | — |
| Start, settle, end exams; flag incidents; issue camera codes | — | ✅ university | ✅ exams covering an own section | — | — |
| Stream frames into an exam | — | ✅ | ✅ | — | ✅ that exam only |
| Confirm or dismiss flags | — | ✅ university | ✅ exams covering an own section | — | — |
| Watch evidence clips | — | ✅ university | ✅ own students | — | — |
| Answer drop prompts, live events, notification log | — | ✅ university | ✅ own sections | — | — |
| Reports and exports | — | ✅ university | ✅ own sections | own record only | — |

## Key facts

- **Two systems, HTTP only.** Marsad never shares a database or code with the SIS; only
  `backend/app/core/sis_client/` calls it, read-only except `DELETE /sections/:id/roster/:studentId`
  after a Yes, always SIS first.
- **Only Finalize creates attendance absences;** an exam's absences become final when its register
  settles. Each final absence runs the absence state machine (warn once, then in-platform drop prompts).
- **Recognition:** accept ≥ 0.47 and 0.05 ahead, review ≥ 0.39, auto-mark level 0.70, 3 accepts in
  10 s; photos are never stored, only `vector(512)` embeddings per `model_version`.
- **Proctoring:** per seat, face not visible 25 s, more than one person 6 s, phone 3 s; flags are
  reviewed by a person; clips kept 7 days after a dismissal, otherwise 90.
- **One uvicorn worker**; 75 HTTP operations and 2 WebSockets (`/ws/camera`, `/ws/events`); OpenAPI at
  `/docs` on the API.
- **Local ports:** Marsad API 8000, UI 5174, DB 5434; SIS API 4000, UI 5173, DB 5433.
  `bash start.sh` starts everything.
- **Code and spec differ** (the diagrams follow the code): thresholds are director-only; a manual
  "absent" counts only at Finalize; directors can review flags and answer drop prompts; an exam shorter
  than its grace window settles without exam-absence notices.
- The schema's source of truth is the Alembic migrations (`backend/alembic/versions/`);
  `marsad/database/schema.sql` is a generated copy for reading. Older code
  comments citing `docs/ml.md`, `docs/backend.md` or `docs/deployment.md` refer to documents now
  replaced by these diagrams (still readable in git history).
