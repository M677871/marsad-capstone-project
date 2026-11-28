# Proctoring demo: exam proctoring from scratch

*A step-by-step tutorial for rebuilding Marsad's exam proctoring by hand, as a small standalone
project called `proctoring-demo/`. Every file is written out in full here; you type it yourself.
It shares no code and no database with the attendance demo. Written 2026-11-18 from the Marsad code
on the `build/mrsad-implementation` branch (paths are relative to the repository root,
`senior_project/`).*

What you will build:

1. register an examinee (unique name) and enroll their face, in this demo's own database;
2. start an exam for that examinee; the webcam streams frames to the backend over a WebSocket;
3. the checks Marsad runs:
   - face not visible;
   - more than one person (YOLO person count);
   - a phone (YOLO);
   - plus a **wrong person** check, which compares the face with the enrolled examinee and
     includes the twins logic;
4. real-time alerts on an instructor screen over a second WebSocket;
5. every violation stored with a timestamp and a snapshot, a post-exam report page, and
   instructor review (confirm or dismiss);
6. a violation threshold that emails the instructor.

No Docker anywhere: a Python virtual environment, Node/npm, and a local PostgreSQL with pgvector.

---

## Table of Steps

**Part 0. Background**
- [How Marsad does it](#how-marsad-does-it)
- [Overview and architecture](#overview-and-architecture)

**Part 1. Setup**
- [Step 1: Install Python, Node and PostgreSQL](#step-1-install-python-node-and-postgresql)
- [Step 2: Install the pgvector extension](#step-2-install-the-pgvector-extension)
- [Step 3: Create the database and its schema](#step-3-create-the-database-and-its-schema)
- [Step 4: Create the backend project and install packages](#step-4-create-the-backend-project-and-install-packages)
- [Step 5: Settings in one place](#step-5-settings-in-one-place)
- [Step 6: Database connections](#step-6-database-connections)
- [Step 7: The first FastAPI app and a health check](#step-7-the-first-fastapi-app-and-a-health-check)

**Part 2. The ML models**
- [Step 8: Load the face models and YOLO](#step-8-load-the-face-models-and-yolo)
- [Step 9: Box geometry](#step-9-box-geometry)
- [Step 10: Faces in a frame](#step-10-faces-in-a-frame)
- [Step 11: People and phones with YOLO](#step-11-people-and-phones-with-yolo)

**Part 3. Examinees and enrollment**
- [Step 12: The examinees endpoints](#step-12-the-examinees-endpoints)
- [Step 13: The identity decision](#step-13-the-identity-decision)
- [Step 14: The look-alike rules](#step-14-the-look-alike-rules)
- [Step 15: Every pgvector query in one module](#step-15-every-pgvector-query-in-one-module)
- [Step 16: The enrollment endpoint](#step-16-the-enrollment-endpoint)

**Part 4. The React app**
- [Step 17: Create the Vite React app](#step-17-create-the-vite-react-app)
- [Step 18: A small API client](#step-18-a-small-api-client)
- [Step 19: The examinees page](#step-19-the-examinees-page)
- [Step 20: A webcam hook](#step-20-a-webcam-hook)
- [Step 21: The enrollment page](#step-21-the-enrollment-page)

**Part 5. Exams**
- [Step 22: Is this the right person](#step-22-is-this-the-right-person)
- [Step 23: The live alerts hub](#step-23-the-live-alerts-hub)
- [Step 24: The exams service](#step-24-the-exams-service)
- [Step 25: The exams endpoints](#step-25-the-exams-endpoints)

**Part 6. The live checks**
- [Step 26: How long a condition must last](#step-26-how-long-a-condition-must-last)
- [Step 27: The checks on one frame](#step-27-the-checks-on-one-frame)
- [Step 28: Snapshots](#step-28-snapshots)
- [Step 29: Sending email over SMTP](#step-29-sending-email-over-smtp)
- [Step 30: The violation threshold email](#step-30-the-violation-threshold-email)
- [Step 31: One exam frame end to end](#step-31-one-exam-frame-end-to-end)
- [Step 32: The camera and alerts WebSockets](#step-32-the-camera-and-alerts-websockets)

**Part 7. The live pages**
- [Step 33: The WebSocket clients](#step-33-the-websocket-clients)
- [Step 34: The exams page and the examinee camera](#step-34-the-exams-page-and-the-examinee-camera)
- [Step 35: The instructor monitor](#step-35-the-instructor-monitor)

**Part 8. Report and review**
- [Step 36: Flags, review and snapshots endpoints](#step-36-flags-review-and-snapshots-endpoints)
- [Step 37: The post-exam report page](#step-37-the-post-exam-report-page)
- [Step 38: A full rehearsal](#step-38-a-full-rehearsal)

**Part 9. Understanding and practice**
- [ML deep dive](#ml-deep-dive)
- [Practice exercises](#practice-exercises)
- [Troubleshooting](#troubleshooting)
- [What I could not find in Marsad or had to choose](#what-i-could-not-find-in-marsad-or-had-to-choose)

---

## How Marsad does it

### Exams and the room camera

- **States:** an exam goes **`pre_attendance` → `monitoring` → `ended`**
  (`marsad/backend/app/features/proctoring/services/exam_lifecycle_service.py`).
  - During **pre-attendance** faces are recognised to register who arrived.
  - When the **grace window** (default 15 min) closes, recognised students are `present` and the
    rest `absent`. Exam absences go through the same absence state machine and notices as
    lectures (`exam_absence_service.py`).
  - Then the cameras **monitor**.
- **Shared room cameras, per seat (decision D1).**
  - A recognised face anchors a **seat zone**: the YOLO person box that contains most of the face
    (`marsad/ML/mrsad_ml/proctoring/rules/seat_anchor.py`, `tracking/seat_map.py`).
  - Every check asks about *that seat*, never the room.
  - Extra room cameras pair with a one-time code (`camera_code_service`), and a paired camera is
    told nothing about the roster or the events.
- **Per frame** (`marsad/backend/app/features/proctoring/routes/camera_stream.py` and
  `services/live_proctoring_service.py`, `process_exam_frame`):
  1. the JPEG goes into an in-memory ring buffer for evidence clips;
  2. the worker runs **MTCNN** (faces) and **YOLO** (people and phones) on one decode
     (`marsad/ML/mrsad_ml/proctoring/pipelines/proctoring_pipeline.py`);
  3. faces are **embedded only during pre-attendance**: monitoring only needs to know a face is
     *there*.

### The detectors

- **YOLO11n** (stock Ultralytics `yolo11n.pt`, COCO, AGPL-3.0, never trained here; D-ML-4). The
  rest of this list is in `marsad/ML/mrsad_ml/proctoring/infrastructure/inference/yolo_object_detector.py`
  and `config/object_detector_config.py`:
  - only two classes: **person = 0** and **cell phone = 67**;
  - image size 640;
  - person confidence ≥ **0.35**, phone confidence ≥ **0.25**. Phones get a lower bar because they
    are small and often half-hidden.
- **MTCNN + InceptionResnetV1**, as for attendance:
  - faces kept at probability ≥ 0.95 and ≥ 40 px;
  - 160×160 crops, normalised `(x/255 − 0.5)/0.5`;
  - 512-d unit vectors from **stock VGGFace2** weights (the team's ArcFace fine-tune exists but
    lost the evaluation, D-ML-7);
  - `model_version` = SHA-256 of the weights.

### The checks and when they become an event

`marsad/ML/mrsad_ml/proctoring/rules/seat_checks.py` (`seat_observations`) and `seat_conditions.py`
(`observations_for_seat`), with durations from `proctoring/config/durations.py`:

| Event | Rule for one seat | Must last | Setting |
|---|---|---|---|
| `face_not_visible` | someone is in the seat and no face sits inside them (more than half of the face box inside the person box) | **25 s** | `PROCTOR_FACE_NOT_VISIBLE_SECONDS` |
| `multiple_persons` | more than one person box overlaps the seat (≥ 35% of the box inside it) | **6 s** | `PROCTOR_MULTIPLE_PERSONS_SECONDS` |
| `phone_detected` | ≥ 35% of a phone box inside the seat; a phone that touches no seat is still reported, with no student | **3 s** | `PROCTOR_PHONE_SECONDS` |

- **An empty seat produces nothing.** Someone who left the frame is not "hiding their face".
- **`ProctoringWatcher`** (`marsad/ML/mrsad_ml/proctoring/tracking/proctoring_watcher.py`) turns
  per-frame findings into events:
  - a condition must hold for its duration;
  - gaps up to **5 s** are tolerated;
  - after an event closes, the same condition stays quiet for **60 s** (`PROCTOR_COOLDOWN_SECONDS`).
  - **Durations are seconds, not frames**, because a room camera runs at 0.9–6 frames/s.
- **There is no looking-away check and no wrong-person check during monitoring.**
  - Identity is established at pre-attendance: `best_per_student` → `decide` → two-photo
    agreement → auto-mark level 0.70.
  - The confirmed-twins rule is applied by *attendance*, not by exam arrivals.
  - The instructor can also press **Flag incident** (`instructor_flag`, no confidence).

### Storage, alerts and review

- **Storage:** `proctoring_events(exam_session_id, student_id, camera_id, event_type, confidence,
  timestamp, ended_at, details, review_status, reviewed_by, reviewed_at, flagged_by)`
  (`marsad/backend/app/features/proctoring/models/proctoring_event.py`).
  - CHECK constraints make a model event carry a confidence and a reviewed event carry a reviewer.
  - **No frame or snapshot is stored.** Instead, an **evidence clip** (`features/proctoring/clips/`)
    is cut from the in-memory buffer: 5 s before the condition began to 5 s after it cleared, at
    most 45 s, H.264.
  - Clips are watched only inside Marsad, by the student's instructor and directors, and kept 7 or
    90 days depending on the review.
- **Alerts:** the event is committed first, then published on the in-process `EventHub`
  (`marsad/backend/app/core/realtime/hub.py`) as `proctoring.event`. Instructors' screens receive
  it over the `/ws/events` WebSocket. The clip follows later as `proctoring.clip`.
- **Never pushed:** proctoring alerts and clips are **in-platform only** and are **never emailed**
  (root `CLAUDE.md`, invariant 3).
- **Review:** only an instructor moves an event from `unreviewed` to `confirmed` or `dismissed`
  (`services/event_review_service.py`), and it can never go back. The UI never says "cheat",
  "violation" or "caught"; a test checks the wording.

### Frontend

- **Capture:** `getUserMedia` at 1280×720, frames as JPEG blobs at quality 0.92
  (`marsad/frontend/src/shared/hooks/useCamera.js`).
- **Transport:** binary frames over `/ws/camera`, one at a time: the next frame leaves 400 ms after
  the server's ack (`marsad/frontend/src/shared/api/ws.js`).
- **Pages:** the instructor's `LiveExam.jsx` and the paired `CameraStationPage.jsx` use the same
  `useCameraStream` hook.

---

## Overview and architecture

```mermaid
flowchart LR
    subgraph Browser["Browser (React + Vite, port 5190)"]
        EX[Examinees + Enroll pages] -->|POST /examinees, /enroll| API
        CAM[Examinee camera page] <-->|WS /ws/exams/id/camera<br/>JPEG frames out, ack back| API
        MON[Instructor monitor] <-->|WS /ws/exams/id/alerts<br/>live events in| HUB
        REP[Report page] -->|GET /exams/id/report<br/>PATCH /violations/id| API
    end
    subgraph Backend["FastAPI (port 8020)"]
        API[routers] --> LIVE[live.py: one frame<br/>identity, checks, watcher]
        LIVE --> ML[ml: MTCNN + InceptionResnetV1<br/>YOLO11n: people + phones]
        LIVE --> HUB[alerts hub<br/>in memory]
        LIVE --> SNAP[(snapshots/ folder)]
        LIVE --> EMAIL[SMTP: threshold email]
    end
    LIVE <-->|psycopg + pgvector| DB[(PostgreSQL 17 + pgvector<br/>proctoring_demo)]
```

The demo keeps Marsad's rules and simplifies the setting. Each simplification is noted again where
it happens:

| Marsad | Demo | Why |
|---|---|---|
| shared room cameras, one seat zone per recognised student | one webcam watches one examinee, so the whole frame is the seat | a laptop webcam in front of one person |
| pre-attendance over a roster, a grace window, absences | a **verifying** phase: the exam starts monitoring once the examinee is recognised | one examinee, no roster |
| identity only at pre-attendance | identity at the start **and** a **wrong-person** check every 5 s | you asked for it; the same decision rules are used |
| evidence clips (H.264, ring buffer) | one JPEG **snapshot** per violation | simpler; the privacy rules still apply |
| alerts and clips are never emailed | a **threshold email** with counts and a link, with no image | you asked for it; see the note in Step 30 |
| models in a separate process pool | models in the API process, behind locks | simpler; same calls |

**Ports:** backend **8020**, frontend **5190**, deliberately different from Marsad's (8000, 5174,
5173, 4000) and from the attendance demo's (8010, 5180).

**Final folder layout:**

```
proctoring-demo/
├── database/
│   └── schema.sql
├── backend/
│   ├── .env
│   ├── .gitignore
│   ├── requirements-ml.txt
│   ├── requirements-nodeps.txt
│   ├── requirements.txt
│   ├── snapshots/            (created at runtime, git-ignored)
│   ├── scripts/
│   │   ├── __init__.py
│   │   ├── exam_probe.py
│   │   └── alert_probe.py
│   └── app/
│       ├── __init__.py
│       ├── config.py
│       ├── db.py
│       ├── main.py
│       ├── ml/
│       │   ├── __init__.py
│       │   ├── model.py
│       │   ├── geometry.py
│       │   ├── faces.py
│       │   ├── objects.py
│       │   ├── matching.py
│       │   ├── twins.py
│       │   ├── watcher.py
│       │   └── checks.py
│       ├── services/
│       │   ├── __init__.py
│       │   ├── face_search.py
│       │   ├── enrollment.py
│       │   ├── identity.py
│       │   ├── hub.py
│       │   ├── exams.py
│       │   ├── snapshots.py
│       │   ├── email.py
│       │   ├── exam_alerts.py
│       │   └── live.py
│       └── routers/
│           ├── __init__.py
│           ├── examinees.py
│           ├── enrollment.py
│           ├── exams.py
│           ├── ws.py
│           └── violations.py
└── frontend/
    ├── .env
    ├── vite.config.js
    └── src/
        ├── main.jsx
        ├── App.jsx
        ├── index.css
        ├── api.js
        ├── ws.js
        ├── labels.js
        ├── hooks/useCamera.js
        └── pages/
            ├── ExamineesPage.jsx
            ├── EnrollPage.jsx
            ├── ExamsPage.jsx
            ├── ExamCameraPage.jsx
            ├── MonitorPage.jsx
            └── ReportPage.jsx
```

Commands use **Windows PowerShell** first, with macOS/Linux where they differ. Run every backend
command from `proctoring-demo/backend` with the virtual environment active, and every frontend
command from `proctoring-demo/frontend`. `curl` examples are written for bash (macOS, Linux, or Git
Bash on Windows); on PowerShell call `curl.exe`, or use the interactive docs at
http://localhost:8020/docs.

---

# Part 1. Setup

### Step 1: Install Python, Node and PostgreSQL
**Goal:** the three runtimes, at the versions Marsad uses.
**File:** none (installers)
**Code:**
```bash
# Windows (PowerShell)
winget install Python.Python.3.13
winget install OpenJS.NodeJS.LTS          # Node 22.x
winget install PostgreSQL.PostgreSQL.17   # remember the password you give "postgres"

# macOS (Homebrew)
brew install python@3.13 node@22 postgresql@17
brew services start postgresql@17

# Ubuntu / Debian (PostgreSQL from https://www.postgresql.org/download/linux/ubuntu/)
sudo apt install python3.13 python3.13-venv nodejs npm postgresql-17
```
**Explanation:**
- **Python 3.13 and Node ≥ 22.12** are what Marsad's backend and frontend use
  (`marsad/backend/pyproject.toml`, `marsad/frontend/package.json`).
- **PostgreSQL 17** matches Marsad's `pgvector/pgvector:pg17` image. pgvector is added in Step 2.
- On Windows, add `C:\Program Files\PostgreSQL\17\bin` to PATH so `psql` works in a terminal.

**Run / Test:**
```bash
python --version        # Windows: py -3.13 --version
node --version
psql --version
```
**✅ You should now see:** `Python 3.13.x`, `v22.x.x`, `psql (PostgreSQL) 17.x`.
**⚠️ Common mistakes:**
- `python` is another version: use `py -3.13` on Windows.
- `psql` not recognized: open a new terminal after editing PATH.

---

### Step 2: Install the pgvector extension
**Goal:** the `vector` type and the `<=>` cosine-distance operator in PostgreSQL.
**File:** none (build and install)
**Code:**
```bash
# --- Windows ---  (Visual Studio 2022 Build Tools with "Desktop development with C++", and git)
# Open "x64 Native Tools Command Prompt for VS 2022" AS ADMINISTRATOR (cmd.exe):
set "PGROOT=C:\Program Files\PostgreSQL\17"
cd %TEMP%
git clone --branch v0.8.1 https://github.com/pgvector/pgvector.git
cd pgvector
nmake /F Makefile.win
nmake /F Makefile.win install

# --- macOS ---
brew install pgvector

# --- Ubuntu / Debian ---
sudo apt install postgresql-17-pgvector
```
**Explanation:**
- **pgvector is a C extension** and must be built for *your* PostgreSQL. `PGROOT` tells the
  Windows build where PostgreSQL lives, and the install step copies the files into it, which is
  why it needs an administrator prompt.
- **Installing makes it available.** Each database turns it on with `CREATE EXTENSION vector;`
  (Step 3).
- If you already did this for the attendance demo, skip it: it is per PostgreSQL server, not per
  project.

**Run / Test:**
```bash
psql -U postgres -c "SELECT name, default_version FROM pg_available_extensions WHERE name = 'vector';"
```
**✅ You should now see:** one row, `vector | 0.8.1`.
**⚠️ Common mistakes:**
- `nmake` not recognized: you are not in the x64 Native Tools prompt.
- "Access is denied": the prompt is not elevated.

---

### Step 3: Create the database and its schema
**Goal:** a database `proctoring_demo` with its own examinees, faces, exams and violations.
**File:** `proctoring-demo/database/schema.sql` (create)
**Code:**
```sql
-- proctoring-demo database schema. Run once (Step 3):
--   psql -U postgres -d proctoring_demo -f database/schema.sql
-- Idempotent (IF NOT EXISTS). Marsad keeps its schema in Alembic migrations
-- (marsad/backend/alembic/versions/); this one file is the same idea, much smaller.

CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Examinees: the people who sit exams. Unique name, ignoring case and outer spaces.
CREATE TABLE IF NOT EXISTS examinees (
    id         SERIAL PRIMARY KEY,
    name       TEXT NOT NULL CHECK (length(trim(name)) > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_examinees_name ON examinees (lower(trim(name)));

-- 2. One row per enrollment photo: 512 numbers, never the photo.
--    Mirrors marsad/backend/app/features/enrollment/models/face_embedding.py.
CREATE TABLE IF NOT EXISTS face_embeddings (
    id            SERIAL PRIMARY KEY,
    examinee_id   INTEGER NOT NULL REFERENCES examinees(id) ON DELETE CASCADE,
    embedding     vector(512) NOT NULL,
    model_version VARCHAR(64) NOT NULL,     -- SHA-256 of the weights file that produced it
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_face_embeddings_examinee_model
    ON face_embeddings (examinee_id, model_version);
CREATE INDEX IF NOT EXISTS ix_face_embeddings_embedding_hnsw
    ON face_embeddings USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);

-- 3. Twins: two examinees a person confirmed are different people although their faces are close.
CREATE TABLE IF NOT EXISTS confirmed_distinct_pairs (
    examinee_a_id INTEGER NOT NULL REFERENCES examinees(id) ON DELETE CASCADE,
    examinee_b_id INTEGER NOT NULL REFERENCES examinees(id) ON DELETE CASCADE,
    similarity    REAL NOT NULL,
    reason        TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (examinee_a_id, examinee_b_id),
    CHECK (examinee_a_id < examinee_b_id)
);

-- 4. Exams: one examinee, one sitting. 'verifying' until the examinee is recognised, then
--    'monitoring', then 'ended'. Mirrors exam_sessions (marsad/backend/app/features/proctoring/models/exam_session.py).
CREATE TABLE IF NOT EXISTS exams (
    id                  SERIAL PRIMARY KEY,
    examinee_id         INTEGER NOT NULL REFERENCES examinees(id) ON DELETE CASCADE,
    title               TEXT NOT NULL CHECK (length(trim(title)) > 0),
    status              TEXT NOT NULL DEFAULT 'verifying' CHECK (status IN ('verifying', 'monitoring', 'ended')),
    started_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    verified_at         TIMESTAMPTZ,            -- when the examinee was recognised
    identity_confidence REAL,                   -- the score that verified them
    ended_at            TIMESTAMPTZ,
    alert_email_sent_at TIMESTAMPTZ             -- set once, when the threshold email goes out (Step 30)
);

-- 5. Violations: something worth a person's look, never a verdict.
--    Mirrors proctoring_events (marsad/backend/app/features/proctoring/models/proctoring_event.py).
CREATE TABLE IF NOT EXISTS violations (
    id            SERIAL PRIMARY KEY,
    exam_id       INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    kind          TEXT NOT NULL CHECK (kind IN ('face_not_visible', 'multiple_persons', 'phone_detected', 'wrong_person', 'instructor_flag')),
    confidence    REAL,                         -- the model's score; NULL only for an instructor's flag
    started_at    TIMESTAMPTZ NOT NULL,         -- when the condition BEGAN, not when it was confirmed
    ended_at      TIMESTAMPTZ,
    held_seconds  REAL,                         -- how long it had lasted when it became a violation
    snapshot_key  CHAR(32),                     -- 128 random bits; the file is snapshots/<key>.jpg
    details       JSONB NOT NULL DEFAULT '{}',
    review_status TEXT NOT NULL DEFAULT 'unreviewed' CHECK (review_status IN ('unreviewed', 'confirmed', 'dismissed')),
    reviewed_at   TIMESTAMPTZ,
    note          TEXT,
    -- Human in the loop, in the database itself (Marsad has the same two CHECKs):
    CONSTRAINT model_events_have_confidence CHECK (kind = 'instructor_flag' OR confidence IS NOT NULL),
    CONSTRAINT reviewed_events_have_a_time CHECK (review_status = 'unreviewed' OR reviewed_at IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS ix_violations_exam ON violations (exam_id, started_at);

-- 6. Every email attempt, sent or failed, with the reason (mirrors Marsad's notifications_log).
CREATE TABLE IF NOT EXISTS notifications_log (
    id         SERIAL PRIMARY KEY,
    exam_id    INTEGER NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL CHECK (kind IN ('violation_threshold')),
    recipient  TEXT,
    status     TEXT NOT NULL CHECK (status IN ('pending', 'sent', 'failed')),
    error      TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    sent_at    TIMESTAMPTZ
);
```
**Explanation:**
- **`vector(512)` and `model_version`:** the same two ideas as Marsad. InceptionResnetV1 outputs
  512 numbers, and vectors from different weights are never compared.
- **`exams.status`:** a small state machine. **verifying** means "has the right person sat
  down?", **monitoring** means "watch the checks", and **ended** is final.
- **`violations.started_at` is when the condition began.** A phone visible from 10:03:12 becomes
  a violation at 10:03:15 (after 3 s), but the record says 10:03:12. That is when it happened.
- **`confidence` is required for model events** and **absent for an instructor's flag** (a person
  is not a probability). `reviewed_at` is required once reviewed.
- **`snapshot_key`** is a random name for the JPEG on disk. The database stores the key, never
  the image, which is Marsad's rule for clips.

> Marsad stores no snapshot at all. Its evidence is a short video clip of the flagged moment
> (`marsad/backend/app/features/proctoring/clips/`). A snapshot is a smaller version of the same
> idea. Like a clip, it is personal data: kept on the server, shown only to the instructor, and
> never put in an email.

**Run / Test:**
```bash
cd proctoring-demo
psql -U postgres -c "CREATE DATABASE proctoring_demo;"
psql -U postgres -d proctoring_demo -f database/schema.sql
psql -U postgres -d proctoring_demo -c "\dt"
```
**✅ You should now see:** six tables: `confirmed_distinct_pairs`, `examinees`, `exams`,
`face_embeddings`, `notifications_log`, `violations`.
**⚠️ Common mistakes:**
- `could not open extension control file ... vector.control`: pgvector is not installed for this
  server (Step 2).

---

### Step 4: Create the backend project and install packages
**Goal:** a virtual environment with Marsad's torch, facenet-pytorch, Ultralytics and FastAPI.
**File:** `proctoring-demo/backend/requirements-ml.txt`, `requirements-nodeps.txt`,
`requirements.txt`, `.gitignore` (create)
**Code:**
```text
# proctoring-demo/backend/requirements-ml.txt
# torch from PyTorch's CPU index (as in marsad/backend/requirements-ml.txt). On macOS remove "+cpu".
--index-url https://download.pytorch.org/whl/cpu
--extra-index-url https://pypi.org/simple
torch==2.14.0+cpu
torchvision==0.29.0+cpu
numpy==2.5.2
pillow==12.3.0
requests==2.34.2
tqdm==4.70.1
```
```text
# proctoring-demo/backend/requirements-nodeps.txt
# --no-deps ON PURPOSE: facenet-pytorch 2.6.0 pins torch<2.3 and numpy<2, which do not exist for
# Python 3.13. Its real needs are in requirements-ml.txt (Marsad: marsad/backend/requirements-nodeps.txt).
facenet-pytorch==2.6.0
```
```text
# proctoring-demo/backend/requirements.txt
fastapi==0.141.1
uvicorn[standard]==0.53.0
python-multipart==0.0.32
psycopg[binary]==3.2.10
pgvector==0.5.0
python-dotenv==1.1.1
# YOLO for people and phones: the version in Marsad's working environment
ultralytics==8.4.155
# a local SMTP server that prints emails instead of sending them (Step 29)
aiosmtpd==1.4.6
```
```text
# proctoring-demo/backend/.gitignore
.venv/
__pycache__/
.env
*.pt
*.pth
snapshots/
```
```bash
# Windows PowerShell
cd proctoring-demo\backend
mkdir app, app\ml, app\services, app\routers, scripts
New-Item app\__init__.py, app\ml\__init__.py, app\services\__init__.py, app\routers\__init__.py, scripts\__init__.py -ItemType File
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-ml.txt
pip install --no-deps -r requirements-nodeps.txt
pip install -r requirements.txt

# macOS / Linux
cd proctoring-demo/backend
mkdir -p app/ml app/services app/routers scripts
touch app/__init__.py app/ml/__init__.py app/services/__init__.py app/routers/__init__.py scripts/__init__.py
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements-ml.txt
pip install --no-deps -r requirements-nodeps.txt
pip install -r requirements.txt
```
**Explanation:**
- **The order matters.** Torch is installed first from the CPU index. When Ultralytics then asks
  for `torch>=1.8`, pip sees that 2.14 is already there and keeps it. If you install Ultralytics
  first, pip downloads a ~2 GB CUDA build of torch instead.
- **Ultralytics** brings OpenCV, matplotlib and a few more packages. They are only used inside
  YOLO.
- **`snapshots/`** is git-ignored. It will hold pictures of real people.

**Run / Test:**
```bash
python -c "import torch, facenet_pytorch, ultralytics, fastapi; print(torch.__version__, ultralytics.__version__)"
```
**✅ You should now see:** `2.14.0+cpu 8.4.155`
**⚠️ Common mistakes:**
- `torch.__version__` prints `2.x.x+cu…` (CUDA): Ultralytics was installed before the CPU torch.
  Recreate the venv and follow the order above.
- `pip install facenet-pytorch` without `--no-deps`: it tries to downgrade torch and fails on 3.13.

---

### Step 5: Settings in one place
**Goal:** every threshold, duration and secret comes from `backend/.env`, read by one module.
**File:** `proctoring-demo/backend/app/config.py` (create), `proctoring-demo/backend/.env` (create)
**Code:**
```python
"""Every setting of the proctoring demo, read once from backend/.env.

Mirrors Marsad's app/core/config/ package (proctoring.py, recognition.py, notifications.py), which
uses pydantic-settings. The defaults are Marsad's; each comment names the Marsad setting.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def _text(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _int(name: str, default: int) -> int:
    return int(_text(name) or default)


def _float(name: str, default: float) -> float:
    return float(_text(name) or default)


def _bool(name: str, default: bool) -> bool:
    value = _text(name).lower()
    if not value:
        return default
    return value in ("1", "true", "yes", "on")


def _optional_float(name: str, default: float | None) -> float | None:
    """Absent -> the default; present but empty -> None (switched off); otherwise the number."""
    raw = os.getenv(name)
    if raw is None:
        return default
    return float(raw) if raw.strip() else None


# --- database and web -------------------------------------------------------------------------
DATABASE_URL = _text("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set: put it in proctoring-demo/backend/.env (Step 5)")
CORS_ORIGINS = [origin.strip() for origin in _text("CORS_ORIGINS", "http://localhost:5190").split(",") if origin.strip()]
MAX_FRAME_BYTES = 4 * 1024 * 1024

# --- face models (Marsad: FACE_CHECKPOINT_*, MTCNN_*, INFERENCE_TORCH_THREADS) -------------------
FACE_CHECKPOINT_PATH = _text("FACE_CHECKPOINT_PATH")  # empty = stock VGGFace2 (what Marsad uses)
TORCH_THREADS = _int("TORCH_THREADS", 2)
MTCNN_MIN_PROBABILITY = _float("MTCNN_MIN_PROBABILITY", 0.95)
MTCNN_MIN_FACE_SIZE = _int("MTCNN_MIN_FACE_SIZE", 40)
MTCNN_MARGIN = _int("MTCNN_MARGIN", 20)

# --- identity decision (Marsad: MATCH_*, TWIN_REVIEW_MARGIN) ------------------------------------
MATCH_ACCEPT = _float("MATCH_ACCEPT", 0.47)
MATCH_REVIEW = _float("MATCH_REVIEW", 0.39)
MATCH_MARGIN = _float("MATCH_MARGIN", 0.05)
MATCH_TWO_PHOTO_AGREEMENT = _bool("MATCH_TWO_PHOTO_AGREEMENT", True)
MATCH_AUTO_MARK_LEVEL = _optional_float("MATCH_AUTO_MARK_LEVEL", 0.70)
TWIN_REVIEW_MARGIN = _float("TWIN_REVIEW_MARGIN", 0.10)
if MATCH_REVIEW > MATCH_ACCEPT:
    raise RuntimeError("MATCH_REVIEW must not be above MATCH_ACCEPT")

# --- enrollment (Marsad: ENROLL_*, DUPLICATE_*) --------------------------------------------------
ENROLL_MIN_PHOTOS = _int("ENROLL_MIN_PHOTOS", 3)
ENROLL_MAX_PHOTOS = _int("ENROLL_MAX_PHOTOS", 5)
ENROLL_MAX_PHOTO_BYTES = _int("ENROLL_MAX_PHOTO_BYTES", 8 * 1024 * 1024)
ENROLL_CONSISTENCY = _float("ENROLL_CONSISTENCY", 0.60)
DUPLICATE_SAME_IMAGE_SIMILARITY = _float("DUPLICATE_SAME_IMAGE_SIMILARITY", 0.97)
DUPLICATE_LIKELY_SIMILARITY = _float("DUPLICATE_LIKELY_SIMILARITY", MATCH_ACCEPT)

# --- YOLO (Marsad: YOLO_*) -----------------------------------------------------------------------
YOLO_WEIGHTS = _text("YOLO_WEIGHTS", "yolo11n.pt")
YOLO_IMAGE_SIZE = _int("YOLO_IMAGE_SIZE", 640)
YOLO_PERSON_CONFIDENCE = _float("YOLO_PERSON_CONFIDENCE", 0.35)
YOLO_PHONE_CONFIDENCE = _float("YOLO_PHONE_CONFIDENCE", 0.25)
FACE_IN_PERSON = _float("FACE_IN_PERSON", 0.5)  # Marsad: SeatConfig.face_in_person

# --- how long a condition must last (Marsad: PROCTOR_*; wrong person is the demo's own) ---------
PROCTOR_FACE_NOT_VISIBLE_SECONDS = _float("PROCTOR_FACE_NOT_VISIBLE_SECONDS", 25.0)
PROCTOR_MULTIPLE_PERSONS_SECONDS = _float("PROCTOR_MULTIPLE_PERSONS_SECONDS", 6.0)
PROCTOR_PHONE_SECONDS = _float("PROCTOR_PHONE_SECONDS", 3.0)
PROCTOR_WRONG_PERSON_SECONDS = _float("PROCTOR_WRONG_PERSON_SECONDS", 10.0)
PROCTOR_GAP_TOLERANCE_SECONDS = _float("PROCTOR_GAP_TOLERANCE_SECONDS", 5.0)  # Marsad: WatcherConfig.gap_tolerance
PROCTOR_COOLDOWN_SECONDS = _float("PROCTOR_COOLDOWN_SECONDS", 60.0)
IDENTITY_CHECK_SECONDS = _float("IDENTITY_CHECK_SECONDS", 5.0)

# --- snapshots, the threshold email, SMTP --------------------------------------------------------
SNAPSHOT_DIR = BACKEND_DIR / _text("SNAPSHOT_DIR", "snapshots")
VIOLATION_EMAIL_THRESHOLD = _int("VIOLATION_EMAIL_THRESHOLD", 3)
INSTRUCTOR_EMAIL = _text("INSTRUCTOR_EMAIL")
REPORT_BASE_URL = _text("REPORT_BASE_URL", "http://localhost:5190").rstrip("/")
SMTP_HOST = _text("SMTP_HOST")
SMTP_PORT = _int("SMTP_PORT", 587)
SMTP_STARTTLS = _bool("SMTP_STARTTLS", True)
SMTP_USERNAME = _text("SMTP_USERNAME")
SMTP_PASSWORD = _text("SMTP_PASSWORD")
SMTP_FROM = _text("SMTP_FROM")
```
```env
# proctoring-demo/backend/.env  (never commit this file)
DATABASE_URL=postgresql://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/proctoring_demo
CORS_ORIGINS=http://localhost:5190

# Face model. Empty = stock VGGFace2 (Marsad's choice). The team's checkpoint instead:
# FACE_CHECKPOINT_PATH=C:/path/to/finetuned_facenet_arcface_final.pth
FACE_CHECKPOINT_PATH=
TORCH_THREADS=2

MATCH_ACCEPT=0.47
MATCH_REVIEW=0.39
MATCH_MARGIN=0.05
MATCH_AUTO_MARK_LEVEL=0.70
TWIN_REVIEW_MARGIN=0.10

ENROLL_MIN_PHOTOS=3
ENROLL_MAX_PHOTOS=5

YOLO_WEIGHTS=yolo11n.pt
YOLO_PERSON_CONFIDENCE=0.35
YOLO_PHONE_CONFIDENCE=0.25

# Marsad's durations. While testing you may lower them (e.g. 5 / 3 / 2 / 5) to see events sooner.
PROCTOR_FACE_NOT_VISIBLE_SECONDS=25
PROCTOR_MULTIPLE_PERSONS_SECONDS=6
PROCTOR_PHONE_SECONDS=3
PROCTOR_WRONG_PERSON_SECONDS=10
PROCTOR_GAP_TOLERANCE_SECONDS=5
PROCTOR_COOLDOWN_SECONDS=60
IDENTITY_CHECK_SECONDS=5

VIOLATION_EMAIL_THRESHOLD=3
INSTRUCTOR_EMAIL=instructor@example.com
REPORT_BASE_URL=http://localhost:5190

# Local test SMTP server (Step 29). For Gmail see Step 29.
SMTP_HOST=localhost
SMTP_PORT=1025
SMTP_STARTTLS=false
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=proctoring-demo@localhost
```
**Explanation:**
- **`load_dotenv(BACKEND_DIR / ".env")`** reads the file next to `app/`, wherever Python starts.
- **Every duration is in seconds,** as in Marsad: frame rates vary, so a "number of frames" means
  nothing.
- **`PROCTOR_WRONG_PERSON_SECONDS` and `IDENTITY_CHECK_SECONDS`** are the demo's own (Marsad has no
  wrong-person check during monitoring). Everything else carries Marsad's name and default.
- **`SNAPSHOT_DIR`** is relative to `backend/`, so snapshots land in `backend/snapshots/`, which
  is git-ignored.

**Run / Test:**
```bash
python -c "from app import config; print(config.PROCTOR_PHONE_SECONDS, config.YOLO_PHONE_CONFIDENCE, config.SNAPSHOT_DIR)"
```
**✅ You should now see:** `3.0 0.25 ...\proctoring-demo\backend\snapshots`
**⚠️ Common mistakes:**
- The file saved as `.env.txt` by Windows Explorer: `DATABASE_URL is not set`.

---

### Step 6: Database connections
**Goal:** one helper that opens a connection that understands `vector`.
**File:** `proctoring-demo/backend/app/db.py` (create)
**Code:**
```python
"""Database connections (mirrors marsad/backend/app/core/database/, async SQLAlchemy there).

psycopg 3, synchronous, one short connection per unit of work, rows as dicts.
"""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from app.config import DATABASE_URL


@contextmanager
def get_conn() -> Iterator[psycopg.Connection]:
    """Open a connection; COMMIT if the block finishes, ROLLBACK if it raises, then close."""
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as conn:
        register_vector(conn)  # numpy arrays in and out as pgvector vectors
        yield conn
```
**Explanation:**
- **One `with get_conn()` block is one transaction:** everything inside commits together, or
  nothing does.
- **`register_vector`** fails with "vector type not found" if `CREATE EXTENSION vector` was never
  run in this database, which is a useful early error.

**Run / Test:**
```bash
python
>>> from app.db import get_conn
>>> with get_conn() as conn:
...     print(conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone())
...
>>> exit()
```
**✅ You should now see:** `{'extversion': '0.8.1'}`
**⚠️ Common mistakes:**
- `connection refused`: the PostgreSQL service is not running.

---

### Step 7: The first FastAPI app and a health check
**Goal:** a running API that reaches the database.
**File:** `proctoring-demo/backend/app/main.py` (create)
**Code:**
```python
"""The FastAPI application (mirrors marsad/backend/app/main.py create_app, much smaller)."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.db import get_conn

app = FastAPI(title="Proctoring demo")

# The React app runs on another origin (port 5190), so the browser needs CORS permission.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    with get_conn() as conn:
        row = conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
    return {"status": "ok", "pgvector": row["extversion"] if row else None}
```
**Explanation:**
- **Plain `def` endpoints** run in FastAPI's thread pool, so blocking database and model calls do
  not freeze the server.
- **CORS** lets the page on port 5190 call the API on port 8020.

**Run / Test:**
```bash
uvicorn app.main:app --reload --port 8020
curl http://localhost:8020/health
```
**✅ You should now see:** `{"status":"ok","pgvector":"0.8.1"}`
**⚠️ Common mistakes:**
- Starting uvicorn outside `proctoring-demo/backend`: `No module named 'app'`.

---

# Part 2. The ML models

### Step 8: Load the face models and YOLO
**Goal:** load MTCNN, InceptionResnetV1 and YOLO11n once each, and name the face weights with
their SHA-256.
**File:** `proctoring-demo/backend/app/ml/model.py` (create)
**Code:**
```python
"""Load the face detector, the face embedder and YOLO, each exactly once.

Mirrors marsad/ML/mrsad_ml/runtime/model_loader.py (load once, lazily),
recognition/infrastructure/loading/facenet_weights.py and checkpoint_reader.py (stock or fine-tuned,
strict loading), and proctoring/infrastructure/loading/yolo_weights.py (stock YOLO).
"""

import hashlib
import os
import threading
from dataclasses import dataclass
from pathlib import Path

import torch
from facenet_pytorch import MTCNN, InceptionResnetV1

from app import config

IMAGE_SIZE = 160  # the face crop size InceptionResnetV1 was trained on
EMBEDDING_DIMENSIONS = 512
VGGFACE2_FILE = "20180402-114759-vggface2.pt"
_STATE_DICT_KEYS = ("backbone_state_dict", "state_dict", "model_state_dict")


@dataclass(frozen=True)
class Models:
    detector: MTCNN
    embedder: InceptionResnetV1
    source: str  # "vggface2" or "finetuned"
    model_version: str  # SHA-256 of the weights file; stored next to every vector


_models: Models | None = None
_models_lock = threading.Lock()
_yolo = None
_yolo_lock = threading.Lock()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _torch_home() -> Path:
    """Where facenet-pytorch caches downloads (its own get_torch_home, re-implemented)."""
    default = Path(os.getenv("XDG_CACHE_HOME", str(Path.home() / ".cache"))) / "torch"
    return Path(os.getenv("TORCH_HOME", str(default))).expanduser()


def _load_stock_vggface2() -> tuple[InceptionResnetV1, str]:
    model = InceptionResnetV1(pretrained="vggface2", classify=False)  # ~107 MB, downloaded once
    weights = _torch_home() / "checkpoints" / VGGFACE2_FILE
    if not weights.is_file():
        raise RuntimeError(f"VGGFace2 loaded but {weights} is missing, so no model_version exists")
    return model, file_sha256(weights)


def _load_finetuned(path: Path) -> tuple[InceptionResnetV1, str]:
    if not path.is_file():
        raise RuntimeError(f"FACE_CHECKPOINT_PATH={path} does not exist")
    loaded = torch.load(path, map_location="cpu", weights_only=True)
    state = loaded
    for key in _STATE_DICT_KEYS:
        if isinstance(loaded, dict) and isinstance(loaded.get(key), dict):
            state = loaded[key]
            break
    # Drop the training classifier ("logits.*"): recognition only needs the 512-d embedding.
    state = {name: tensor for name, tensor in state.items() if not name.startswith("logits.")}
    model = InceptionResnetV1(pretrained=None, classify=False)
    model.load_state_dict(state, strict=True)  # never strict=False: it hides a wrong checkpoint
    return model, file_sha256(path)


def load_models() -> Models:
    """The face models: built the first time, the same objects every time after."""
    global _models
    with _models_lock:
        if _models is None:
            torch.set_num_threads(config.TORCH_THREADS)
            detector = MTCNN(
                image_size=IMAGE_SIZE,
                margin=config.MTCNN_MARGIN,
                min_face_size=config.MTCNN_MIN_FACE_SIZE,
                keep_all=True,  # every face in the frame: "two faces" matters in an exam
                post_process=False,  # keep 0..255 pixels; we normalise ourselves (Step 10)
                select_largest=False,
                device=torch.device("cpu"),
            )
            if config.FACE_CHECKPOINT_PATH:
                embedder, version = _load_finetuned(Path(config.FACE_CHECKPOINT_PATH))
                source = "finetuned"
            else:
                embedder, version = _load_stock_vggface2()
                source = "vggface2"
            embedder.eval()
            for parameter in embedder.parameters():
                parameter.requires_grad_(False)
            _models = Models(detector, embedder, source, version)
        return _models


def load_yolo():
    """Stock YOLO11n, pretrained on COCO. A bare name like "yolo11n.pt" is downloaded once
    (about 5.6 MB) into the folder uvicorn was started from."""
    global _yolo
    with _yolo_lock:
        if _yolo is None:
            from ultralytics import YOLO  # a heavy import: done only when proctoring needs it

            _yolo = YOLO(config.YOLO_WEIGHTS)
        return _yolo
```
**Explanation:**
- **Three models, three jobs:**
  - **MTCNN** finds faces. Its weights ship inside `facenet-pytorch`, so there is no download.
  - **InceptionResnetV1** turns a 160×160 face into 512 numbers (stock **VGGFace2** weights,
    downloaded once into `~/.cache/torch/checkpoints/`).
  - **YOLO11n** finds people and phones (COCO's 80 classes, of which we keep two). It is the
    smallest YOLO11 model, so it is fast enough on a CPU.
- **`post_process=False`**: MTCNN would otherwise standardise pixels its own way. The network was
  trained with `(x/255 − 0.5)/0.5`, which we apply in Step 10. Marsad does the same.
- **The fine-tuned checkpoint is optional.** If you have the team's `.pth`, point
  `FACE_CHECKPOINT_PATH` at it.
  - The `logits.*` classifier keys are dropped, then the file is loaded with `strict=True`:
    `strict=False` would quietly accept the wrong network.
  - Changing the weights changes `model_version`, so you must enroll again.
- **YOLOv8 instead?** Set `YOLO_WEIGHTS=yolov8n.pt`. The code is identical, because Ultralytics
  loads both. Marsad uses YOLO11n.
- **The locks** make sure two requests at startup never load the same model twice.

**Run / Test:**
```bash
python -c "from app.ml.model import load_models, load_yolo; m = load_models(); y = load_yolo(); print(m.source, m.model_version[:16], y.names[0], '|', y.names[67])"
```
**✅ You should now see:** download progress the first time, then
`vggface2 281cebca8662831a person | cell phone`, and a file `yolo11n.pt` in `backend/`.
**⚠️ Common mistakes:**
- The VGGFace2 download fails: get
  `https://github.com/timesler/facenet-pytorch/releases/download/v2.2.9/20180402-114759-vggface2.pt`
  with a browser and put it in `C:\Users\<you>\.cache\torch\checkpoints\` (`~/.cache/torch/checkpoints/`).
- The YOLO download fails: get `https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt`
  and put it in `backend/`.

---

### Step 9: Box geometry
**Goal:** the three bits of box arithmetic every check needs: area, overlap, and how much of one
box lies inside another.
**File:** `proctoring-demo/backend/app/ml/geometry.py` (create)
**Code:**
```python
"""Box geometry, pure arithmetic on (x1, y1, x2, y2) in pixels.

Mirrors marsad/ML/mrsad_ml/proctoring/domain/box_geometry.py (area, intersection, containment).
"""

Box = tuple[float, float, float, float]  # x1, y1 (top-left), x2, y2 (bottom-right)


def area(box: Box) -> float:
    return float(max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1]))


def intersection(a: Box, b: Box) -> float:
    """The area the two boxes share."""
    return area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def containment(inner: Box, outer: Box) -> float:
    """How much of `inner` lies inside `outer`, from 0 to 1.

    Used rather than IoU when the two boxes are different kinds of thing (a face inside a person):
    IoU would punish the size difference and hide a real overlap.
    """
    small = area(inner)
    return intersection(inner, outer) / small if small > 0 else 0.0
```
**Explanation:**
- **Containment vs IoU.** A face box is tiny compared with a person box. IoU (intersection over
  union) of a face *fully inside* a person is still small, perhaps 0.05, because the union is the
  whole person. Containment asks the right question: "is the face inside this person?", and gives
  1.0.
- **`max(0.0, ...)`** makes non-overlapping boxes have zero intersection instead of a negative area.

**Run / Test:**
```bash
python -c "from app.ml.geometry import area, containment; print(area((0, 0, 10, 20)), containment((10, 10, 20, 20), (0, 0, 15, 100)), containment((10, 10, 20, 20), (0, 0, 100, 100)), containment((10, 10, 20, 20), (50, 50, 60, 60)))"
```
**✅ You should now see:** `200.0 0.5 1.0 0.0`
- half of the face is inside the first box;
- all of it is inside the second;
- none of it is inside the third.

**⚠️ Common mistakes:**
- Mixing box formats: YOLO and MTCNN both give `(x1, y1, x2, y2)` here, *not* `(x, y, width, height)`.

---

### Step 10: Faces in a frame
**Goal:** find every face with its box, probability and five landmarks, and embed them only
when asked.
**File:** `proctoring-demo/backend/app/ml/faces.py` (create)
**Code:**
```python
"""Image bytes in; every face's box, probability, landmarks and (optionally) 512-d vector out.

Mirrors marsad/ML/mrsad_ml/recognition/infrastructure/inference/mtcnn_face_detector.py,
rules/face_filter.py, preprocessing/pixel_normalisation.py and inference/facenet_embedder.py.
`embed=False` mirrors Marsad's exam monitoring, which needs to know a face is THERE, not whose it is.
"""

import io
import threading
from dataclasses import dataclass

import numpy as np
import torch
from PIL import Image, UnidentifiedImageError

from app import config
from app.ml.geometry import Box
from app.ml.model import EMBEDDING_DIMENSIONS, IMAGE_SIZE, load_models

Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse "decompression bomb" images
_inference_lock = threading.Lock()


class BadImageError(ValueError):
    """The bytes are not an image PIL can read."""


@dataclass(frozen=True)
class Face:
    box: Box
    probability: float
    landmarks: tuple[tuple[float, float], ...]  # left eye, right eye, nose, mouth left, mouth right
    embedding: np.ndarray | None  # shape (512,), length 1; None when embed=False


def decode_image(data: bytes) -> Image.Image:
    """Bytes -> RGB image, or BadImageError. Nothing is written to disk here."""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise BadImageError("not a readable image") from exc
    return image.convert("RGB")


def keeps_face(probability: float | None, box) -> bool:
    width = box[2] - box[0]
    height = box[3] - box[1]
    return (
        probability is not None
        and probability >= config.MTCNN_MIN_PROBABILITY
        and width >= config.MTCNN_MIN_FACE_SIZE
        and height >= config.MTCNN_MIN_FACE_SIZE
    )


def normalise(crops: torch.Tensor) -> torch.Tensor:
    """0..255 -> -1..1, exactly as the network was trained: (x/255 - 0.5) / 0.5."""
    return (crops / 255.0 - 0.5) / 0.5


def find_faces(image: Image.Image, *, embed: bool) -> list[Face]:
    """Every face that clears the probability and size bars, most confident first."""
    models = load_models()
    with _inference_lock, torch.inference_mode():
        boxes, probabilities, points = models.detector.detect(image, landmarks=True)
        if boxes is None:
            return []
        keep = [index for index, p in enumerate(probabilities) if keeps_face(p, boxes[index])]
        if not keep:
            return []
        vectors = None
        if embed:
            crops = models.detector.extract(image, boxes[keep], save_path=None)  # (K, 3, 160, 160), 0..255
            if crops.ndim == 3:
                crops = crops.unsqueeze(0)
            if tuple(crops.shape[1:]) != (3, IMAGE_SIZE, IMAGE_SIZE):
                raise RuntimeError(f"unexpected crop shape {tuple(crops.shape)}")
            vectors = models.embedder(normalise(crops))  # (K, 512) in one forward pass
            vectors = torch.nn.functional.normalize(vectors, p=2, dim=1)  # each row length 1
    faces = [
        Face(
            box=tuple(float(value) for value in boxes[index]),
            probability=float(probabilities[index]),
            landmarks=tuple((float(x), float(y)) for x, y in points[index]),
            embedding=None if vectors is None else vectors[position].numpy().astype(np.float32),
        )
        for position, index in enumerate(keep)
    ]
    if embed and any(face.embedding.shape != (EMBEDDING_DIMENSIONS,) for face in faces):
        raise RuntimeError("the model returned an unexpected embedding size")
    return sorted(faces, key=lambda face: face.probability, reverse=True)
```
**Explanation:**
- **`detect(image, landmarks=True)`** returns, in the same pass:
  - boxes `(N, 4)`;
  - probabilities `(N,)`;
  - five landmarks per face `(N, 5, 2)`.

  We keep the landmarks: the [Practice exercises](#practice-exercises) use them for a "looking
  away" check.
- **`embed=False` skips the expensive part.** Cropping and the network are the slow steps. During
  monitoring the checks only need face *boxes*. Marsad found that embedding every face of a full
  hall roughly halves the frame rate.
- **The shapes** when embedding: crops `(K, 3, 160, 160)`, values 0..255 → normalised to −1..1 →
  network → `(K, 512)` → L2-normalised. Each vector has length 1, so a dot product is a cosine
  similarity.

**Run / Test:** with a photo of yourself, `me.jpg`:
```bash
python -c "from app.ml.faces import decode_image, find_faces; img = decode_image(open('me.jpg', 'rb').read()); a = find_faces(img, embed=False); b = find_faces(img, embed=True); print(len(a), a[0].embedding, len(a[0].landmarks), b[0].embedding.shape, round(float((b[0].embedding ** 2).sum()), 4))"
```
**✅ You should now see:** `1 None 5 (512,) 1.0`: one face, no vector when `embed=False`, five
landmarks, and a unit-length vector when `embed=True`.
**⚠️ Common mistakes:**
- `IndexError`: no face found. Use a clear, front-facing photo with the face larger than 40 px.

---

### Step 11: People and phones with YOLO
**Goal:** the people and the phones in one frame; everything else YOLO sees is dropped.
**File:** `proctoring-demo/backend/app/ml/objects.py` (create)
**Code:**
```python
"""People and phones in one frame with stock YOLO.

Mirrors marsad/ML/mrsad_ml/proctoring/infrastructure/inference/yolo_object_detector.py and
rules/detection_classes.py (people_and_phones). COCO class ids are facts about the weights, not settings.
"""

import threading
from dataclasses import dataclass

from PIL import Image

from app import config
from app.ml.geometry import Box
from app.ml.model import load_yolo

PERSON_CLASS = 0  # COCO "person"
PHONE_CLASS = 67  # COCO "cell phone"
_predict_lock = threading.Lock()  # Ultralytics models are not safe to call from two threads at once


@dataclass(frozen=True)
class Detection:
    box: Box
    confidence: float


@dataclass(frozen=True)
class Objects:
    people: list[Detection]
    phones: list[Detection]


def detect_objects(image: Image.Image) -> Objects:
    model = load_yolo()
    with _predict_lock:
        # A PIL image is passed as is: Ultralytics converts it itself. (A numpy array would be read
        # as BGR, OpenCV's channel order, and an RGB array would have its colours swapped.)
        results = model.predict(
            image,
            imgsz=config.YOLO_IMAGE_SIZE,
            # one call, at the lower of the two bars; each class is filtered at its own bar below
            conf=min(config.YOLO_PERSON_CONFIDENCE, config.YOLO_PHONE_CONFIDENCE),
            classes=[PERSON_CLASS, PHONE_CLASS],
            verbose=False,  # otherwise Ultralytics prints a line per frame
        )
    people: list[Detection] = []
    phones: list[Detection] = []
    for result in results:
        boxes = result.boxes
        if boxes is None:
            continue
        for xyxy, confidence, cls in zip(boxes.xyxy.tolist(), boxes.conf.tolist(), boxes.cls.tolist(), strict=True):
            box = tuple(float(value) for value in xyxy)
            if int(cls) == PERSON_CLASS and confidence >= config.YOLO_PERSON_CONFIDENCE:
                people.append(Detection(box, float(confidence)))
            elif int(cls) == PHONE_CLASS and confidence >= config.YOLO_PHONE_CONFIDENCE:
                phones.append(Detection(box, float(confidence)))
    return Objects(people, phones)
```
**Explanation:**
- **YOLO** ("You Only Look Once") predicts boxes and classes for the whole image in one forward
  pass.
  - `results[0].boxes` holds `xyxy` (N×4 pixel boxes), `conf` (N confidences) and `cls` (N class ids).
  - `.tolist()` turns the tensors into plain Python numbers.
- **`classes=[0, 67]`** tells YOLO to keep only people and phones, which is faster and avoids
  "dog" or "laptop" noise.
- **Two confidence bars, as in Marsad:** people at 0.35 and phones at **0.25**. A phone in a hand
  is small and partly hidden, so its scores run lower; a person is big and obvious.
- **The person count is the multiple-persons check.** Two person boxes in an exam frame mean
  someone else is there.

**Run / Test:** take a photo of yourself holding a phone up (`phone.jpg`), and one with two
people (`two.jpg`):
```bash
python -c "from app.ml.faces import decode_image; from app.ml.objects import detect_objects; [print(name, len(o.people), 'people', len(o.phones), 'phones', [round(p.confidence, 2) for p in o.phones]) for name in ('phone.jpg', 'two.jpg') for o in [detect_objects(decode_image(open(name, 'rb').read()))]]"
```
**✅ You should now see:** something like `phone.jpg 1 people 1 phones [0.71]` and
`two.jpg 2 people 0 phones []`.
**⚠️ Common mistakes:**
- The phone is not found: hold it upright with the screen or the back towards the camera. Flat
  in the palm, it is a thin rectangle YOLO rarely recognises. That is a real limitation of stock
  YOLO and the reason the threshold is low.

---

# Part 3. Examinees and enrollment

### Step 12: The examinees endpoints
**Goal:** register an examinee with a unique name, list them with their enrollment status.
**File:** `proctoring-demo/backend/app/routers/examinees.py` (create), `proctoring-demo/backend/app/main.py` (edit)
**Code:**
```python
"""Examinees: register one, list them all, read one."""

import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import get_conn
from app.ml.model import load_models

router = APIRouter(tags=["examinees"])


class ExamineeIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


# Photos are counted for the CURRENT model_version only; others are stale and can never match.
_EXAMINEE_QUERY = """
    SELECT x.id, x.name, x.created_at,
           COUNT(e.id) FILTER (WHERE e.model_version = %(model_version)s) AS photos,
           COUNT(e.id) FILTER (WHERE e.model_version <> %(model_version)s) AS stale_photos,
           (SELECT COUNT(*) FROM exams m WHERE m.examinee_id = x.id) AS exams
    FROM examinees x
    LEFT JOIN face_embeddings e ON e.examinee_id = x.id
"""


def _with_enrolled(row: dict) -> dict:
    return {**row, "enrolled": row["photos"] > 0}


@router.post("/examinees", status_code=201)
def create_examinee(body: ExamineeIn) -> dict:
    name = " ".join(body.name.split())  # trim and collapse spaces
    if not name:
        raise HTTPException(422, "The name is blank")
    try:
        with get_conn() as conn:
            row = conn.execute(
                "INSERT INTO examinees (name) VALUES (%s) RETURNING id, name, created_at", (name,)
            ).fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, f"An examinee called {name!r} already exists") from None
    return row


@router.get("/examinees")
def list_examinees() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            _EXAMINEE_QUERY + " GROUP BY x.id ORDER BY lower(x.name)",
            {"model_version": load_models().model_version},
        ).fetchall()
    return [_with_enrolled(row) for row in rows]


@router.get("/examinees/{examinee_id}")
def get_examinee(examinee_id: int) -> dict:
    with get_conn() as conn:
        row = conn.execute(
            _EXAMINEE_QUERY + " WHERE x.id = %(examinee_id)s GROUP BY x.id",
            {"model_version": load_models().model_version, "examinee_id": examinee_id},
        ).fetchone()
    if row is None:
        raise HTTPException(404, "No such examinee")
    return _with_enrolled(row)
```
```python
"""The FastAPI application (mirrors marsad/backend/app/main.py create_app, much smaller)."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app import config
from app.db import get_conn
from app.ml.model import load_models, load_yolo
from app.routers import examinees

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load every model before the first frame (Marsad: INFERENCE_WARMUP), so a missing file shows
    # up at startup, not when an exam has already begun.
    models = await run_in_threadpool(load_models)
    await run_in_threadpool(load_yolo)
    logger.info("face model %s, model_version %s; YOLO %s", models.source, models.model_version[:16], config.YOLO_WEIGHTS)
    yield


app = FastAPI(title="Proctoring demo", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(examinees.router)


@app.get("/health")
def health() -> dict:
    models = load_models()
    with get_conn() as conn:
        row = conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
    return {
        "status": "ok",
        "pgvector": row["extversion"] if row else None,
        "face_model": models.source,
        "model_version": models.model_version[:16],
        "yolo": config.YOLO_WEIGHTS,
    }
```
**Explanation:**
- **The unique name is enforced by the database** (the index on `lower(trim(name))` of Step 3).
  The `UniqueViolation` becomes a clear 409.
- **`exams`** counts the examinee's exams. It is 0 until Part 5 and shows that the tables already
  exist.
- **`lifespan`** loads both the face models and YOLO at startup, so the first exam frame is not
  the one that waits for 100 MB of weights.

**Run / Test:**
```bash
curl -X POST http://localhost:8020/examinees -H "Content-Type: application/json" -d '{"name": "Lea Mansour"}'
curl -X POST http://localhost:8020/examinees -H "Content-Type: application/json" -d '{"name": " lea  mansour"}'
curl http://localhost:8020/examinees
```
**✅ You should now see:**
- `201` with `{"id":1,"name":"Lea Mansour",...}`;
- `409` for the second;
- the list with `"photos":0,"exams":0,"enrolled":false`.

**⚠️ Common mistakes:**
- The first request after starting is slow: the models load in `lifespan`. Wait for
  `Application startup complete` in the uvicorn log.

---

### Step 13: The identity decision
**Goal:** accept, review or reject one face against the enrolled examinees, exactly as Marsad's
`decide` does.
**File:** `proctoring-demo/backend/app/ml/matching.py` (create)
**Code:**
```python
"""The identity decision for one face: accept, review or reject.

Mirrors marsad/ML/mrsad_ml/recognition/rules/match_rule.py (decide). Pure logic: no torch, no database.
"""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    """One examinee's score for one face: the similarity of their closest enrollment photo."""

    examinee_id: int
    name: str
    similarity: float


@dataclass(frozen=True)
class Decision:
    outcome: str  # "accept" | "review" | "reject"
    examinee_id: int | None
    name: str | None
    similarity: float
    runner_up: float | None
    reason: str


def decide(candidates: Iterable[Candidate], *, accept: float, review: float, margin: float) -> Decision:
    """Accept: >= accept AND `margin` ahead of the runner-up. Review: >= review. Reject: lower."""
    ranked = sorted(candidates, key=lambda candidate: candidate.similarity, reverse=True)
    if not ranked:
        return Decision("reject", None, None, 0.0, None, "nobody is enrolled")
    best = ranked[0]
    runner_up = ranked[1].similarity if len(ranked) > 1 else None
    clear = runner_up is None or best.similarity - runner_up >= margin
    if best.similarity >= accept and clear:
        return Decision("accept", best.examinee_id, best.name, best.similarity, runner_up, "above accept with a clear lead")
    if best.similarity >= review:
        why = "runner-up too close" if best.similarity >= accept else "between review and accept"
        return Decision("review", best.examinee_id, best.name, best.similarity, runner_up, why)
    return Decision("reject", None, None, best.similarity, runner_up, "below review")
```
**Explanation:**
- **The same three outcomes as Marsad:**
  - **accept** (≥ 0.47 with a lead of ≥ 0.05 over the next person);
  - **review** (≥ 0.39, or a high score with a too-close runner-up);
  - **reject**.
- **Why compare against *everyone*, not only the expected examinee?** To answer "is this Lea?"
  properly you also need to know whether the face looks *more* like someone else. A face at 0.50
  for Lea but 0.72 for Maya is Maya. Comparing with Lea alone would accept it.
- **The margin is the first look-alike defence:** best 0.52 and runner-up 0.50 is a review, never
  a coin flip.

**Run / Test:**
```bash
python -c "from app.ml.matching import Candidate as C, decide; t = dict(accept=0.47, review=0.39, margin=0.05); print(decide([C(1, 'Lea', 0.62), C(2, 'Maya', 0.31)], **t).outcome, decide([C(1, 'Lea', 0.52), C(2, 'Maya', 0.50)], **t).reason, decide([C(1, 'Lea', 0.42)], **t).outcome, decide([], **t).outcome)"
```
**✅ You should now see:** `accept runner-up too close review reject`
**⚠️ Common mistakes:**
- Forgetting the margin: two look-alike examinees would swap from frame to frame.

---

### Step 14: The look-alike rules
**Goal:** Marsad's twin rule, two-photo agreement and auto-mark level, as pure functions.
**File:** `proctoring-demo/backend/app/ml/twins.py` (create)
**Code:**
```python
"""Marsad's look-alike rules, as pure functions (no database, no torch).

Mirrors marsad/ML/mrsad_ml/recognition/rules/twin_rule.py (review_confirmed_twins),
photo_agreement.py (two_best_mean, require_agreement) and auto_mark_level.py.
Each rule can only make a decision MORE cautious (accept -> review, review -> reject).
"""

from collections.abc import Sequence
from dataclasses import replace

from app.ml.matching import Decision


def review_confirmed_twins(decision: Decision, *, confirmed_distinct: bool, margin: float) -> Decision:
    """Confirmed twins whose scores are within `margin` of each other: a person decides."""
    if (
        decision.outcome != "accept"
        or not confirmed_distinct
        or decision.runner_up is None
        or decision.similarity - decision.runner_up >= margin
    ):
        return decision
    return replace(decision, outcome="review", reason="confirmed twins, too close to tell apart")


def two_best_mean(similarities: Sequence[float]) -> float:
    """The mean of the two highest similarities; with one photo, that photo's similarity."""
    if not similarities:
        raise ValueError("an examinee has at least one photo")
    best = sorted(similarities, reverse=True)[:2]
    return sum(best) / len(best)


def require_agreement(decision: Decision, agreement: float | None, *, accept: float, review: float) -> Decision:
    """Hold the decision to the thresholds a second time, on its examinee's two-best-photo mean."""
    if decision.outcome == "reject" or agreement is None:
        return decision
    if agreement < review:
        return replace(
            decision, outcome="reject", examinee_id=None, name=None,
            reason=f"only one photo agrees (two-photo mean {agreement:.2f})",
        )
    if decision.outcome == "accept" and agreement < accept:
        return replace(decision, outcome="review", reason=f"two-photo mean {agreement:.2f} below accept")
    return decision


def require_auto_mark_level(decision: Decision, level: float | None) -> Decision:
    """An accept below the level is only a review. level=None switches it off."""
    if level is None or decision.outcome != "accept" or decision.similarity >= level:
        return decision
    return replace(decision, outcome="review", reason=f"below the auto-mark level {level:.2f}")
```
**Explanation:**
- **The twin rule:** for two examinees a person *confirmed* are different people (Step 16 creates
  that confirmation), a lead below 0.10 is not enough. The model cannot reliably tell identical
  twins apart, so the identity becomes "uncertain" and nobody is accused.
- **Two-photo agreement:** a stranger who happens to resemble *one* enrollment photo does not pass
  unless the examinee's **two** best photos agree on average.
- **The auto-mark level (0.70):** a weak accept is not trusted to *verify* an examinee. Marsad
  applies the same level to exam arrivals (`live_proctoring_service._recognise_arrivals`).

> Marsad applies the twin rule in attendance only. Its exam arrivals run `decide`, two-photo
> agreement and the level (`marsad/backend/app/features/proctoring/services/live_proctoring_service.py`).
> The demo applies all three rules to identity, because a wrong-person check without the twin rule
> would accuse a twin.

**Run / Test:**
```bash
python -c "from app.ml.matching import Decision as D; from app.ml.twins import *; a = D('accept', 1, 'Lea', 0.66, 0.60, ''); print(review_confirmed_twins(a, confirmed_distinct=True, margin=0.10).outcome, review_confirmed_twins(a, confirmed_distinct=False, margin=0.10).outcome, round(two_best_mean([0.66, 0.41, 0.35]), 3), require_agreement(a, 0.43, accept=0.47, review=0.39).outcome, require_agreement(a, 0.30, accept=0.47, review=0.39).outcome, require_auto_mark_level(a, 0.70).outcome)"
```
**✅ You should now see:** `review accept 0.535 review reject review`
**⚠️ Common mistakes:**
- Mutating a frozen `Decision` (`decision.outcome = ...`) raises `FrozenInstanceError`. Use
  `dataclasses.replace`.

---

### Step 15: Every pgvector query in one module
**Goal:** the searches identity and enrollment need: the best two examinees for a face, one
examinee's photo scores, the twins lookup, and look-alikes.
**File:** `proctoring-demo/backend/app/services/face_search.py` (create)
**Code:**
```python
"""Every pgvector query of the demo.

Mirrors marsad/backend/app/features/enrollment/repositories/embedding_repository.py
(best_per_student, best_photo_similarities) and confirmed_pair_repository.py.
`<=>` is pgvector's cosine DISTANCE: 1 - cosine similarity.
"""

import numpy as np
import psycopg

from app.ml.matching import Candidate


def top_candidates(
    conn: psycopg.Connection,
    embedding: np.ndarray,
    *,
    model_version: str,
    limit: int | None = 2,
    exclude_examinee_id: int | None = None,
    min_similarity: float | None = None,
) -> list[Candidate]:
    """The closest examinees to one face: one score per examinee (their closest photo), best first."""
    rows = conn.execute(
        """
        SELECT x.id AS examinee_id,
               x.name,
               1 - MIN(e.embedding <=> %(face)s) AS similarity
        FROM face_embeddings e
        JOIN examinees x ON x.id = e.examinee_id
        WHERE e.model_version = %(model_version)s
          AND (%(exclude)s::int IS NULL OR x.id <> %(exclude)s::int)
        GROUP BY x.id, x.name
        HAVING %(min_similarity)s::float8 IS NULL
            OR 1 - MIN(e.embedding <=> %(face)s) >= %(min_similarity)s::float8
        ORDER BY similarity DESC
        LIMIT %(limit)s
        """,
        {
            "face": embedding,
            "model_version": model_version,
            "exclude": exclude_examinee_id,
            "min_similarity": min_similarity,
            "limit": limit,
        },
    ).fetchall()
    return [Candidate(row["examinee_id"], row["name"], float(row["similarity"])) for row in rows]


def photo_similarities(
    conn: psycopg.Connection, examinee_id: int, embedding: np.ndarray, *, model_version: str, limit: int = 2
) -> list[float]:
    """One examinee's `limit` most similar photos to this face, most similar first."""
    rows = conn.execute(
        """
        SELECT 1 - (embedding <=> %(face)s) AS similarity
        FROM face_embeddings
        WHERE examinee_id = %(examinee_id)s AND model_version = %(model_version)s
        ORDER BY embedding <=> %(face)s
        LIMIT %(limit)s
        """,
        {"face": embedding, "examinee_id": examinee_id, "model_version": model_version, "limit": limit},
    ).fetchall()
    return [float(row["similarity"]) for row in rows]


def are_confirmed_distinct(conn: psycopg.Connection, first: int, second: int) -> bool:
    a, b = sorted((first, second))  # pairs are stored smallest id first
    row = conn.execute(
        "SELECT 1 FROM confirmed_distinct_pairs WHERE examinee_a_id = %s AND examinee_b_id = %s", (a, b)
    ).fetchone()
    return row is not None


def look_alikes(
    conn: psycopg.Connection,
    vectors: list[np.ndarray],
    *,
    examinee_id: int,
    model_version: str,
    min_similarity: float,
) -> list[Candidate]:
    """Every OTHER examinee at least `min_similarity` close to any of these vectors, closest first."""
    closest: dict[int, Candidate] = {}
    for vector in vectors:
        for candidate in top_candidates(
            conn, vector, model_version=model_version, limit=None,
            exclude_examinee_id=examinee_id, min_similarity=min_similarity,
        ):
            known = closest.get(candidate.examinee_id)
            if known is None or candidate.similarity > known.similarity:
                closest[candidate.examinee_id] = candidate
    return sorted(closest.values(), key=lambda candidate: candidate.similarity, reverse=True)
```
**Explanation:**
- **`MIN(distance) ... GROUP BY examinee`**: each examinee's **closest** photo, which is Marsad's
  `MATCH_COMBINE=max`. `1 − MIN(distance)` turns it back into a similarity.
- **`WHERE model_version = ...`**: vectors from different weights are never compared.
- **`LIMIT 2`**: the best and the runner-up are all `decide` needs. `limit=None` means `LIMIT NULL`,
  which PostgreSQL reads as "no limit" (used for look-alikes).
- **`%(name)s::int IS NULL OR ...`** is an optional filter in SQL. The casts tell PostgreSQL the
  type of a parameter that might be NULL.
- **The HNSW index is not used** by the GROUP BY query. An exact scan over tens of examinees is
  fast and always right, which is Marsad's choice as well.

**Run / Test:** nobody is enrolled yet, so the search is empty. Check that it runs:
```bash
python
>>> import numpy as np
>>> from app.db import get_conn
>>> from app.ml.model import load_models
>>> from app.services.face_search import top_candidates
>>> with get_conn() as conn:
...     print(top_candidates(conn, np.ones(512, dtype=np.float32) / np.sqrt(512), model_version=load_models().model_version))
...
>>> exit()
```
**✅ You should now see:** `[]` (no enrolled examinees yet, and no error).
**⚠️ Common mistakes:**
- `could not determine data type of parameter`: a missing `::int` / `::float8` cast on a parameter
  that can be `None`.

---

### Step 16: The enrollment endpoint
**Goal:** 3–5 photos of one examinee in; stored vectors out, or a refusal and nothing stored,
including Marsad's "one face, one identity" check, which creates twin pairs.
**File:** `proctoring-demo/backend/app/services/enrollment.py` (create), `proctoring-demo/backend/app/routers/enrollment.py` (create), `proctoring-demo/backend/app/main.py` (edit)
**Code:**
```python
"""Biometric enrollment: 3-5 photos of one examinee -> stored vectors, or a refusal and nothing stored.

Mirrors marsad/backend/app/features/enrollment/services/enrollment_service.py (enroll_student) and
duplicate_service.py (find_duplicates, resolve): "one face, one identity".
"""

import numpy as np
import psycopg

from app import config
from app.db import get_conn
from app.ml.faces import BadImageError, decode_image, find_faces
from app.ml.matching import Candidate
from app.ml.model import load_models
from app.services.face_search import look_alikes

ENROLLMENT_LOCK = 4343  # any fixed number: one enrollment at a time runs the check and the save


class EnrollmentError(Exception):
    """A refusal the person enrolling can act on: an HTTP status, a code, a message, details."""

    def __init__(self, status: int, code: str, message: str, details: object = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def weakest_pair(vectors: list[np.ndarray]) -> float:
    """The lowest similarity between any two photos of the batch (1.0 for a single photo)."""
    scores = [float(vectors[i] @ vectors[j]) for i in range(len(vectors)) for j in range(i + 1, len(vectors))]
    return min(scores, default=1.0)


def photo_vectors(photos: list[bytes]) -> list[np.ndarray]:
    """One vector per photo, or EnrollmentError naming every bad photo by its index."""
    vectors: list[np.ndarray] = []
    problems: list[dict] = []
    for index, data in enumerate(photos):
        if len(data) > config.ENROLL_MAX_PHOTO_BYTES:
            problems.append({"photo": index, "problem": "too_large"})
            continue
        try:
            faces = find_faces(decode_image(data), embed=True)
        except BadImageError:
            problems.append({"photo": index, "problem": "not_an_image"})
            continue
        if not faces:
            problems.append({"photo": index, "problem": "no_face"})
        elif len(faces) > 1:
            problems.append({"photo": index, "problem": "several_faces"})
        else:
            vectors.append(faces[0].embedding)
    if problems:
        raise EnrollmentError(422, "photos_rejected", "Some photos cannot be used", problems)
    return vectors


def require_examinee(examinee_id: int) -> dict:
    with get_conn() as conn:
        examinee = conn.execute("SELECT id, name FROM examinees WHERE id = %s", (examinee_id,)).fetchone()
    if examinee is None:
        raise EnrollmentError(404, "examinee_not_found", "No such examinee")
    return examinee


def confirmed_partners(conn: psycopg.Connection, examinee_id: int) -> set[int]:
    """Examinees already confirmed as different people from this one."""
    rows = conn.execute(
        """
        SELECT CASE WHEN examinee_a_id = %(id)s THEN examinee_b_id ELSE examinee_a_id END AS other
        FROM confirmed_distinct_pairs
        WHERE examinee_a_id = %(id)s OR examinee_b_id = %(id)s
        """,
        {"id": examinee_id},
    ).fetchall()
    return {row["other"] for row in rows}


def _public(matches: list[Candidate]) -> list[dict]:
    """What the page may show about a look-alike: who, and how close. Never a vector."""
    return [{"examinee_id": m.examinee_id, "name": m.name, "similarity": round(m.similarity, 3)} for m in matches]


def enroll_examinee(
    examinee_id: int,
    photos: list[bytes],
    *,
    confirm_distinct_from: list[int] | None = None,
    distinct_reason: str | None = None,
) -> dict:
    """Replace the examinee's vectors with these photos' vectors, or refuse and change nothing."""
    examinee = require_examinee(examinee_id)
    if not config.ENROLL_MIN_PHOTOS <= len(photos) <= config.ENROLL_MAX_PHOTOS:
        raise EnrollmentError(
            422, "wrong_photo_count",
            f"Enrollment needs {config.ENROLL_MIN_PHOTOS} to {config.ENROLL_MAX_PHOTOS} photos; {len(photos)} were sent",
        )
    vectors = photo_vectors(photos)
    consistency = weakest_pair(vectors)
    if consistency < config.ENROLL_CONSISTENCY:
        raise EnrollmentError(
            422, "inconsistent_photos",
            f"These photos do not seem to show the same person (weakest pair {consistency:.2f}, "
            f"minimum {config.ENROLL_CONSISTENCY:.2f}). Retake them, one person per photo.",
        )
    model_version = load_models().model_version
    confirmed_now = set(confirm_distinct_from or [])
    reason = (distinct_reason or "").strip()

    with get_conn() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (ENROLLMENT_LOCK,))  # released at COMMIT/ROLLBACK
        matches = look_alikes(
            conn, vectors, examinee_id=examinee_id, model_version=model_version,
            min_similarity=config.DUPLICATE_LIKELY_SIMILARITY,
        )
        same_image = [m for m in matches if m.similarity >= config.DUPLICATE_SAME_IMAGE_SIMILARITY]
        if same_image:
            raise EnrollmentError(
                409, "same_image",
                "These photos are (almost) identical to another examinee's. A photo can stand for one person only.",
                {"matches": _public(same_image)},
            )
        already = confirmed_partners(conn, examinee_id)
        new_matches = [m for m in matches if m.examinee_id not in already]
        unconfirmed = [m for m in new_matches if m.examinee_id not in confirmed_now]
        if unconfirmed:
            raise EnrollmentError(
                409, "look_alike",
                "These photos look like other examinees. Confirm each is a different person, and say why.",
                {"matches": _public(new_matches)},
            )
        if new_matches and not reason:
            raise EnrollmentError(422, "reason_required", "Say why these examinees are different people")
        for match in new_matches:
            first, second = sorted((examinee_id, match.examinee_id))
            conn.execute(
                """
                INSERT INTO confirmed_distinct_pairs (examinee_a_id, examinee_b_id, similarity, reason)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (examinee_a_id, examinee_b_id)
                DO UPDATE SET similarity = EXCLUDED.similarity, reason = EXCLUDED.reason
                """,
                (first, second, match.similarity, reason),
            )
        conn.execute("DELETE FROM face_embeddings WHERE examinee_id = %s", (examinee_id,))
        for vector in vectors:
            conn.execute(
                "INSERT INTO face_embeddings (examinee_id, embedding, model_version) VALUES (%s, %s, %s)",
                (examinee_id, vector, model_version),
            )

    return {
        "examinee_id": examinee_id,
        "name": examinee["name"],
        "photos": len(vectors),
        "consistency": round(consistency, 3),
        "model_version": model_version[:16],
        "confirmed_distinct": [m.examinee_id for m in new_matches],
    }
```
```python
"""POST /examinees/{id}/enroll: multipart photos in, stored vectors out.

Mirrors marsad/backend/app/features/enrollment/routes/face_enrollment_routes.py.
"""

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app import config
from app.services.enrollment import EnrollmentError, enroll_examinee

router = APIRouter(tags=["enrollment"])


@router.post("/examinees/{examinee_id}/enroll")
def enroll(
    examinee_id: int,
    photos: list[UploadFile] = File(...),
    confirm_distinct_from: list[int] = Form(default=[]),
    distinct_reason: str | None = Form(default=None),
) -> dict:
    payloads = [photo.file.read(config.ENROLL_MAX_PHOTO_BYTES + 1) for photo in photos]
    try:
        return enroll_examinee(
            examinee_id, payloads, confirm_distinct_from=confirm_distinct_from, distinct_reason=distinct_reason
        )
    except EnrollmentError as error:
        detail = {"code": error.code, "message": error.message}
        if error.details is not None:
            detail["details"] = error.details
        raise HTTPException(error.status, detail=detail) from None
```
```python
"""The FastAPI application (mirrors marsad/backend/app/main.py create_app, much smaller)."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app import config
from app.db import get_conn
from app.ml.model import load_models, load_yolo
from app.routers import enrollment, examinees

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load every model before the first frame (Marsad: INFERENCE_WARMUP), so a missing file shows
    # up at startup, not when an exam has already begun.
    models = await run_in_threadpool(load_models)
    await run_in_threadpool(load_yolo)
    logger.info("face model %s, model_version %s; YOLO %s", models.source, models.model_version[:16], config.YOLO_WEIGHTS)
    yield


app = FastAPI(title="Proctoring demo", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(examinees.router)
app.include_router(enrollment.router)


@app.get("/health")
def health() -> dict:
    models = load_models()
    with get_conn() as conn:
        row = conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
    return {
        "status": "ok",
        "pgvector": row["extversion"] if row else None,
        "face_model": models.source,
        "model_version": models.model_version[:16],
        "yolo": config.YOLO_WEIGHTS,
    }
```
**Explanation:**
- **The checks run in order, and nothing is written until all pass:**
  1. the examinee exists, and 3–5 photos were sent;
  2. each photo is an image with exactly one face (bad photos are named by index);
  3. every pair of photos agrees at ≥ 0.60 (they show one person);
  4. under an advisory lock, nobody *else* already owns this face.
- **The look-alike tiers:**
  - ≥ 0.97 is the same photo: refused, with no override;
  - ≥ 0.47 is a likely match: it needs a tick per look-alike plus a written reason, and that
    confirmation becomes a row in `confirmed_distinct_pairs`.
- **That row is what the twin rule reads** during the identity check (Step 22). In an exam it is
  what stops the system from flagging a twin as the "wrong person" on a 0.02 difference.
- **One transaction:** the lock, the look-alike check, the pair rows, the DELETE of old vectors
  and the INSERT of new ones commit together, or a refusal rolls back all of it.

> Marsad also has a "possible match" tier (≥ 0.39, a confirmation without a reason), stores a
> SHA-256 of every photo file (`face_photo_hashes`), and audits every blocked or confirmed attempt
> (`marsad/backend/app/features/enrollment/services/duplicate_service.py`). The demo keeps the two
> tiers that teach the idea.

**Run / Test:** three photos of one person, then three where one has two faces:
```bash
curl -F photos=@a.jpg -F photos=@b.jpg -F photos=@c.jpg http://localhost:8020/examinees/1/enroll
curl -F photos=@a.jpg -F photos=@b.jpg -F photos=@group.jpg http://localhost:8020/examinees/1/enroll
curl http://localhost:8020/examinees/1
```
**✅ You should now see:**
- the first: `{"examinee_id":1,"name":"Lea Mansour","photos":3,"consistency":0.6..,"model_version":"281cebca8662831a","confirmed_distinct":[]}`;
- the second: `422 {"detail":{"code":"photos_rejected",...,"details":[{"photo":2,"problem":"several_faces"}]}}`;
- the examinee shows `"enrolled":true`.

**⚠️ Common mistakes:**
- Enrolling **yourself** as two examinees: the second enrollment is refused as a `look_alike` (or
  `same_image` if you reuse the files). That is correct; use two different people.

---

# Part 4. The React app

### Step 17: Create the Vite React app
**Goal:** an empty React app on port 5190 with the router installed.
**File:** `proctoring-demo/frontend/vite.config.js` (edit), `.env`, `src/index.css`, `src/main.jsx`, `src/App.jsx` (edit)
**Code:**
```bash
cd proctoring-demo
npm create vite@latest frontend -- --template react
cd frontend
npm install
npm install react-router@7.18.4
# remove the template's demo files
# Windows PowerShell:
Remove-Item src\App.css; Remove-Item -Recurse src\assets
# macOS / Linux:
rm src/App.css; rm -r src/assets
```
```js
// proctoring-demo/frontend/vite.config.js
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// Port 5190: never collides with Marsad (5173, 5174) or the attendance demo (5180).
export default defineConfig({
  plugins: [react()],
  server: { port: 5190, strictPort: true },
});
```
```env
# proctoring-demo/frontend/.env
VITE_API_URL=http://localhost:8020
```
```css
/* proctoring-demo/frontend/src/index.css */
:root {
  font-family: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
  color: #1f2937;
  background: #f8fafc;
}
* { box-sizing: border-box; }
body { margin: 0; }
header { display: flex; align-items: center; gap: 2rem; padding: 0.75rem 1.5rem; background: #1e1b4b; color: #fff; }
header nav { display: flex; gap: 1rem; }
header a { color: #c7d2fe; text-decoration: none; }
header a.active { color: #fff; font-weight: 600; }
main { padding: 1.5rem; max-width: 1100px; margin: 0 auto; }
h1 { margin-top: 0; }
h2 { font-size: 1.1rem; }
.row { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; margin: 0.75rem 0; }
input, textarea, select, button { font: inherit; padding: 0.45rem 0.7rem; border: 1px solid #cbd5e1; border-radius: 6px; }
button { background: #4f46e5; color: #fff; border-color: #4f46e5; cursor: pointer; }
button:disabled { opacity: 0.5; cursor: default; }
button.secondary { background: #fff; color: #1f2937; border-color: #cbd5e1; }
table { width: 100%; border-collapse: collapse; background: #fff; }
th, td { text-align: left; padding: 0.5rem 0.6rem; border-bottom: 1px solid #e2e8f0; vertical-align: top; }
.error { color: #b91c1c; }
.ok { color: #15803d; }
.warn { color: #b45309; }
.muted { color: #64748b; }
.card { background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 1rem; margin: 1rem 0; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 0.75rem; }
.stat { background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 0.75rem; }
.stat b { display: block; font-size: 1.4rem; }
.thumbs { display: flex; flex-wrap: wrap; gap: 0.75rem; }
.thumbs figure { margin: 0; text-align: center; }
.thumbs img { width: 120px; height: 90px; object-fit: cover; border-radius: 6px; display: block; }
.snapshot { width: 160px; border-radius: 6px; display: block; }
.alert { border-left: 4px solid #d97706; background: #fffbeb; padding: 0.5rem 0.75rem; margin: 0.4rem 0; }
.alert.info { border-color: #4f46e5; background: #eef2ff; }
video.preview { width: 100%; max-width: 640px; background: #000; border-radius: 6px; display: block; margin: 0.5rem 0; }
```
```jsx
// proctoring-demo/frontend/src/main.jsx
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';

import App from './App.jsx';
import './index.css';

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
```
```jsx
// proctoring-demo/frontend/src/App.jsx
export default function App() {
  return (
    <>
      <header>
        <strong>Proctoring demo</strong>
      </header>
      <main>
        <p>The pages arrive from Step 19.</p>
      </main>
    </>
  );
}
```
**Explanation:**
- **Vite + React and `react-router` 7**, as in Marsad's frontend. In v7 everything is imported
  from `react-router`.
- **`VITE_API_URL`** is read when `npm run dev` starts. Restart after editing `.env`.
- **`StrictMode`** runs effects twice in development to expose missing cleanup. Every camera and
  socket below cleans up.

**Run / Test:**
```bash
npm run dev
```
**✅ You should now see:** `Local: http://localhost:5190/` and the header "Proctoring demo".
**⚠️ Common mistakes:**
- A leftover `import './App.css'`: replace `App.jsx` completely with the code above.

---

### Step 18: A small API client
**Goal:** `getJson`, `sendJson` and `sendForm`, with readable error messages.
**File:** `proctoring-demo/frontend/src/api.js` (create)
**Code:**
```js
// The one place the frontend learns where the API is (Marsad: marsad/frontend/src/config/env.js).
export const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8020').replace(/\/+$/, '');
export const WS_URL = API_URL.replace(/^http/, 'ws'); // http -> ws, https -> wss

/** An HTTP error that carries the API's own explanation (FastAPI puts it in "detail"). */
export class ApiError extends Error {
  constructor(status, detail) {
    super(messageOf(status, detail));
    this.status = status;
    this.detail = detail;
  }
}

function messageOf(status, detail) {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((item) => item.msg).join('; '); // FastAPI's 422 list
  if (detail?.message) return detail.message; // our own {code, message, details}
  return `HTTP ${status}`;
}

async function handle(response) {
  const text = await response.text();
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = text;
  }
  if (!response.ok) throw new ApiError(response.status, body?.detail ?? body);
  return body;
}

export async function getJson(path) {
  return handle(await fetch(`${API_URL}${path}`));
}

export async function sendJson(path, method, body) {
  return handle(
    await fetch(`${API_URL}${path}`, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  );
}

export async function sendForm(path, form) {
  // No Content-Type: the browser writes multipart/form-data with the right boundary itself.
  return handle(await fetch(`${API_URL}${path}`, { method: 'POST', body: form }));
}
```
**Explanation:**
- **Every request goes through `handle`**, so a page always gets an `ApiError` with a message, plus
  `detail` for specific codes (`photos_rejected`, `look_alike`, `not_enrolled`).
- **`WS_URL` comes from `API_URL`**, so the HTTP and WebSocket addresses can never disagree.

**Run / Test:** at http://localhost:5190, open the console (F12) and run
`await (await fetch('http://localhost:8020/health')).json()`.
**✅ You should now see:** `{status: 'ok', pgvector: '0.8.1', face_model: 'vggface2', ...}`. That
proves CORS works from this origin.
**⚠️ Common mistakes:**
- `blocked by CORS policy`: `CORS_ORIGINS` must be exactly `http://localhost:5190`.

---

### Step 19: The examinees page
**Goal:** register examinees and see who is enrolled.
**File:** `proctoring-demo/frontend/src/pages/ExamineesPage.jsx` (create), `proctoring-demo/frontend/src/App.jsx` (edit)
**Code:**
```jsx
// proctoring-demo/frontend/src/pages/ExamineesPage.jsx
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router';

import { getJson, sendJson } from '../api.js';

export default function ExamineesPage() {
  const [examinees, setExaminees] = useState([]);
  const [name, setName] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setExaminees(await getJson('/examinees'));
      setError('');
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function addExaminee(event) {
    event.preventDefault();
    setError('');
    try {
      await sendJson('/examinees', 'POST', { name });
      setName('');
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section>
      <h1>Examinees</h1>
      <form className="row" onSubmit={addExaminee}>
        <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Full name (unique)" required maxLength={100} />
        <button type="submit">Register</button>
      </form>
      {error && <p className="error">{error}</p>}
      {loading ? (
        <p className="muted">Loading…</p>
      ) : examinees.length === 0 ? (
        <p className="muted">No examinees yet.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Face</th>
              <th>Exams</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {examinees.map((examinee) => (
              <tr key={examinee.id}>
                <td>{examinee.name}</td>
                <td>
                  {examinee.enrolled ? (
                    <span className="ok">Enrolled ({examinee.photos} photos)</span>
                  ) : (
                    <span className="muted">Not enrolled</span>
                  )}
                  {examinee.stale_photos > 0 && <span className="warn"> · {examinee.stale_photos} from another model</span>}
                </td>
                <td>{examinee.exams}</td>
                <td>
                  <Link to={`/enroll/${examinee.id}`}>{examinee.enrolled ? 'Re-enroll' : 'Enroll face'}</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
```
```jsx
// proctoring-demo/frontend/src/App.jsx
import { NavLink, Route, Routes } from 'react-router';

import ExamineesPage from './pages/ExamineesPage.jsx';

export default function App() {
  return (
    <>
      <header>
        <strong>Proctoring demo</strong>
        <nav>
          <NavLink to="/" end>Examinees</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<ExamineesPage />} />
        </Routes>
      </main>
    </>
  );
}
```
**Explanation:**
- **The page reloads the list from the server after every change.** The server owns the truth:
  the tidied name, the id, the photo count.
- **The "Enroll face" link** points to a route added in Step 21.

**Run / Test:** register "Maya Fares", then "maya fares".
**✅ You should now see:** Maya in the table, then the red message
`An examinee called 'maya fares' already exists`.
**⚠️ Common mistakes:**
- `Failed to fetch`: the backend is not running on 8020.

---

### Step 20: A webcam hook
**Goal:** start and stop the webcam, and capture a JPEG frame.
**File:** `proctoring-demo/frontend/src/hooks/useCamera.js` (create)
**Code:**
```js
// Mirrors marsad/frontend/src/shared/hooks/useCamera.js: getUserMedia + a canvas -> JPEG blob.
import { useCallback, useEffect, useRef, useState } from 'react';

export function useCamera({ width = 1280, height = 720 } = {}) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [active, setActive] = useState(false);
  const [error, setError] = useState('');

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop()); // the camera light goes off
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setActive(false);
  }, []);

  const start = useCallback(async () => {
    setError('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('This browser will not open a camera here. Use http://localhost or HTTPS.');
      return false;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: width }, height: { ideal: height } },
        audio: false,
      });
      streamRef.current = stream;
      videoRef.current.srcObject = stream;
      await videoRef.current.play();
      setActive(true);
      return true;
    } catch (err) {
      setError(err.name === 'NotAllowedError' ? 'Camera permission was refused.' : `Camera error: ${err.message}`);
      return false;
    }
  }, [width, height]);

  /** The current frame as a JPEG Blob (quality 0.92, as in Marsad), or null if not ready. */
  const capture = useCallback(() => {
    const video = videoRef.current;
    if (!video || !video.videoWidth) return Promise.resolve(null);
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext('2d').drawImage(video, 0, 0);
    return new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.92));
  }, []);

  useEffect(() => stop, [stop]); // camera off when the page goes away

  return { videoRef, active, error, start, stop, capture };
}
```
**Explanation:**
- **`getUserMedia`** only works on **HTTPS or `localhost`**. Browsers protect cameras that way.
- **`capture`** draws the frame at the camera's real resolution on an off-screen canvas and
  encodes a JPEG. That is the exact bytes the backend receives.
- **The cleanup effect** stops the tracks when the page unmounts, so the camera light goes off.

**Run / Test:** used from Step 21; the dev server must compile without errors.
**✅ You should now see:** the examinees page, unchanged.
**⚠️ Common mistakes:**
- Not rendering the `<video>` element before calling `start()`: `videoRef.current` is null.
  Render it, and hide it if needed.

---

### Step 21: The enrollment page
**Goal:** pick files or take webcam photos, enroll, and answer the look-alike question.
**File:** `proctoring-demo/frontend/src/pages/EnrollPage.jsx` (create), `proctoring-demo/frontend/src/App.jsx` (edit)
**Code:**
```jsx
// proctoring-demo/frontend/src/pages/EnrollPage.jsx
import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router';

import { getJson, sendForm } from '../api.js';
import { useCamera } from '../hooks/useCamera.js';

const PROBLEMS = {
  too_large: 'is larger than 8 MB',
  not_an_image: 'is not an image',
  no_face: 'has no face the detector is sure of',
  several_faces: 'has more than one face',
};

export default function EnrollPage() {
  const { examineeId } = useParams();
  const camera = useCamera({ width: 640, height: 480 });
  const [examinee, setExaminee] = useState(null);
  const [photos, setPhotos] = useState([]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [confirmed, setConfirmed] = useState([]);
  const [reason, setReason] = useState('');

  useEffect(() => {
    getJson(`/examinees/${examineeId}`).then(setExaminee).catch(setError);
  }, [examineeId, result]);

  const previews = useMemo(() => photos.map((photo) => URL.createObjectURL(photo)), [photos]);
  useEffect(() => () => previews.forEach((url) => URL.revokeObjectURL(url)), [previews]);

  function addFiles(event) {
    const files = Array.from(event.target.files ?? []);
    setPhotos((current) => [...current, ...files]);
    event.target.value = '';
  }

  async function takePhoto() {
    const blob = await camera.capture();
    if (blob) setPhotos((current) => [...current, blob]);
  }

  function removePhoto(index) {
    setPhotos((current) => current.filter((_, position) => position !== index));
  }

  function toggleConfirmed(id) {
    setConfirmed((current) => (current.includes(id) ? current.filter((x) => x !== id) : [...current, id]));
  }

  async function submit() {
    setBusy(true);
    setError(null);
    setResult(null);
    const form = new FormData();
    photos.forEach((photo, index) => form.append('photos', photo, photo.name ?? `camera-${index + 1}.jpg`));
    confirmed.forEach((id) => form.append('confirm_distinct_from', String(id)));
    if (reason.trim()) form.append('distinct_reason', reason.trim());
    try {
      setResult(await sendForm(`/examinees/${examineeId}/enroll`, form));
      setPhotos([]);
      setConfirmed([]);
      setReason('');
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const code = error?.detail?.code;
  const problems = code === 'photos_rejected' ? error.detail.details : [];
  const lookAlikes = code === 'look_alike' ? error.detail.details.matches : [];

  return (
    <section>
      <p>
        <Link to="/">← Examinees</Link>
      </p>
      <h1>Enroll {examinee ? examinee.name : '…'}</h1>
      {examinee && (
        <p className="muted">
          {examinee.enrolled ? `Enrolled with ${examinee.photos} photos. Enrolling again replaces them.` : 'Not enrolled yet.'}
        </p>
      )}

      <div className="card">
        <h2>1. Add 3 to 5 photos of this one person</h2>
        <div className="row">
          <input type="file" accept="image/*" multiple onChange={addFiles} />
          {camera.active ? (
            <>
              <button type="button" onClick={takePhoto}>Take photo</button>
              <button type="button" className="secondary" onClick={camera.stop}>Stop camera</button>
            </>
          ) : (
            <button type="button" className="secondary" onClick={() => camera.start()}>Use the webcam</button>
          )}
        </div>
        {camera.error && <p className="error">{camera.error}</p>}
        <video ref={camera.videoRef} className="preview" muted playsInline hidden={!camera.active} />
        <div className="thumbs">
          {previews.map((url, index) => (
            <figure key={url}>
              <img src={url} alt={`Photo ${index}`} />
              <figcaption>
                #{index}{' '}
                <button type="button" className="secondary" onClick={() => removePhoto(index)}>Remove</button>
              </figcaption>
            </figure>
          ))}
        </div>
      </div>

      {lookAlikes.length > 0 && (
        <div className="card">
          <h2>These photos look like other examinees</h2>
          <p>Enroll only if you are sure they are different people (for example twins). Tick each one and write why.</p>
          {lookAlikes.map((match) => (
            <label key={match.examinee_id} className="row">
              <input type="checkbox" checked={confirmed.includes(match.examinee_id)} onChange={() => toggleConfirmed(match.examinee_id)} />
              {match.name} (similarity {match.similarity.toFixed(2)}) is a different person
            </label>
          ))}
          <textarea
            rows={2}
            cols={60}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="Reason, e.g. identical twins, checked against their ID cards"
          />
        </div>
      )}

      <div className="row">
        <button type="button" onClick={submit} disabled={busy || photos.length === 0}>
          {busy ? 'Enrolling…' : `Enroll ${photos.length} photo(s)`}
        </button>
      </div>
      {error && (
        <div className="error">
          <p>{error.message}</p>
          {problems.length > 0 && (
            <ul>
              {problems.map((problem) => (
                <li key={problem.photo}>Photo #{problem.photo} {PROBLEMS[problem.problem] ?? problem.problem}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {result && (
        <p className="ok">
          Enrolled {result.photos} photos (weakest pair {result.consistency})
          {result.confirmed_distinct.length > 0 && `, confirmed different from ${result.confirmed_distinct.length} look-alike(s)`}.
        </p>
      )}
    </section>
  );
}
```
```jsx
// proctoring-demo/frontend/src/App.jsx
import { NavLink, Route, Routes } from 'react-router';

import EnrollPage from './pages/EnrollPage.jsx';
import ExamineesPage from './pages/ExamineesPage.jsx';

export default function App() {
  return (
    <>
      <header>
        <strong>Proctoring demo</strong>
        <nav>
          <NavLink to="/" end>Examinees</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<ExamineesPage />} />
          <Route path="/enroll/:examineeId" element={<EnrollPage />} />
        </Routes>
      </main>
    </>
  );
}
```
**Explanation:**
- **The photos are one batch, sent in one multipart request,** because the backend checks them
  together: one face each, all of the same person.
- **Webcam blobs get a filename** (`camera-1.jpg`), which FastAPI needs to treat a part as a file.
- **On an error the photos stay.** "Photo #2 has more than one face" tells you which one to
  remove.
- **The look-alike box** shows the 409 `look_alike` matches. Ticking them and writing a reason
  creates the twin pairs the identity check relies on.

**Run / Test:** enroll yourself with 3 webcam photos (turn your head slightly between them). Then
register a second person and enroll them.
**✅ You should now see:** `Enrolled 3 photos (weakest pair 0.7…)`, and "Enrolled (3 photos)" on
the examinees page.
**⚠️ Common mistakes:**
- A dark room: "no face the detector is sure of". Face a light source.

---

# Part 5. Exams

### Step 22: Is this the right person
**Goal:** turn a face into a verdict about *one expected examinee*: `match`, `wrong_person`,
`unknown` or `uncertain`, using Marsad's full decision chain.
**File:** `proctoring-demo/backend/app/services/identity.py` (create)
**Code:**
```python
"""Is the face in front of the camera the examinee who should be sitting this exam?

The decision chain is Marsad's (decide -> confirmed-twins rule -> two-photo agreement -> auto-mark
level; marsad/backend/app/features/attendance/services/live_attendance_service.py, process_frame).
On top of it, a verdict about ONE expected examinee.
"""

from dataclasses import dataclass

import numpy as np
import psycopg

from app import config
from app.ml.matching import Candidate, Decision, decide
from app.ml.twins import require_agreement, require_auto_mark_level, review_confirmed_twins, two_best_mean
from app.services.face_search import are_confirmed_distinct, photo_similarities, top_candidates


@dataclass(frozen=True)
class IdentityCheck:
    verdict: str  # "match" | "wrong_person" | "unknown" | "uncertain"
    decision: Decision
    expected_similarity: float | None  # this face against the EXPECTED examinee's closest photo
    twin: Candidate | None  # the other twin, when the twin rule fired

    def to_json(self) -> dict:
        return {
            "verdict": self.verdict,
            "outcome": self.decision.outcome,
            "name": self.decision.name,
            "similarity": round(self.decision.similarity, 3),
            "runner_up": None if self.decision.runner_up is None else round(self.decision.runner_up, 3),
            "expected_similarity": None if self.expected_similarity is None else round(self.expected_similarity, 3),
            "reason": self.decision.reason,
            "twin": None if self.twin is None else self.twin.name,
        }


def guard_confirmed_twins(
    conn: psycopg.Connection, decision: Decision, candidates: list[Candidate]
) -> tuple[Decision, Candidate | None]:
    """Mirrors marsad/backend/app/features/enrollment/services/recognition_service.py."""
    margin = config.TWIN_REVIEW_MARGIN
    if (
        margin <= 0
        or decision.outcome != "accept"
        or len(candidates) < 2
        or decision.runner_up is None
        or decision.similarity - decision.runner_up >= margin
    ):
        return decision, None
    best, other = candidates[0], candidates[1]
    distinct = are_confirmed_distinct(conn, best.examinee_id, other.examinee_id)
    guarded = review_confirmed_twins(decision, confirmed_distinct=distinct, margin=margin)
    return guarded, (other if guarded is not decision else None)


def guard_photo_agreement(conn: psycopg.Connection, decision: Decision, embedding: np.ndarray, model_version: str) -> Decision:
    """Mirrors marsad/backend/app/features/enrollment/services/agreement_service.py."""
    if not config.MATCH_TWO_PHOTO_AGREEMENT or decision.outcome == "reject" or decision.examinee_id is None:
        return decision
    similarities = photo_similarities(conn, decision.examinee_id, embedding, model_version=model_version, limit=2)
    agreement = two_best_mean(similarities) if similarities else None
    return require_agreement(decision, agreement, accept=config.MATCH_ACCEPT, review=config.MATCH_REVIEW)


def identify(conn: psycopg.Connection, embedding: np.ndarray, model_version: str) -> tuple[Decision, Candidate | None]:
    """Who this face is, among ALL enrolled examinees, after every look-alike rule."""
    candidates = top_candidates(conn, embedding, model_version=model_version, limit=2)
    decision = decide(candidates, accept=config.MATCH_ACCEPT, review=config.MATCH_REVIEW, margin=config.MATCH_MARGIN)
    decision, twin = guard_confirmed_twins(conn, decision, candidates)
    decision = guard_photo_agreement(conn, decision, embedding, model_version)
    decision = require_auto_mark_level(decision, config.MATCH_AUTO_MARK_LEVEL)
    return decision, twin


def check_identity(
    conn: psycopg.Connection, embedding: np.ndarray, *, expected_examinee_id: int, model_version: str
) -> IdentityCheck:
    decision, twin = identify(conn, embedding, model_version)
    expected = photo_similarities(conn, expected_examinee_id, embedding, model_version=model_version, limit=1)
    expected_similarity = expected[0] if expected else None
    if decision.outcome == "accept":
        verdict = "match" if decision.examinee_id == expected_examinee_id else "wrong_person"
    elif decision.outcome == "review":
        verdict = "uncertain"  # includes confirmed twins too close to tell apart: nobody is accused
    else:
        verdict = "unknown"  # nobody enrolled looks like this face
    return IdentityCheck(verdict, decision, expected_similarity, twin)
```
**Explanation:**

| The face is… | `decide` + rules | Verdict | What happens (Step 27) |
|---|---|---|---|
| the examinee, clearly (≥ 0.70, clear lead) | accept, examinee | `match` | verifies the exam; no alert |
| another enrolled person, clearly | accept, someone else | `wrong_person` | counts towards a `wrong_person` violation |
| nobody enrolled (a stranger) | reject | `unknown` | also counts towards `wrong_person` |
| borderline, or a confirmed twin within 0.10 | review | `uncertain` | **no** alert: the system is not sure, so it accuses nobody |

- **Comparing with everyone** is what makes `wrong_person` possible. A face at 0.48 for the
  examinee but 0.75 for someone else is that someone else.
- **`expected_similarity`** (this face against the expected examinee) goes into the report, so the
  instructor can see "0.12 against Lea" next to a `wrong_person` flag.
- **The twin rule protects an innocent twin:** if Lea and her confirmed twin Maya score 0.66 and
  0.60, the verdict is `uncertain`, not `wrong_person`.

> In Marsad, identity is checked once, at pre-attendance, and the exam then monitors seats without
> re-identifying anyone (`marsad/backend/app/features/proctoring/services/live_proctoring_service.py`).
> The periodic re-check is this demo's addition, built from the same decision rules.

**Run / Test:** with yourself enrolled as examinee 1, use a fresh photo of you (`me4.jpg`) and one
of someone not enrolled (`stranger.jpg`):
```bash
python
>>> from app.db import get_conn
>>> from app.ml.faces import decode_image, find_faces
>>> from app.ml.model import load_models
>>> from app.services.identity import check_identity
>>> mv = load_models().model_version
>>> for name in ("me4.jpg", "stranger.jpg"):
...     face = find_faces(decode_image(open(name, "rb").read()), embed=True)[0]
...     with get_conn() as conn:
...         print(name, check_identity(conn, face.embedding, expected_examinee_id=1, model_version=mv).to_json())
...
>>> exit()
```
**✅ You should now see:** `me4.jpg {'verdict': 'match', 'outcome': 'accept', 'similarity': 0.7…}`
and `stranger.jpg {'verdict': 'unknown', 'outcome': 'reject', ...}`. If your photo says
`uncertain` with "below the auto-mark level 0.70", the photo is less clear than your enrollment
captures.
**⚠️ Common mistakes:**
- Testing with one of the enrollment photos: the similarity is about 1.0 because it is the same
  image, which proves nothing.

---

### Step 23: The live alerts hub
**Goal:** an in-memory publish/subscribe hub, so any part of the backend can push an event to the
instructor screens watching an exam.
**File:** `proctoring-demo/backend/app/services/hub.py` (create)
**Code:**
```python
"""Live alerts for instructor screens: an in-process publish/subscribe hub.

Mirrors marsad/backend/app/core/realtime/hub.py (EventHub). It lives in one process's memory, which
is why Marsad runs a SINGLE uvicorn worker (Redis pub/sub is its documented way to scale out).
"""

import asyncio
import threading


class AlertHub:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._subscribers: dict[int, set[asyncio.Queue]] = {}
        self._lock = threading.Lock()

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Called once at startup: the event loop the WebSockets run on."""
        self._loop = loop

    def subscribe(self, exam_id: int) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=200)
        with self._lock:
            self._subscribers.setdefault(exam_id, set()).add(queue)
        return queue

    def unsubscribe(self, exam_id: int, queue: asyncio.Queue) -> None:
        with self._lock:
            queues = self._subscribers.get(exam_id)
            if queues is not None:
                queues.discard(queue)
                if not queues:
                    del self._subscribers[exam_id]

    def publish(self, exam_id: int, event: dict) -> None:
        """Safe to call from ANY thread: the delivery itself is scheduled on the event loop."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return  # no server running (for example in a test script): nobody is listening
        loop.call_soon_threadsafe(self._deliver, exam_id, {**event, "exam_id": exam_id})

    def _deliver(self, exam_id: int, event: dict) -> None:
        with self._lock:
            queues = list(self._subscribers.get(exam_id, ()))
        for queue in queues:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass  # a frozen screen must never slow down the exam itself


hub = AlertHub()  # one hub for the whole app
```
**Explanation:**
- **Why a hub?** The camera socket (one connection) produces events; the instructor's alerts
  socket (another connection, maybe several screens) consumes them. The hub connects them: each
  screen gets its own queue, and `publish` puts the event into every queue for that exam.
- **Why `call_soon_threadsafe`?** Our frame processing and our plain-`def` endpoints run in worker
  threads, while `asyncio.Queue` belongs to the event loop and is not thread-safe. Scheduling the
  delivery onto the loop is the safe bridge between the two.
- **Bounded queues** (200): a screen that stops reading loses old events instead of growing
  memory forever.
- **In memory only**: two uvicorn workers would mean two hubs that cannot see each other. Run one
  worker, like Marsad.

**Run / Test:**
```bash
python
>>> import asyncio, threading
>>> from app.services.hub import hub
>>> async def demo():
...     hub.bind_loop(asyncio.get_running_loop())
...     queue = hub.subscribe(1)
...     threading.Thread(target=hub.publish, args=(1, {"type": "hello"})).start()
...     print(await asyncio.wait_for(queue.get(), 2))
...
>>> asyncio.run(demo())
>>> exit()
```
**✅ You should now see:** `{'type': 'hello', 'exam_id': 1}`. It was published from another
thread and received on the loop.
**⚠️ Common mistakes:**
- Calling `queue.put_nowait` directly from a worker thread: it may work in a test and then lose
  or delay events under load. Always go through `call_soon_threadsafe`.

---

### Step 24: The exams service
**Goal:** start an exam for an enrolled examinee, list and read exams, end one, and build the
post-exam report as a live query.
**File:** `proctoring-demo/backend/app/services/exams.py` (create)
**Code:**
```python
"""Exams: start, list, read, end, and the post-exam report.

Mirrors marsad/backend/app/features/proctoring/services/exam_lifecycle_service.py (start_exam,
end_exam) and Marsad's reporting rule: a report is a query, never a stored document
(marsad/backend/app/features/reporting/).
"""

from datetime import UTC, datetime

from app.db import get_conn
from app.ml.model import load_models
from app.services.hub import hub


class ExamineeNotFoundError(LookupError):
    pass


class NotEnrolledError(Exception):
    pass


class ExamNotFoundError(LookupError):
    pass


class ExamEndedError(Exception):
    pass


_EXAM_QUERY = """
    SELECT e.id, e.examinee_id, x.name AS examinee_name, e.title, e.status, e.started_at,
           e.verified_at, e.identity_confidence, e.ended_at, e.alert_email_sent_at,
           (SELECT COUNT(*) FROM violations v WHERE v.exam_id = e.id) AS violations,
           (SELECT COUNT(*) FROM violations v WHERE v.exam_id = e.id AND v.review_status = 'unreviewed') AS unreviewed
    FROM exams e
    JOIN examinees x ON x.id = e.examinee_id
"""


def get_exam(exam_id: int) -> dict:
    with get_conn() as conn:
        exam = conn.execute(_EXAM_QUERY + " WHERE e.id = %s", (exam_id,)).fetchone()
    if exam is None:
        raise ExamNotFoundError
    return exam


def list_exams() -> list[dict]:
    with get_conn() as conn:
        return conn.execute(_EXAM_QUERY + " ORDER BY e.started_at DESC").fetchall()


def start_exam(examinee_id: int, title: str) -> dict:
    """A new exam in 'verifying'. Refused for an examinee with no face for the current model."""
    model_version = load_models().model_version
    with get_conn() as conn:
        examinee = conn.execute(
            """
            SELECT x.id, COUNT(e.id) AS photos
            FROM examinees x
            LEFT JOIN face_embeddings e ON e.examinee_id = x.id AND e.model_version = %s
            WHERE x.id = %s
            GROUP BY x.id
            """,
            (model_version, examinee_id),
        ).fetchone()
        if examinee is None:
            raise ExamineeNotFoundError
        if examinee["photos"] == 0:
            raise NotEnrolledError  # without a face there is nothing to verify against
        exam_id = conn.execute(
            "INSERT INTO exams (examinee_id, title) VALUES (%s, %s) RETURNING id", (examinee_id, title)
        ).fetchone()["id"]
    exam = get_exam(exam_id)
    hub.publish(exam_id, {"type": "exam.started", "status": exam["status"]})
    return exam


def end_exam(exam_id: int) -> dict:
    with get_conn() as conn:
        ended = conn.execute(
            "UPDATE exams SET status = 'ended', ended_at = now() WHERE id = %s AND status <> 'ended' RETURNING id",
            (exam_id,),
        ).fetchone()
        if ended is None:
            if conn.execute("SELECT 1 FROM exams WHERE id = %s", (exam_id,)).fetchone() is None:
                raise ExamNotFoundError
            raise ExamEndedError
        # Anything still open ends with the exam.
        conn.execute("UPDATE violations SET ended_at = now() WHERE exam_id = %s AND ended_at IS NULL", (exam_id,))
    hub.publish(exam_id, {"type": "exam.ended"})
    return get_exam(exam_id)


def report(exam_id: int) -> dict:
    """The post-exam report, computed now from the rows (so a later review shows up at once)."""
    exam = get_exam(exam_id)
    with get_conn() as conn:
        violations = conn.execute(
            """
            SELECT id, kind, confidence, started_at, ended_at, held_seconds,
                   snapshot_key IS NOT NULL AS has_snapshot, details, review_status, reviewed_at, note
            FROM violations
            WHERE exam_id = %s
            ORDER BY started_at
            """,
            (exam_id,),
        ).fetchall()
    counts: dict[str, int] = {}
    for violation in violations:
        counts[violation["kind"]] = counts.get(violation["kind"], 0) + 1
    finished = exam["ended_at"] or datetime.now(UTC)
    return {
        "exam": exam,
        "provisional": exam["status"] != "ended",  # Marsad marks a running exam's report the same way
        "duration_seconds": round((finished - exam["started_at"]).total_seconds()),
        "counts": counts,
        "violations": violations,
    }
```
**Explanation:**
- **An exam needs an enrolled examinee.** Without stored vectors there is nobody to verify, so
  it is refused before it starts.
- **`status <> 'ended'` in the `UPDATE`** makes ending race-free: two clicks, one end.
- **A report is a query, never a document.** Nothing is saved as "the report". It is computed
  from the rows every time, so a review done tomorrow appears in it at once. This is Marsad's rule
  for every report.
- **`provisional`**: a report of a running exam is incomplete by nature, and it says so instead
  of looking final.
- **The snapshot key never leaves the server.** The report only says `has_snapshot`, and the image
  is fetched by violation id (Step 36).
- **The hub announces** `exam.started` and `exam.ended` to any watching screen.

**Run / Test:** the endpoints come in Step 25. Check the import:
```bash
python -c "import app.services.exams; print('ok')"
```
**✅ You should now see:** `ok`
**⚠️ Common mistakes:**
- Subtracting a naive `datetime.now()` from a `timestamptz` value: Python refuses to mix naive and
  aware datetimes. Use `datetime.now(UTC)`.

---

### Step 25: The exams endpoints
**Goal:** HTTP endpoints to start, list, read and end exams, and to read the report.
**File:** `proctoring-demo/backend/app/routers/exams.py` (create), `proctoring-demo/backend/app/main.py` (edit)
**Code:**
```python
"""Exams over HTTP (mirrors marsad/backend/app/features/proctoring/routes/exam_routes.py)."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.exams import (
    ExamEndedError,
    ExamineeNotFoundError,
    ExamNotFoundError,
    NotEnrolledError,
    end_exam,
    get_exam,
    list_exams,
    report,
    start_exam,
)

router = APIRouter(tags=["exams"])


class ExamIn(BaseModel):
    examinee_id: int
    title: str = Field(min_length=1, max_length=120)


@router.post("/exams", status_code=201)
def start(body: ExamIn) -> dict:
    title = body.title.strip()
    if not title:
        raise HTTPException(422, "The title is blank")
    try:
        return start_exam(body.examinee_id, title)
    except ExamineeNotFoundError:
        raise HTTPException(404, "No such examinee") from None
    except NotEnrolledError:
        raise HTTPException(409, detail={"code": "not_enrolled", "message": "Enroll this examinee's face before an exam"}) from None


@router.get("/exams")
def list_all() -> list[dict]:
    return list_exams()


@router.get("/exams/{exam_id}")
def read(exam_id: int) -> dict:
    try:
        return get_exam(exam_id)
    except ExamNotFoundError:
        raise HTTPException(404, "No such exam") from None


@router.post("/exams/{exam_id}/end")
def end(exam_id: int) -> dict:
    try:
        return end_exam(exam_id)
    except ExamNotFoundError:
        raise HTTPException(404, "No such exam") from None
    except ExamEndedError:
        raise HTTPException(409, "This exam has already ended") from None


@router.get("/exams/{exam_id}/report")
def exam_report(exam_id: int) -> dict:
    try:
        return report(exam_id)
    except ExamNotFoundError:
        raise HTTPException(404, "No such exam") from None
```
```python
"""The FastAPI application (mirrors marsad/backend/app/main.py create_app, much smaller)."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app import config
from app.db import get_conn
from app.ml.model import load_models, load_yolo
from app.routers import enrollment, examinees, exams
from app.services.hub import hub

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    hub.bind_loop(asyncio.get_running_loop())  # live alerts are delivered on this loop
    # Load every model before the first frame (Marsad: INFERENCE_WARMUP), so a missing file shows
    # up at startup, not when an exam has already begun.
    models = await run_in_threadpool(load_models)
    await run_in_threadpool(load_yolo)
    logger.info("face model %s, model_version %s; YOLO %s", models.source, models.model_version[:16], config.YOLO_WEIGHTS)
    yield


app = FastAPI(title="Proctoring demo", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(examinees.router)
app.include_router(enrollment.router)
app.include_router(exams.router)


@app.get("/health")
def health() -> dict:
    models = load_models()
    with get_conn() as conn:
        row = conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
    return {
        "status": "ok",
        "pgvector": row["extversion"] if row else None,
        "face_model": models.source,
        "model_version": models.model_version[:16],
        "yolo": config.YOLO_WEIGHTS,
    }
```
**Explanation:**
- **Each service error becomes one HTTP status:** 404 for a missing examinee or exam, 409 for "not
  enrolled" or "already ended", 422 for a blank title.
- **`hub.bind_loop`** runs first in `lifespan`, so even the first `exam.started` event has a loop
  to be delivered on.

**Run / Test:**
```bash
curl -X POST http://localhost:8020/exams -H "Content-Type: application/json" -d '{"examinee_id": 1, "title": "Physics midterm"}'
curl http://localhost:8020/exams
curl http://localhost:8020/exams/1/report
curl -X POST http://localhost:8020/exams/1/end
curl -X POST http://localhost:8020/exams/1/end
```
**✅ You should now see:**
- the new exam with `"status":"verifying"`;
- the list;
- a report with `"provisional":true,"counts":{},"violations":[]`;
- `"status":"ended"`, then `409 This exam has already ended`.

An examinee with no face gets `409 not_enrolled`.
**⚠️ Common mistakes:**
- Sending `examinee_id` as a string (`"1"`): Pydantic accepts it here, but in the frontend convert
  it with `Number(...)` so the types stay honest.

---

# Part 6. The live checks

### Step 26: How long a condition must last
**Goal:** turn noisy per-frame findings into violations: a condition must *last*, short gaps are
forgiven, and after a violation the same condition stays quiet for a while.
**File:** `proctoring-demo/backend/app/ml/watcher.py` (create)
**Code:**
```python
"""Persistence, gap tolerance and cooldown: when a condition becomes a violation.

Mirrors marsad/ML/mrsad_ml/proctoring/tracking/proctoring_watcher.py (ProctoringWatcher) and
watched_condition.py. Marsad keys a condition by (student, kind) because a room has many seats;
with one examinee per exam the kind alone is enough.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app import config


@dataclass
class Watched:
    """One condition being followed: since when, last seen when, and the best confidence so far."""

    started_at: datetime
    last_seen: datetime
    best_confidence: float
    opened: bool = False


@dataclass(frozen=True)
class Opened:
    kind: str
    confidence: float
    started_at: datetime  # when the condition BEGAN
    held_seconds: float  # how long it had lasted when it became a violation


@dataclass(frozen=True)
class Closed:
    kind: str
    ended_at: datetime  # the last moment it was seen


def default_durations() -> dict[str, float]:
    return {
        "face_not_visible": config.PROCTOR_FACE_NOT_VISIBLE_SECONDS,
        "multiple_persons": config.PROCTOR_MULTIPLE_PERSONS_SECONDS,
        "phone_detected": config.PROCTOR_PHONE_SECONDS,
        "wrong_person": config.PROCTOR_WRONG_PERSON_SECONDS,
    }


class Watcher:
    def __init__(self, durations: dict[str, float], *, gap_tolerance: float, cooldown: float) -> None:
        self.durations = durations
        self.gap_tolerance = timedelta(seconds=gap_tolerance)
        self.cooldown = timedelta(seconds=cooldown)
        self._watching: dict[str, Watched] = {}
        self._quiet_until: dict[str, datetime] = {}

    def observe(self, observations: dict[str, float], now: datetime) -> tuple[list[Opened], list[Closed]]:
        """Feed one frame's conditions ({kind: confidence}); get back what opened and what closed."""
        opened: list[Opened] = []
        closed: list[Closed] = []
        for kind, confidence in observations.items():
            quiet_until = self._quiet_until.get(kind)
            if quiet_until is not None and now < quiet_until:
                continue  # cooling down after the last violation of this kind
            watched = self._watching.get(kind)
            if watched is None or now - watched.last_seen > self.gap_tolerance:
                # New, or it lapsed and came back: start the clock from now.
                self._watching[kind] = Watched(started_at=now, last_seen=now, best_confidence=confidence)
                continue
            watched.last_seen = now
            watched.best_confidence = max(watched.best_confidence, confidence)
            held = (now - watched.started_at).total_seconds()
            if not watched.opened and held >= self.durations[kind]:
                watched.opened = True
                opened.append(Opened(kind, watched.best_confidence, watched.started_at, held))
        # Anything this frame did not show, and that has been gone longer than the tolerance, has stopped.
        for kind, watched in list(self._watching.items()):
            if kind in observations or now - watched.last_seen <= self.gap_tolerance:
                continue
            if watched.opened:
                closed.append(Closed(kind, watched.last_seen))
                self._quiet_until[kind] = now + self.cooldown
            del self._watching[kind]
        return opened, closed

    def pending(self) -> int:
        """Conditions being watched that have not lasted long enough yet."""
        return sum(1 for watched in self._watching.values() if not watched.opened)
```
**Explanation:**
- **Persistence (the duration):** a phone visible in one frame might be a mis-detection, but a
  phone visible for 3 seconds is worth a look. Marsad's durations are 25 s for a face not visible
  (people look down at their paper), 6 s for multiple persons, and 3 s for a phone.
- **Gap tolerance (5 s):** detectors flicker. A phone seen at seconds 0, 1, 3 and 4 (missed at 2)
  is still one phone, not two short ones.
- **Cooldown (60 s):** after a violation closes, the same kind is ignored for a minute, so a
  student fiddling with a phone produces one violation, not twenty.
- **`started_at` is kept from the first sighting**, so the violation records when it really began.
- **Pure logic with explicit `now`:** you can test it with invented timestamps, as below. Marsad
  tests its watcher the same way.

**Run / Test:** a phone seen from second 0 to 3, gone, then back at second 10:
```bash
python -c "from datetime import datetime, timedelta, UTC; from app.ml.watcher import Watcher; w = Watcher({'phone_detected': 3.0}, gap_tolerance=5, cooldown=60); t0 = datetime.now(UTC); steps = [(s, w.observe({'phone_detected': 0.6} if s <= 3 or s == 10 else {}, t0 + timedelta(seconds=s))) for s in range(11)]; [print(s, [o.kind + ' opened' for o in op], [c.kind + ' closed' for c in cl]) for s, (op, cl) in steps if op or cl]"
```
**✅ You should now see:**
```
3 ['phone_detected opened'] []
9 [] ['phone_detected closed']
```
- At second 3 the phone has lasted 3 s, so it opens.
- At second 9 it has been gone for 6 s (more than the 5 s tolerance), so it closes, with the end
  time set to second 3.
- At second 10 it is back, but inside the 60 s cooldown, so nothing happens.

**⚠️ Common mistakes:**
- Counting frames: "3 frames of phone" is 0.3 s on a fast machine and 3 s on a slow one. Always
  use time.

---

### Step 27: The checks on one frame
**Goal:** from one frame's faces, people, phones and the latest identity verdict, list the
conditions it shows.
**File:** `proctoring-demo/backend/app/ml/checks.py` (create)
**Code:**
```python
"""The checks on one frame: which conditions it shows, each with a confidence.

Mirrors marsad/ML/mrsad_ml/proctoring/rules/seat_checks.py (seat_observations) and
seat_conditions.py (observations_for_seat), with the whole frame as the examinee's one seat, plus the
demo's wrong-person condition (Step 22).
"""

from app.ml.geometry import Box, containment
from app.ml.objects import Detection

WRONG_IDENTITY = frozenset({"wrong_person", "unknown"})


def frame_observations(
    *,
    faces: list[Box],
    people: list[Detection],
    phones: list[Detection],
    identity_verdict: str | None,
    identity_confidence: float | None,
    face_in_person: float,
) -> dict[str, float]:
    observations: dict[str, float] = {}
    if phones:
        observations["phone_detected"] = max(phone.confidence for phone in phones)
    if not people:
        # Nobody in the seat: "face not visible" and "multiple persons" say nothing about an empty
        # chair (Marsad's rule: an empty seat produces nothing).
        return observations
    person_confidence = max(person.confidence for person in people)
    # A face "belongs" to a person when more than half of the face box lies inside the person box.
    face_visible = any(containment(face, person.box) > face_in_person for face in faces for person in people)
    if not face_visible:
        observations["face_not_visible"] = person_confidence
    if len(people) > 1:
        observations["multiple_persons"] = person_confidence
    if faces and identity_verdict in WRONG_IDENTITY and identity_confidence is not None:
        observations["wrong_person"] = identity_confidence
    return observations
```
**Explanation:**
- **Face not visible** means a *person* is there, but no face sits inside them. A head turned
  away, a hand over the face, or looking down at a phone all qualify.
- **Multiple persons** comes from YOLO's person count. Two bodies in front of one examinee's
  webcam mean someone else is there.
- **Phone** is any phone YOLO sees at its confidence bar (0.25).
- **Wrong person** applies while a face is visible and the latest identity verdict is
  `wrong_person` or `unknown` (Step 22). `uncertain` never counts, because the system is not sure.
- **Confidence** is the score *behind* the condition: the person box's confidence for the first
  two, YOLO's phone confidence, and the identity score for wrong person.

> In Marsad every check is per **seat zone** in a shared room (`seat_checks.py`). A phone inside an
> empty seat produces nothing, and a phone outside every seat is reported with no student. With one
> examinee and the whole frame as the seat, the demo simply reports any phone.

**Run / Test:**
```bash
python -c "from app.ml.checks import frame_observations as f; from app.ml.objects import Detection as D; p = D((0, 0, 100, 200), 0.9); face = (30, 20, 60, 60); k = dict(identity_verdict='match', identity_confidence=0.8, face_in_person=0.5); print(f(faces=[face], people=[p], phones=[], **k)); print(f(faces=[], people=[p], phones=[D((40, 100, 60, 130), 0.4)], **k)); print(f(faces=[face], people=[p, D((120, 0, 220, 200), 0.7)], phones=[], **k)); print(f(faces=[], people=[], phones=[], **k)); print(f(faces=[face], people=[p], phones=[], identity_verdict='unknown', identity_confidence=0.21, face_in_person=0.5))"
```
**✅ You should now see:**
```
{}
{'phone_detected': 0.4, 'face_not_visible': 0.9}
{'multiple_persons': 0.9}
{}
{'wrong_person': 0.21}
```
1. All is well.
2. A person with no face, and a phone.
3. Two people.
4. Nobody there, so nothing.
5. An unrecognised face.

**⚠️ Common mistakes:**
- Using IoU instead of containment for "face inside person": a face fully inside a body has a
  tiny IoU, so every frame would say "face not visible".

---

### Step 28: Snapshots
**Goal:** save the frame that confirmed a violation as a JPEG under a random name, and refuse any
other kind of name.
**File:** `proctoring-demo/backend/app/services/snapshots.py` (create)
**Code:**
```python
"""Snapshots: the frame that confirmed a violation, saved as a JPEG under a random 128-bit name.

Marsad stores a short video clip instead (marsad/backend/app/features/proctoring/clips/). Two of its
storage rules are kept here (repositories/clip_file_storage.py): the database holds only a random
key, and a key of any other shape is refused before it can touch the filesystem.
"""

import re
import secrets
from pathlib import Path

from PIL import Image

from app import config

_KEY = re.compile(r"[0-9a-f]{32}")


def snapshot_path(key: str) -> Path:
    if not _KEY.fullmatch(key or ""):
        raise ValueError("not a snapshot key")  # never build a path from an unexpected string
    return config.SNAPSHOT_DIR / f"{key}.jpg"


def save_snapshot(image: Image.Image) -> str:
    key = secrets.token_hex(16)  # 16 random bytes = 128 bits = 32 hexadecimal characters
    config.SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    image.save(snapshot_path(key), format="JPEG", quality=85)
    return key
```
**Explanation:**
- **Random names, not `violation_7.jpg`:** a guessable name is an invitation to guess. 128 random
  bits cannot be guessed.
- **`snapshot_path` validates the key** with a strict pattern. A key such as `../../.env` can never
  become a path. That is the classic "path traversal" bug, prevented by construction.
- **Where the files live:** `backend/snapshots/`, which is git-ignored. They are pictures of real
  people. Delete them with the exam when you are done (see the [exercises](#practice-exercises)).

**Run / Test:**
```bash
python -c "from PIL import Image; from app.services.snapshots import save_snapshot, snapshot_path; key = save_snapshot(Image.new('RGB', (64, 48), 'gray')); print(len(key), snapshot_path(key).is_file()); snapshot_path('../../.env')"
```
**✅ You should now see:** `32 True`, then `ValueError: not a snapshot key`. The second half is the
safety check working. Delete the grey test file from `backend/snapshots/`.
**⚠️ Common mistakes:**
- Storing the image in the database as a `BYTEA` column: it works, but it bloats every backup and
  every query that touches the table. Store a key and keep the files apart, as Marsad does.

---

### Step 29: Sending email over SMTP
**Goal:** one function that sends an email or raises an error saying why, plus a local test server.
**File:** `proctoring-demo/backend/app/services/email.py` (create)
**Code:**
```python
"""Send one email over SMTP.

Mirrors EmailChannel in marsad/backend/app/core/notifications/channels.py (aiosmtplib there); the
standard library's smtplib does the same job synchronously.
"""

import smtplib
import ssl
from email.message import EmailMessage

from app import config


class EmailError(Exception):
    """The email was NOT sent. The message says why, and is stored in notifications_log."""


def send_email(*, to: str, subject: str, body: str) -> None:
    if not config.SMTP_HOST or not config.SMTP_FROM:
        raise EmailError("SMTP_HOST and SMTP_FROM must be set in backend/.env")  # fail loudly
    message = EmailMessage()
    message["From"] = config.SMTP_FROM
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20) as smtp:
            if config.SMTP_STARTTLS:
                smtp.starttls(context=ssl.create_default_context())
            if config.SMTP_USERNAME:
                smtp.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            smtp.send_message(message)
    except (smtplib.SMTPException, OSError) as exc:
        raise EmailError(f"SMTP refused the message: {type(exc).__name__}: {exc}") from exc
```
**Explanation:**
- **Two outcomes: it returns (sent) or raises `EmailError` (not sent),** the same contract as
  Marsad's channels. Nothing is ever silently "sent".
- **Local testing** uses `aiosmtpd`, which prints messages instead of delivering them.
- **Gmail:**
  1. turn on 2-Step Verification;
  2. create an **App password**;
  3. set `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_STARTTLS=true`,
     `SMTP_USERNAME=you@gmail.com`, `SMTP_PASSWORD=<the 16-letter app password>` and
     `SMTP_FROM=you@gmail.com`.

**Run / Test:** second terminal (venv active): `python -m aiosmtpd -n -l localhost:1025`. Then:
```bash
python -c "from app.services.email import send_email; send_email(to='instructor@example.com', subject='Test', body='Hello from the proctoring demo'); print('sent')"
```
**✅ You should now see:** `sent`, and the message between `---------- MESSAGE FOLLOWS ----------`
and `------------ END MESSAGE ------------` in the aiosmtpd terminal.
**⚠️ Common mistakes:**
- `SMTP_STARTTLS=true` against aiosmtpd: it speaks no TLS by default. Use `false` locally.

---

### Step 30: The violation threshold email
**Goal:** when an exam's model-raised violations reach `VIOLATION_EMAIL_THRESHOLD`, email the
instructor **once** for that exam, logged whether it worked or not.
**File:** `proctoring-demo/backend/app/services/exam_alerts.py` (create)
**Code:**
```python
"""The violation threshold email: once per exam, when model-raised violations reach the threshold.

The pattern is Marsad's outbox (marsad/backend/app/core/notifications/outbox.py): decide and log
inside a transaction, deliver after the commit, record sent or failed with the reason.
"""

from app import config
from app.db import get_conn
from app.services.email import EmailError, send_email

KIND_LABELS = {
    "face_not_visible": "Face not visible",
    "multiple_persons": "More than one person",
    "phone_detected": "Phone visible",
    "wrong_person": "Face does not match the examinee",
}


def maybe_send_threshold_email(exam_id: int) -> dict | None:
    """Send the email if this exam just reached the threshold. Returns an event for the monitor, or None."""
    with get_conn() as conn:
        # FOR UPDATE: two frames finishing at the same moment cannot both decide to send it.
        exam = conn.execute(
            """
            SELECT e.id, e.title, e.alert_email_sent_at, x.name AS examinee_name
            FROM exams e JOIN examinees x ON x.id = e.examinee_id
            WHERE e.id = %s
            FOR UPDATE OF e
            """,
            (exam_id,),
        ).fetchone()
        if exam is None or exam["alert_email_sent_at"] is not None:
            return None  # once per exam
        rows = conn.execute(
            "SELECT kind, COUNT(*) AS n FROM violations WHERE exam_id = %s AND kind <> 'instructor_flag' GROUP BY kind ORDER BY kind",
            (exam_id,),
        ).fetchall()
        total = sum(row["n"] for row in rows)
        if total < config.VIOLATION_EMAIL_THRESHOLD:
            return None
        conn.execute("UPDATE exams SET alert_email_sent_at = now() WHERE id = %s", (exam_id,))
        log_id = conn.execute(
            "INSERT INTO notifications_log (exam_id, kind, recipient, status) VALUES (%s, 'violation_threshold', %s, 'pending') RETURNING id",
            (exam_id, config.INSTRUCTOR_EMAIL or None),
        ).fetchone()["id"]

    # Deliver AFTER the commit. Counts and a link only: no image and no snapshot, ever.
    lines = "\n".join(f"- {KIND_LABELS.get(row['kind'], row['kind'])}: {row['n']}" for row in rows)
    subject = f"Exam needs review: {exam['title']}"
    body = (
        f"The exam \"{exam['title']}\" ({exam['examinee_name']}) now has {total} items flagged for review:\n"
        f"{lines}\n\n"
        f"Review them in the report: {config.REPORT_BASE_URL}/exams/{exam_id}/report\n\n"
        "Nothing has been decided. Each item is a question for you, not a verdict."
    )
    status, error = "sent", None
    try:
        if not config.INSTRUCTOR_EMAIL:
            raise EmailError("INSTRUCTOR_EMAIL is not set")
        send_email(to=config.INSTRUCTOR_EMAIL, subject=subject, body=body)
    except EmailError as exc:
        status, error = "failed", str(exc)
    with get_conn() as conn:
        conn.execute(
            "UPDATE notifications_log SET status = %s, error = %s, sent_at = CASE WHEN %s = 'sent' THEN now() END WHERE id = %s",
            (status, error, status, log_id),
        )
    return {"type": f"email.{status}", "violations": total, "error": error}
```
**Explanation:**
- **Once per exam:** `alert_email_sent_at` is set in the same transaction that decides to send.
  `FOR UPDATE` locks the exam row, so two frames finishing together cannot both send.
- **Model-raised violations only:** the instructor's own flags are not counted, because they
  already know about them.
- **Queue, commit, deliver:** the `pending` log row is committed before the email is sent, then
  becomes `sent` or `failed` with the reason. A missing `INSTRUCTOR_EMAIL` is a logged failure,
  not a silent skip.
- **What the email contains:** counts and a link to the report page, **never the snapshots**.

> **Marsad deliberately does not do this.** Its live proctoring alerts and evidence clips are
> in-platform only and are never emailed or sent by WhatsApp (root `CLAUDE.md`, invariant 3:
> "push vs pull"). The demo adds the email because you asked for it, and keeps the part of Marsad's
> rule that matters most: no image of the examinee ever leaves the server.

**Run / Test:** this runs from the live loop in Step 31. Check the import:
```bash
python -c "import app.services.exam_alerts; print('ok')"
```
**✅ You should now see:** `ok`
**⚠️ Common mistakes:**
- Putting the snapshot in the email "for convenience": it would then live in mail servers and
  inboxes you do not control. Keep evidence inside the platform.

---

### Step 31: One exam frame end to end
**Goal:** the heart of the demo. For one JPEG from the examinee's camera:
1. detect faces, people and phones;
2. while verifying, recognise the examinee;
3. while monitoring, run the checks through the watcher;
4. write violations with snapshots;
5. trigger the threshold email.

**File:** `proctoring-demo/backend/app/services/live.py` (create)
**Code:**
```python
"""One exam-camera frame, end to end.

Mirrors marsad/backend/app/features/proctoring/routes/camera_stream.py (stream_exam_frames) and
services/live_proctoring_service.py (process_exam_frame, _recognise_arrivals, _watch_seats).
Nothing here decides that anybody cheated: every violation starts as 'unreviewed'.
"""

import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime

from PIL import Image
from psycopg.types.json import Jsonb

from app import config
from app.db import get_conn
from app.ml.checks import frame_observations
from app.ml.faces import decode_image, find_faces
from app.ml.geometry import area
from app.ml.model import load_models
from app.ml.objects import detect_objects
from app.ml.watcher import Watcher, default_durations
from app.services.exam_alerts import maybe_send_threshold_email
from app.services.identity import check_identity
from app.services.snapshots import save_snapshot


class ExamClosedError(Exception):
    """The exam does not exist or has ended: the camera must stop."""


@dataclass
class LiveExam:
    """In-memory state of one running exam. Never stored; a restart begins it again from zero."""

    exam_id: int
    examinee_id: int
    watcher: Watcher
    last_identity_check: datetime | None = None
    identity_verdict: str | None = None  # the latest verdict of Step 22
    identity_confidence: float | None = None
    last_frame: Image.Image | None = None  # memory only: the snapshot for "Flag incident" (Step 36)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def identity_due(self, now: datetime) -> bool:
        if self.last_identity_check is None:
            return True
        return (now - self.last_identity_check).total_seconds() >= config.IDENTITY_CHECK_SECONDS


_live: dict[int, LiveExam] = {}
_registry_lock = threading.Lock()


def live_exam_for(exam_id: int, examinee_id: int) -> LiveExam:
    with _registry_lock:
        live = _live.get(exam_id)
        if live is None:
            watcher = Watcher(
                default_durations(),
                gap_tolerance=config.PROCTOR_GAP_TOLERANCE_SECONDS,
                cooldown=config.PROCTOR_COOLDOWN_SECONDS,
            )
            live = LiveExam(exam_id, examinee_id, watcher)
            _live[exam_id] = live
        return live


def existing_live_exam(exam_id: int) -> LiveExam | None:
    with _registry_lock:
        return _live.get(exam_id)


def forget(exam_id: int) -> None:
    with _registry_lock:
        _live.pop(exam_id, None)


@dataclass(frozen=True)
class FrameResult:
    status: str  # the exam's status after this frame
    events: list[dict]  # for the instructor's screen: verified, violation opened/closed, email
    summary: dict  # what this frame showed, also for the instructor's screen


def process_frame(exam_id: int, data: bytes) -> FrameResult:
    now = datetime.now(UTC)
    image = decode_image(data)  # raises BadImageError for a non-image
    with get_conn() as conn:
        exam = conn.execute("SELECT id, examinee_id, status FROM exams WHERE id = %s", (exam_id,)).fetchone()
    if exam is None or exam["status"] == "ended":
        forget(exam_id)
        raise ExamClosedError
    live = live_exam_for(exam_id, exam["examinee_id"])
    events: list[dict] = []

    with live.lock:  # one frame of this exam at a time, even if two cameras stream into it
        live.last_frame = image
        status = exam["status"]
        # Embedding faces is the expensive part: only while verifying, and every few seconds after.
        check_now = status == "verifying" or live.identity_due(now)
        faces = find_faces(image, embed=check_now)
        objects = detect_objects(image)

        # 1. Identity (Marsad: pre-attendance recognition; here also re-checked while monitoring).
        if check_now and faces:
            largest = max(faces, key=lambda face: area(face.box))  # the person nearest the camera
            with get_conn() as conn:
                check = check_identity(
                    conn, largest.embedding,
                    expected_examinee_id=exam["examinee_id"], model_version=load_models().model_version,
                )
                live.last_identity_check = now
                live.identity_verdict = check.verdict
                live.identity_confidence = check.decision.similarity
                if status == "verifying" and check.verdict == "match":
                    verified = conn.execute(
                        """
                        UPDATE exams SET status = 'monitoring', verified_at = %s, identity_confidence = %s
                        WHERE id = %s AND status = 'verifying'
                        RETURNING id
                        """,
                        (now, check.decision.similarity, exam_id),
                    ).fetchone()
                    if verified is not None:
                        status = "monitoring"
                        events.append({"type": "exam.verified", "confidence": round(check.decision.similarity, 3), "at": now.isoformat()})

        # 2. The checks, through the watcher (Marsad: _watch_seats).
        if status == "monitoring":
            observations = frame_observations(
                faces=[face.box for face in faces],
                people=objects.people,
                phones=objects.phones,
                identity_verdict=live.identity_verdict,
                identity_confidence=live.identity_confidence,
                face_in_person=config.FACE_IN_PERSON,
            )
            opened, closed = live.watcher.observe(observations, now)
            if opened or closed:
                with get_conn() as conn:
                    for event in opened:
                        key = save_snapshot(image)  # the frame that confirmed it
                        violation = conn.execute(
                            """
                            INSERT INTO violations (exam_id, kind, confidence, started_at, held_seconds, snapshot_key, details)
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                            RETURNING id
                            """,
                            (
                                exam_id, event.kind, event.confidence, event.started_at, event.held_seconds, key,
                                Jsonb({
                                    "faces": len(faces),
                                    "people": len(objects.people),
                                    "phones": len(objects.phones),
                                    "identity": live.identity_verdict,
                                }),
                            ),
                        ).fetchone()
                        events.append({
                            "type": "violation.opened",
                            "violation_id": violation["id"],
                            "kind": event.kind,
                            "confidence": round(event.confidence, 3),
                            "started_at": event.started_at.isoformat(),
                            "held_seconds": round(event.held_seconds, 1),
                        })
                    for event in closed:
                        conn.execute(
                            """
                            UPDATE violations SET ended_at = %s
                            WHERE id = (SELECT id FROM violations
                                        WHERE exam_id = %s AND kind = %s AND ended_at IS NULL
                                        ORDER BY started_at DESC LIMIT 1)
                            """,
                            (event.ended_at, exam_id, event.kind),
                        )
                        events.append({"type": "violation.closed", "kind": event.kind, "ended_at": event.ended_at.isoformat()})

        summary = {
            "type": "exam.frame",
            "status": status,
            "faces": len(faces),
            "people": len(objects.people),
            "phones": len(objects.phones),
            "identity": live.identity_verdict,
            "identity_confidence": None if live.identity_confidence is None else round(live.identity_confidence, 3),
            "watching": live.watcher.pending(),
            "at": now.isoformat(),
        }

    # 3. The threshold email, after the violations above are committed.
    if any(event["type"] == "violation.opened" for event in events):
        email = maybe_send_threshold_email(exam_id)
        if email is not None:
            events.append(email)
    return FrameResult(status, events, summary)
```
**Explanation:**
- **One decode, two detectors:** the JPEG is decoded once, then MTCNN (faces) and YOLO (people,
  phones) both look at it. Marsad's `ProctoringPipeline.scene` does the same.
- **Faces are embedded only when needed:** every frame while verifying, then every
  `IDENTITY_CHECK_SECONDS` (5 s). The other frames only need face boxes, which makes them roughly
  twice as fast.
- **Verification is a state change in the database** (`verifying → monitoring`) with
  `verified_at` and the score. The `WHERE status = 'verifying'` makes it happen exactly once.
- **The largest face** is used for identity: the person closest to the camera is the one sitting
  the exam. If a second person is there, `multiple_persons` covers it.
- **The identity verdict is remembered** (`live.identity_verdict`) between checks, so a
  `wrong_person` condition stays visible on every frame in between. Otherwise the 5-second gap
  would look like "the condition stopped".
- **Order of writes:** the violation row is committed first, then the events are published (in
  Step 32), then the email check runs. Marsad orders it the same way: "the live alert never waits
  for a clip".
- **`live.lock`** keeps one exam's frames in order, even with two cameras. Frames of different
  exams still run in parallel.
- **`Jsonb(...)`** stores the frame's counts as JSON in `details`, so the report can say "2 people,
  0 phones" next to a violation.

**Run / Test:** the socket comes in Step 32. Check the import:
```bash
python -c "import app.services.live; print('ok')"
```
**✅ You should now see:** `ok`
**⚠️ Common mistakes:**
- Embedding on every frame "to be safe": the frame rate halves and the watcher sees fewer samples.
  Detection is cheap; embedding is not.
- Saving the snapshot *after* the database insert and storing the key with an `UPDATE`: a crash in
  between leaves a violation with no evidence. Save first, then insert with the key.

---

### Step 32: The camera and alerts WebSockets
**Goal:** the examinee's camera socket (frames in, a status ack out) and the instructor's alerts
socket (live events out), plus two probe scripts to test them from the terminal.
**File:** `proctoring-demo/backend/app/routers/ws.py` (create), `proctoring-demo/backend/app/main.py` (edit), `proctoring-demo/backend/scripts/exam_probe.py` (create), `proctoring-demo/backend/scripts/alert_probe.py` (create)
**Code:**
```python
"""The two WebSockets of an exam: the examinee's camera, and the instructor's live alerts.

Mirrors marsad/backend/app/features/realtime/routes/websocket_routes.py (/ws/camera and /ws/events).
"""

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app import config
from app.ml.faces import BadImageError
from app.services.hub import hub
from app.services.live import ExamClosedError, process_frame

router = APIRouter()


def _origin_allowed(websocket: WebSocket) -> bool:
    # CORS does not protect WebSockets, so the server checks the page's Origin itself, as Marsad
    # does (marsad/backend/app/core/realtime/protocol.py). Command-line probes send no Origin.
    origin = websocket.headers.get("origin")
    return origin is None or origin in config.CORS_ORIGINS


@router.websocket("/ws/exams/{exam_id}/camera")
async def exam_camera(websocket: WebSocket, exam_id: int) -> None:
    if not _origin_allowed(websocket):
        await websocket.close(code=1008)  # policy violation
        return
    await websocket.accept()
    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            data = message.get("bytes")
            if data is None:
                continue  # only binary messages are frames
            if len(data) > config.MAX_FRAME_BYTES:
                await websocket.send_json({"type": "ack", "error": "frame_too_large"})
                continue
            try:
                result = await run_in_threadpool(process_frame, exam_id, data)
            except BadImageError:
                await websocket.send_json({"type": "ack", "error": "bad_image"})
                continue
            except ExamClosedError:
                await websocket.send_json({"type": "exam_closed"})
                await websocket.close()
                return
            for event in result.events:  # committed already: now announce them
                hub.publish(exam_id, event)
            hub.publish(exam_id, result.summary)
            # The examinee's screen learns only the phase, never the alerts. Marsad tells a camera
            # device the status, never the events.
            await websocket.send_json({"type": "ack", "status": result.status})
    except WebSocketDisconnect:
        return


@router.websocket("/ws/exams/{exam_id}/alerts")
async def exam_alerts(websocket: WebSocket, exam_id: int) -> None:
    if not _origin_allowed(websocket):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    queue = hub.subscribe(exam_id)
    # receive() completes when the screen disconnects (it never sends anything else).
    receiver = asyncio.create_task(websocket.receive())
    try:
        await websocket.send_json({"type": "ready"})
        while True:
            getter = asyncio.create_task(queue.get())
            done, _ = await asyncio.wait({getter, receiver}, return_when=asyncio.FIRST_COMPLETED)
            if receiver in done:
                getter.cancel()
                return  # the screen went away: stop at once, even if no event is coming
            await websocket.send_json(getter.result())
    except (WebSocketDisconnect, RuntimeError):
        return
    finally:
        receiver.cancel()
        hub.unsubscribe(exam_id, queue)
```
```python
"""The FastAPI application (mirrors marsad/backend/app/main.py create_app, much smaller)."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app import config
from app.db import get_conn
from app.ml.model import load_models, load_yolo
from app.routers import enrollment, examinees, exams, ws
from app.services.hub import hub

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    hub.bind_loop(asyncio.get_running_loop())  # live alerts are delivered on this loop
    # Load every model before the first frame (Marsad: INFERENCE_WARMUP), so a missing file shows
    # up at startup, not when an exam has already begun.
    models = await run_in_threadpool(load_models)
    await run_in_threadpool(load_yolo)
    logger.info("face model %s, model_version %s; YOLO %s", models.source, models.model_version[:16], config.YOLO_WEIGHTS)
    yield


app = FastAPI(title="Proctoring demo", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(examinees.router)
app.include_router(enrollment.router)
app.include_router(exams.router)
app.include_router(ws.router)


@app.get("/health")
def health() -> dict:
    models = load_models()
    with get_conn() as conn:
        row = conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
    return {
        "status": "ok",
        "pgvector": row["extversion"] if row else None,
        "face_model": models.source,
        "model_version": models.model_version[:16],
        "yolo": config.YOLO_WEIGHTS,
    }
```
```python
"""Stream one image to an exam's camera socket, frame after frame, and print each ack.

    python -m scripts.exam_probe EXAM_ID IMAGE [--frames 10] [--interval 1.0]
"""

import argparse
import json
import time
from pathlib import Path

from websockets.sync.client import connect  # installed with uvicorn[standard]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("exam_id", type=int)
    parser.add_argument("image", type=Path)
    parser.add_argument("--frames", type=int, default=10)
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args()
    data = args.image.read_bytes()
    with connect(f"ws://localhost:8020/ws/exams/{args.exam_id}/camera") as socket:
        for number in range(1, args.frames + 1):
            socket.send(data)  # one binary message = one frame
            ack = json.loads(socket.recv())
            print(number, ack)
            if ack.get("type") == "exam_closed":
                break
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
```
```python
"""Print an exam's live alerts as they arrive (Ctrl+C to stop).

    python -m scripts.alert_probe EXAM_ID          # events only
    python -m scripts.alert_probe EXAM_ID --all    # also the per-frame summaries
"""

import argparse
import json

from websockets.sync.client import connect


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("exam_id", type=int)
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    with connect(f"ws://localhost:8020/ws/exams/{args.exam_id}/alerts") as socket:
        while True:
            event = json.loads(socket.recv())
            if args.all or event.get("type") != "exam.frame":
                print(event)


if __name__ == "__main__":
    main()
```
**Explanation:**
- **The camera socket** is the same ack protocol as Marsad's `/ws/camera`: one frame in flight, the
  next sent only after the ack, so a slow CPU means fewer frames, never a backlog.
- **`run_in_threadpool(process_frame, ...)`**: detection, embedding and the database all block, so
  they run on a worker thread while the event loop keeps every other socket alive.
- **The examinee's ack carries only `status`** (`verifying` or `monitoring`), never the events.
  Being shown "Phone visible!" live would turn monitoring into a game of avoiding the detector, and
  Marsad never shows proctoring events to students.
- **The alerts socket** waits on two things at once: the next event from the hub, *or* the screen
  disconnecting. Without the second, a closed tab would keep a coroutine waiting until the next
  event.
- **Events vs summaries:** `exam.frame` arrives on every frame (the live counters); the others
  (`exam.verified`, `violation.opened`, `violation.closed`, `email.sent`, `exam.ended`) are the
  alerts.

**Run / Test:** use three terminals in `backend`, with the venv active:
1. Start a fresh exam for examinee 1 (yourself):
   ```bash
   curl -X POST http://localhost:8020/exams -H "Content-Type: application/json" -d '{"examinee_id": 1, "title": "Probe test"}'
   ```
   Note its id; it is `2` below.
2. Terminal A: `python -m scripts.alert_probe 2`
3. Terminal B: `python -m scripts.exam_probe 2 me4.jpg --frames 3`. A photo of you verifies the
   exam.
4. Terminal B: `python -m scripts.exam_probe 2 phone.jpg --frames 8`. You holding a phone triggers
   a violation after 3 s.

**✅ You should now see:**
- In B: `1 {'type': 'ack', 'status': 'monitoring'}`, already on the first frame.
- In A: `{'type': 'exam.verified', 'confidence': 0.7…, 'exam_id': 2}`.
- With the phone photo: about 4 frames later, A prints
  `{'type': 'violation.opened', 'kind': 'phone_detected', 'confidence': 0.6…, 'held_seconds': 3.0, ...}`,
  and `backend/snapshots/` holds a new JPEG.
- Stop sending: about 5 s later the next frame you send closes it (`violation.closed`).

With the stranger's photo instead of yours, the exam stays `verifying`. Run
`python -m scripts.exam_probe 2 stranger.jpg --frames 15` after verifying, and after about 10 s
you get `violation.opened` with `kind: wrong_person`.
**⚠️ Common mistakes:**
- The phone photo never triggers: YOLO does not see the phone in it. Check with Step 11's test,
  and use a photo where it is upright and clear.
- Probing an *ended* exam: B prints `{'type': 'exam_closed'}`. Start a new exam.

---

# Part 7. The live pages

### Step 33: The WebSocket clients
**Goal:** a camera stream with the ack protocol, an alerts stream that reconnects by itself, and
the neutral labels every page uses.
**File:** `proctoring-demo/frontend/src/ws.js` (create), `proctoring-demo/frontend/src/labels.js` (create)
**Code:**
```js
// proctoring-demo/frontend/src/ws.js
// Mirrors marsad/frontend/src/shared/api/ws.js: openCameraStream (one frame in flight) and
// openEventStream (live events, reconnecting with a backoff).
import { WS_URL } from './api.js';

export function openExamCamera({ examId, grabFrame, onAck, onStatus, intervalMs = 400 }) {
  const socket = new WebSocket(`${WS_URL}/ws/exams/${examId}/camera`);
  let stopped = false;
  let timer = null;

  async function sendNext() {
    if (stopped || socket.readyState !== WebSocket.OPEN) return;
    let blob = null;
    try {
      blob = await grabFrame();
    } catch {
      blob = null;
    }
    if (stopped) return;
    if (!blob) {
      timer = setTimeout(sendNext, intervalMs);
      return;
    }
    socket.send(await blob.arrayBuffer());
  }

  socket.onopen = () => {
    onStatus?.('streaming');
    sendNext();
  };
  socket.onmessage = (message) => {
    const data = JSON.parse(message.data);
    if (data.type === 'ack') {
      onAck?.(data);
      timer = setTimeout(sendNext, intervalMs); // the next frame leaves only after this ack
    } else if (data.type === 'exam_closed') {
      stopped = true;
      onStatus?.('exam closed');
    }
  };
  socket.onerror = () => onStatus?.('error');
  socket.onclose = () => {
    if (!stopped) onStatus?.('closed');
  };

  return function stop() {
    stopped = true;
    clearTimeout(timer);
    socket.close();
  };
}

export function openAlertStream({ examId, onEvent, onStatus }) {
  let socket = null;
  let closed = false;
  let attempt = 0;
  let timer = null;

  function connect() {
    if (closed) return;
    socket = new WebSocket(`${WS_URL}/ws/exams/${examId}/alerts`);
    socket.onmessage = (message) => {
      const event = JSON.parse(message.data);
      if (event.type === 'ready') {
        attempt = 0;
        onStatus?.('live');
      } else {
        onEvent?.(event);
      }
    };
    socket.onclose = () => {
      if (closed) return;
      onStatus?.('reconnecting');
      // 1 s, 2 s, 4 s ... at most 15 s: an exam outlasts a flaky connection.
      timer = setTimeout(connect, Math.min(1000 * 2 ** attempt++, 15000));
    };
  }

  connect();
  return function stop() {
    closed = true;
    clearTimeout(timer);
    socket?.close();
  };
}
```
```js
// proctoring-demo/frontend/src/labels.js
// Neutral words only: a flag is something to look at, never a verdict. Marsad's UI is tested so
// that it never says "cheat", "violation" or "caught".
export const KIND_LABELS = {
  face_not_visible: 'Face not visible',
  multiple_persons: 'More than one person',
  phone_detected: 'Phone visible',
  wrong_person: 'Face does not match the examinee',
  instructor_flag: 'Flagged by the instructor',
};

export const IDENTITY_LABELS = {
  match: 'Matches the examinee',
  wrong_person: 'Looks like a different enrolled person',
  unknown: 'Not recognised',
  uncertain: 'Uncertain: a person should check',
};

export function kindLabel(kind) {
  return KIND_LABELS[kind] ?? kind;
}
```
**Explanation:**
- **`openExamCamera`** is the same back-pressure loop as Marsad's camera: send, wait for the ack,
  pause 400 ms, send again.
- **`openAlertStream` reconnects** with exponential backoff, so a monitor that lost Wi-Fi for a
  moment comes back by itself. `attempt` resets when the server says `ready`.
- **`labels.js`** keeps the wording in one place. The code says "violation" (it is a technical
  name); the screen says "Flagged for review" and "Phone visible".

**Run / Test:** modules only; the dev server must compile without errors.
**✅ You should now see:** no red overlay at http://localhost:5190.
**⚠️ Common mistakes:**
- Reconnecting with no delay: a dead server gets hammered hundreds of times per second. Keep the
  backoff.

---

### Step 34: The exams page and the examinee camera
**Goal:** start exams and see them all; and the page the examinee opens, which streams their
webcam and shows only the phase.
**File:** `proctoring-demo/frontend/src/pages/ExamsPage.jsx` (create), `proctoring-demo/frontend/src/pages/ExamCameraPage.jsx` (create), `proctoring-demo/frontend/src/App.jsx` (edit)
**Code:**
```jsx
// proctoring-demo/frontend/src/pages/ExamsPage.jsx
import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router';

import { getJson, sendJson } from '../api.js';

export default function ExamsPage() {
  const navigate = useNavigate();
  const [exams, setExams] = useState([]);
  const [examinees, setExaminees] = useState([]);
  const [examineeId, setExamineeId] = useState('');
  const [title, setTitle] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      const [examList, examineeList] = await Promise.all([getJson('/exams'), getJson('/examinees')]);
      setExams(examList);
      setExaminees(examineeList);
      setError('');
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function start(event) {
    event.preventDefault();
    try {
      const exam = await sendJson('/exams', 'POST', { examinee_id: Number(examineeId), title });
      setTitle('');
      navigate(`/exams/${exam.id}/monitor`);
    } catch (err) {
      setError(err.message);
    }
  }

  async function end(id) {
    if (!window.confirm('End this exam?')) return;
    try {
      await sendJson(`/exams/${id}/end`, 'POST');
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  const enrolled = examinees.filter((examinee) => examinee.enrolled);

  return (
    <section>
      <h1>Exams</h1>
      <form className="row" onSubmit={start}>
        <select value={examineeId} onChange={(event) => setExamineeId(event.target.value)} required>
          <option value="">Choose an enrolled examinee…</option>
          {enrolled.map((examinee) => (
            <option key={examinee.id} value={String(examinee.id)}>{examinee.name}</option>
          ))}
        </select>
        <input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Exam title" required maxLength={120} />
        <button type="submit">Start exam</button>
      </form>
      {enrolled.length === 0 && <p className="muted">Enroll an examinee's face first.</p>}
      {error && <p className="error">{error}</p>}
      <table>
        <thead>
          <tr>
            <th>Exam</th>
            <th>Examinee</th>
            <th>Status</th>
            <th>Started</th>
            <th>Flagged</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {exams.map((exam) => (
            <tr key={exam.id}>
              <td>{exam.title}</td>
              <td>{exam.examinee_name}</td>
              <td>{exam.status}</td>
              <td>{new Date(exam.started_at).toLocaleString()}</td>
              <td>
                {exam.violations}
                {exam.unreviewed > 0 && <span className="warn"> ({exam.unreviewed} to review)</span>}
              </td>
              <td className="row">
                {exam.status !== 'ended' && <Link to={`/exams/${exam.id}/camera`}>Examinee camera</Link>}
                {exam.status !== 'ended' && <Link to={`/exams/${exam.id}/monitor`}>Monitor</Link>}
                <Link to={`/exams/${exam.id}/report`}>Report</Link>
                {exam.status !== 'ended' && (
                  <button className="secondary" onClick={() => end(exam.id)}>End</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
```
```jsx
// proctoring-demo/frontend/src/pages/ExamCameraPage.jsx
// The examinee's page. It shows the phase only, never the flags (Marsad: proctoring events are never
// shown to a student, and a camera device is told only the status).
import { useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router';

import { useCamera } from '../hooks/useCamera.js';
import { openExamCamera } from '../ws.js';

const MESSAGES = {
  idle: 'Sit facing the camera, then press Start.',
  streaming: 'Connecting…',
  verifying: 'Look at the camera: checking that you are the registered examinee…',
  monitoring: 'Identity confirmed. The exam is in progress. Keep your face visible.',
  closed: 'The exam has ended. You may close this page.',
  error: 'Connection problem. Press Start again.',
};

export default function ExamCameraPage() {
  const { examId } = useParams();
  const camera = useCamera();
  const stopRef = useRef(null);
  const [phase, setPhase] = useState('idle');

  function stop() {
    stopRef.current?.();
    stopRef.current = null;
    camera.stop();
  }

  async function start() {
    if (!(await camera.start())) return;
    stopRef.current = openExamCamera({
      examId,
      grabFrame: camera.capture,
      onAck: (ack) => {
        if (ack.status) setPhase(ack.status);
      },
      onStatus: (status) => {
        if (status === 'exam closed') {
          setPhase('closed');
          stop();
        } else if (status === 'error' || status === 'closed') {
          setPhase((current) => (current === 'closed' ? current : 'error'));
        } else if (status === 'streaming') {
          setPhase('streaming');
        }
      },
    });
  }

  useEffect(() => () => stopRef.current?.(), []);

  return (
    <section>
      <h1>Exam camera</h1>
      <p className={phase === 'monitoring' ? 'ok' : phase === 'error' ? 'error' : 'muted'}>{MESSAGES[phase]}</p>
      {camera.error && <p className="error">{camera.error}</p>}
      <div className="row">
        {camera.active ? (
          <button className="secondary" onClick={stop}>Stop</button>
        ) : (
          phase !== 'closed' && <button onClick={start}>Start</button>
        )}
      </div>
      <video ref={camera.videoRef} className="preview" muted playsInline />
    </section>
  );
}
```
```jsx
// proctoring-demo/frontend/src/App.jsx
import { NavLink, Route, Routes } from 'react-router';

import EnrollPage from './pages/EnrollPage.jsx';
import ExamCameraPage from './pages/ExamCameraPage.jsx';
import ExamineesPage from './pages/ExamineesPage.jsx';
import ExamsPage from './pages/ExamsPage.jsx';

export default function App() {
  return (
    <>
      <header>
        <strong>Proctoring demo</strong>
        <nav>
          <NavLink to="/" end>Examinees</NavLink>
          <NavLink to="/exams">Exams</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<ExamineesPage />} />
          <Route path="/enroll/:examineeId" element={<EnrollPage />} />
          <Route path="/exams" element={<ExamsPage />} />
          <Route path="/exams/:examId/camera" element={<ExamCameraPage />} />
        </Routes>
      </main>
    </>
  );
}
```
**Explanation:**
- **Only enrolled examinees can be chosen,** because the backend refuses an exam for someone with
  no face (409 `not_enrolled`), and the page avoids offering it.
- **Starting an exam opens the monitor** (the instructor's view, Step 35). The **Examinee camera**
  link is the page you would open on the examinee's own computer. On one laptop, open it in a
  second tab.
- **The camera page knows only the phase.** It goes from verifying to "Identity confirmed" to "The
  exam has ended", and never shows a flag.

**Run / Test:**
1. **Exams**: choose yourself, title "Rehearsal", **Start exam**. You land on `/exams/3/monitor`,
   which is still empty (Step 35).
2. Go back to **Exams**, click **Examinee camera**, then **Start**, and look at the camera.

**✅ You should now see:** "Look at the camera: checking…" and, within a second or two, "Identity
confirmed. The exam is in progress." On the exams page the status is now `monitoring`.
**⚠️ Common mistakes:**
- The message stays on "checking" for a long time: the identity verdict is `uncertain` (below
  0.70). Re-enroll with webcam captures in the same light, or check the scores with Step 22.

---

### Step 35: The instructor monitor
**Goal:** the instructor's live view: identity, counts, a feed of flags as they happen, and the
**Flag incident** and **End exam** buttons.
**File:** `proctoring-demo/frontend/src/pages/MonitorPage.jsx` (create), `proctoring-demo/frontend/src/App.jsx` (edit)
**Code:**
```jsx
// proctoring-demo/frontend/src/pages/MonitorPage.jsx
import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router';

import { getJson, sendJson } from '../api.js';
import { IDENTITY_LABELS, kindLabel } from '../labels.js';
import { openAlertStream } from '../ws.js';

function describe(event) {
  switch (event.type) {
    case 'exam.started':
      return 'Exam started: waiting for the examinee to be recognised.';
    case 'exam.verified':
      return `Examinee recognised (score ${event.confidence}). Monitoring started.`;
    case 'violation.opened':
      return `Flagged for review: ${kindLabel(event.kind)}${event.held_seconds ? ` (held ${event.held_seconds} s)` : ''}`;
    case 'violation.closed':
      return `Ended: ${kindLabel(event.kind)}`;
    case 'email.sent':
      return `Email sent to the instructor (${event.violations} items flagged).`;
    case 'email.failed':
      return `Email NOT sent: ${event.error}`;
    case 'exam.ended':
      return 'The exam has ended.';
    default:
      return event.type;
  }
}

export default function MonitorPage() {
  const { examId } = useParams();
  const [exam, setExam] = useState(null);
  const [frame, setFrame] = useState(null); // the latest exam.frame summary
  const [alerts, setAlerts] = useState([]); // newest first
  const [connection, setConnection] = useState('connecting');
  const [error, setError] = useState('');

  const loadExam = useCallback(async () => {
    try {
      setExam(await getJson(`/exams/${examId}`));
    } catch (err) {
      setError(err.message);
    }
  }, [examId]);

  useEffect(() => {
    loadExam();
  }, [loadExam]);

  useEffect(
    () =>
      openAlertStream({
        examId,
        onStatus: setConnection,
        onEvent: (event) => {
          if (event.type === 'exam.frame') {
            setFrame(event);
            return;
          }
          setAlerts((current) => [{ ...event, receivedAt: new Date() }, ...current].slice(0, 100));
          if (['exam.verified', 'exam.ended', 'violation.opened'].includes(event.type)) loadExam();
        },
      }),
    [examId, loadExam],
  );

  async function flag() {
    const note = window.prompt('What did you see? (kept with the flag)');
    if (!note?.trim()) return;
    try {
      await sendJson(`/exams/${examId}/flags`, 'POST', { note: note.trim() });
    } catch (err) {
      setError(err.message);
    }
  }

  async function end() {
    if (!window.confirm('End this exam?')) return;
    try {
      await sendJson(`/exams/${examId}/end`, 'POST');
      await loadExam();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!exam) return <p className={error ? 'error' : 'muted'}>{error || 'Loading…'}</p>;

  return (
    <section>
      <p>
        <Link to="/exams">← Exams</Link>
      </p>
      <h1>{exam.title}</h1>
      <p className="muted">
        {exam.examinee_name} · {exam.status} · alerts {connection}
      </p>
      <div className="row">
        {exam.status !== 'ended' && <button onClick={flag}>Flag incident</button>}
        {exam.status !== 'ended' && <button className="secondary" onClick={end}>End exam</button>}
        <Link to={`/exams/${examId}/report`}>Report</Link>
      </div>
      {error && <p className="error">{error}</p>}

      <div className="grid">
        <div className="stat">
          Identity
          <b>{frame?.identity ? IDENTITY_LABELS[frame.identity] : '—'}</b>
          {frame?.identity_confidence !== null && frame?.identity_confidence !== undefined && <span className="muted">score {frame.identity_confidence}</span>}
        </div>
        <div className="stat">Faces<b>{frame?.faces ?? '—'}</b></div>
        <div className="stat">People<b>{frame?.people ?? '—'}</b></div>
        <div className="stat">Phones<b>{frame?.phones ?? '—'}</b></div>
        <div className="stat">Being watched<b>{frame?.watching ?? '—'}</b><span className="muted">not long enough yet</span></div>
        <div className="stat">Flagged so far<b>{exam.violations}</b></div>
      </div>
      {!frame && exam.status !== 'ended' && <p className="muted">No frames yet: open the examinee camera.</p>}

      <h2>Live feed</h2>
      {alerts.length === 0 && <p className="muted">Nothing yet.</p>}
      {alerts.map((event, index) => (
        <div key={index} className={event.type === 'violation.opened' ? 'alert' : 'alert info'}>
          <span className="muted">{event.receivedAt.toLocaleTimeString()}</span> {describe(event)}
        </div>
      ))}
    </section>
  );
}
```
```jsx
// proctoring-demo/frontend/src/App.jsx
import { NavLink, Route, Routes } from 'react-router';

import EnrollPage from './pages/EnrollPage.jsx';
import ExamCameraPage from './pages/ExamCameraPage.jsx';
import ExamineesPage from './pages/ExamineesPage.jsx';
import ExamsPage from './pages/ExamsPage.jsx';
import MonitorPage from './pages/MonitorPage.jsx';

export default function App() {
  return (
    <>
      <header>
        <strong>Proctoring demo</strong>
        <nav>
          <NavLink to="/" end>Examinees</NavLink>
          <NavLink to="/exams">Exams</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<ExamineesPage />} />
          <Route path="/enroll/:examineeId" element={<EnrollPage />} />
          <Route path="/exams" element={<ExamsPage />} />
          <Route path="/exams/:examId/camera" element={<ExamCameraPage />} />
          <Route path="/exams/:examId/monitor" element={<MonitorPage />} />
        </Routes>
      </main>
    </>
  );
}
```
**Explanation:**
- **Two kinds of incoming messages:**
  - `exam.frame` refreshes the counters (identity, faces, people, phones, how many conditions are
    being watched);
  - everything else is appended to the **live feed**, newest first.
- **"Being watched"** shows the watcher at work: a condition that has started but not lasted long
  enough to be flagged. Watch it count before a flag appears.
- **`useEffect(() => openAlertStream(...), [...])`**: `openAlertStream` returns its `stop`
  function, and React calls it as the cleanup when the page closes.
- **The wording stays neutral:** "Flagged for review: Phone visible", never an accusation.
- **Flag incident** posts to an endpoint added in Step 36. Until then it shows an error.

**Run / Test:** keep the examinee camera running (Step 34) in one tab and open **Monitor** in another.
1. Hold your phone up to the camera for 4 seconds.
2. Turn fully away for 30 seconds, or lower `PROCTOR_FACE_NOT_VISIBLE_SECONDS` to 5 in `.env` and
   restart first.
3. Ask someone to stand behind you for 7 seconds.

**✅ You should now see:**
- the counters change live, with "Being watched" going to 1 just before each flag;
- three entries in the feed: "Flagged for review: Phone visible (held 3.0 s)", "… Face not
  visible …" and "… More than one person …";
- after the third, "Email sent to the instructor (3 items flagged)", and the email in the aiosmtpd
  terminal, if it is running.

**⚠️ Common mistakes:**
- The monitor says `alerts reconnecting` forever: the backend is down, or `CORS_ORIGINS` does not
  list `http://localhost:5190`, so the socket is refused with 1008.

---

# Part 8. Report and review

### Step 36: Flags, review and snapshots endpoints
**Goal:**
- the instructor's **Flag incident** (with a snapshot of the latest frame);
- **confirm or dismiss** a flag;
- serve a flag's **snapshot**.

**File:** `proctoring-demo/backend/app/routers/violations.py` (create), `proctoring-demo/backend/app/main.py` (edit, final version)
**Code:**
```python
"""Flags, review and snapshots.

Mirrors marsad/backend/app/features/proctoring/services/event_review_service.py (review_event: only a
person moves a flag out of 'unreviewed', and never back), clips/services/flag_service.py (the
instructor's "Flag incident"), and the clip routes (evidence served by the API, never a public URL).
"""

from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from app.db import get_conn
from app.services.exams import ExamNotFoundError, get_exam
from app.services.hub import hub
from app.services.live import existing_live_exam
from app.services.snapshots import save_snapshot, snapshot_path

router = APIRouter(tags=["violations"])


class FlagIn(BaseModel):
    note: str = Field(min_length=1, max_length=500)


class ReviewIn(BaseModel):
    review_status: Literal["confirmed", "dismissed"]  # "unreviewed" is not allowed: no going back
    note: str | None = Field(default=None, max_length=500)


@router.post("/exams/{exam_id}/flags", status_code=201)
def flag_incident(exam_id: int, body: FlagIn) -> dict:
    try:
        exam = get_exam(exam_id)
    except ExamNotFoundError:
        raise HTTPException(404, "No such exam") from None
    if exam["status"] == "ended":
        raise HTTPException(409, "This exam has ended")
    live = existing_live_exam(exam_id)
    key = save_snapshot(live.last_frame) if live is not None and live.last_frame is not None else None
    with get_conn() as conn:
        row = conn.execute(
            """
            INSERT INTO violations (exam_id, kind, confidence, started_at, snapshot_key, details, note)
            VALUES (%s, 'instructor_flag', NULL, now(), %s, %s, %s)
            RETURNING id, kind, started_at, note
            """,
            (exam_id, key, Jsonb({"flagged_by": "instructor"}), body.note.strip()),
        ).fetchone()
    hub.publish(exam_id, {
        "type": "violation.opened",
        "violation_id": row["id"],
        "kind": "instructor_flag",
        "confidence": None,
        "started_at": row["started_at"].isoformat(),
        "held_seconds": None,
    })
    return row


@router.patch("/violations/{violation_id}")
def review(violation_id: int, body: ReviewIn) -> dict:
    with get_conn() as conn:
        row = conn.execute(
            """
            UPDATE violations
            SET review_status = %s, reviewed_at = now(), note = COALESCE(%s, note)
            WHERE id = %s
            RETURNING id, exam_id, kind, review_status, reviewed_at, note
            """,
            (body.review_status, body.note.strip() if body.note else None, violation_id),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "No such flag")
    return row


@router.get("/violations/{violation_id}/snapshot")
def snapshot(violation_id: int) -> FileResponse:
    with get_conn() as conn:
        row = conn.execute("SELECT snapshot_key FROM violations WHERE id = %s", (violation_id,)).fetchone()
    if row is None or row["snapshot_key"] is None:
        raise HTTPException(404, "No snapshot for this flag")
    path = snapshot_path(row["snapshot_key"])
    if not path.is_file():
        raise HTTPException(404, "The snapshot file is gone")
    # no-store: the browser must not keep a copy of someone's exam picture in its cache.
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
```
```python
"""The FastAPI application (mirrors marsad/backend/app/main.py create_app, much smaller)."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from app import config
from app.db import get_conn
from app.ml.model import load_models, load_yolo
from app.routers import enrollment, examinees, exams, violations, ws
from app.services.hub import hub

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    hub.bind_loop(asyncio.get_running_loop())  # live alerts are delivered on this loop
    # Load every model before the first frame (Marsad: INFERENCE_WARMUP), so a missing file shows
    # up at startup, not when an exam has already begun.
    models = await run_in_threadpool(load_models)
    await run_in_threadpool(load_yolo)
    logger.info("face model %s, model_version %s; YOLO %s", models.source, models.model_version[:16], config.YOLO_WEIGHTS)
    yield


app = FastAPI(title="Proctoring demo", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(examinees.router)
app.include_router(enrollment.router)
app.include_router(exams.router)
app.include_router(ws.router)
app.include_router(violations.router)


@app.get("/health")
def health() -> dict:
    models = load_models()
    with get_conn() as conn:
        row = conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
    return {
        "status": "ok",
        "pgvector": row["extversion"] if row else None,
        "face_model": models.source,
        "model_version": models.model_version[:16],
        "yolo": config.YOLO_WEIGHTS,
    }
```
**Explanation:**
- **Flag incident** is a person's observation, so `confidence` is `NULL`, which the schema's CHECK
  allows only for `instructor_flag`. The snapshot is the **last frame** the camera sent. It is kept
  in memory only for this purpose (`live.last_frame`).
- **Review only moves forward:** `confirmed` or `dismissed`, never back to `unreviewed`. Pydantic's
  `Literal` refuses anything else with a 422, and the database requires `reviewed_at` once reviewed.
- **The snapshot is served by the API**, looked up by flag id, with `Cache-Control: no-store`. The
  random key never reaches the browser.

> Marsad serves evidence only to the flagged student's own instructor and the university's
> directors. The token goes in the `Authorization` header, and every request that serves bytes is
> logged in `proctoring_clip_access_log`
> (`marsad/backend/app/features/proctoring/clips/routes/clip_routes.py`). The demo has no accounts,
> so anyone who can reach port 8020 can see a snapshot. Keep it on localhost.

**Run / Test:** with exam 3 still monitoring:
```bash
curl -X POST http://localhost:8020/exams/3/flags -H "Content-Type: application/json" -d '{"note": "Looked at the door twice"}'
curl -X PATCH http://localhost:8020/violations/1 -H "Content-Type: application/json" -d '{"review_status": "dismissed", "note": "Phone was off, on the desk"}'
curl -X PATCH http://localhost:8020/violations/1 -H "Content-Type: application/json" -d '{"review_status": "unreviewed"}'
curl -o snap.jpg -w "%{http_code}\n" http://localhost:8020/violations/1/snapshot
```
**✅ You should now see:**
- the flag row, and on the monitor "Flagged for review: Flagged by the instructor";
- the review with `"review_status":"dismissed"`;
- `422` for the attempt to go back to `unreviewed`;
- `200`, and `snap.jpg` is the frame of that moment.

**⚠️ Common mistakes:**
- Flagging when the examinee camera was never started: there is no last frame, so the flag is saved
  without a snapshot. That is correct, not an error.

---

### Step 37: The post-exam report page
**Goal:** one page per exam: the identity check, the timeline of flags with snapshots, and the
buttons to confirm or dismiss each one.
**File:** `proctoring-demo/frontend/src/pages/ReportPage.jsx` (create), `proctoring-demo/frontend/src/App.jsx` (edit, final version)
**Code:**
```jsx
// proctoring-demo/frontend/src/pages/ReportPage.jsx
import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router';

import { API_URL, getJson, sendJson } from '../api.js';
import { kindLabel } from '../labels.js';

function lasted(violation) {
  if (!violation.ended_at) return violation.held_seconds ? `${violation.held_seconds.toFixed(1)} s +` : '—';
  const seconds = (new Date(violation.ended_at) - new Date(violation.started_at)) / 1000;
  return `${seconds.toFixed(1)} s`;
}

export default function ReportPage() {
  const { examId } = useParams();
  const [report, setReport] = useState(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setReport(await getJson(`/exams/${examId}/report`));
      setError('');
    } catch (err) {
      setError(err.message);
    }
  }, [examId]);

  useEffect(() => {
    load();
  }, [load]);

  async function review(id, reviewStatus) {
    const note = reviewStatus === 'dismissed' ? window.prompt('Why dismiss it? (optional)') ?? '' : '';
    try {
      await sendJson(`/violations/${id}`, 'PATCH', { review_status: reviewStatus, note: note.trim() || null });
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!report) return <p className={error ? 'error' : 'muted'}>{error || 'Loading…'}</p>;
  const { exam } = report;

  return (
    <section>
      <p>
        <Link to="/exams">← Exams</Link>
      </p>
      <h1>Report: {exam.title}</h1>
      {report.provisional && <p className="warn">The exam is still running: this report is provisional.</p>}
      {error && <p className="error">{error}</p>}

      <div className="grid">
        <div className="stat">Examinee<b>{exam.examinee_name}</b></div>
        <div className="stat">
          Identity
          <b>{exam.verified_at ? 'Recognised' : 'Never recognised'}</b>
          {exam.verified_at && (
            <span className="muted">
              {new Date(exam.verified_at).toLocaleTimeString()} · score {exam.identity_confidence.toFixed(3)}
            </span>
          )}
        </div>
        <div className="stat">Duration<b>{Math.round(report.duration_seconds / 60)} min</b></div>
        <div className="stat">Flagged<b>{report.violations.length}</b><span className="muted">{exam.unreviewed} to review</span></div>
        <div className="stat">Instructor email<b>{exam.alert_email_sent_at ? 'Sent' : '—'}</b></div>
      </div>

      <h2>By kind</h2>
      <p>
        {Object.keys(report.counts).length === 0
          ? 'Nothing was flagged.'
          : Object.entries(report.counts).map(([kind, n]) => `${kindLabel(kind)}: ${n}`).join(' · ')}
      </p>

      <h2>Flagged for review</h2>
      <table>
        <thead>
          <tr>
            <th>Snapshot</th>
            <th>What</th>
            <th>Began</th>
            <th>Lasted</th>
            <th>Score</th>
            <th>Review</th>
          </tr>
        </thead>
        <tbody>
          {report.violations.map((violation) => (
            <tr key={violation.id}>
              <td>
                {violation.has_snapshot ? (
                  <a href={`${API_URL}/violations/${violation.id}/snapshot`} target="_blank" rel="noreferrer">
                    <img className="snapshot" src={`${API_URL}/violations/${violation.id}/snapshot`} alt={kindLabel(violation.kind)} loading="lazy" />
                  </a>
                ) : (
                  <span className="muted">none</span>
                )}
              </td>
              <td>
                {kindLabel(violation.kind)}
                {violation.note && <div className="muted">“{violation.note}”</div>}
                {violation.details?.people !== undefined && (
                  <div className="muted">
                    {violation.details.people} people · {violation.details.phones} phones · identity {violation.details.identity ?? '—'}
                  </div>
                )}
              </td>
              <td>{new Date(violation.started_at).toLocaleTimeString()}</td>
              <td>{lasted(violation)}</td>
              <td>{violation.confidence === null ? '—' : violation.confidence.toFixed(2)}</td>
              <td>
                {violation.review_status === 'unreviewed' ? (
                  <div className="row">
                    <button onClick={() => review(violation.id, 'confirmed')}>Confirm</button>
                    <button className="secondary" onClick={() => review(violation.id, 'dismissed')}>Dismiss</button>
                  </div>
                ) : (
                  <span className={violation.review_status === 'confirmed' ? 'warn' : 'muted'}>{violation.review_status}</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
```
```jsx
// proctoring-demo/frontend/src/App.jsx
import { NavLink, Route, Routes } from 'react-router';

import EnrollPage from './pages/EnrollPage.jsx';
import ExamCameraPage from './pages/ExamCameraPage.jsx';
import ExamineesPage from './pages/ExamineesPage.jsx';
import ExamsPage from './pages/ExamsPage.jsx';
import MonitorPage from './pages/MonitorPage.jsx';
import ReportPage from './pages/ReportPage.jsx';

export default function App() {
  return (
    <>
      <header>
        <strong>Proctoring demo</strong>
        <nav>
          <NavLink to="/" end>Examinees</NavLink>
          <NavLink to="/exams">Exams</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<ExamineesPage />} />
          <Route path="/enroll/:examineeId" element={<EnrollPage />} />
          <Route path="/exams" element={<ExamsPage />} />
          <Route path="/exams/:examId/camera" element={<ExamCameraPage />} />
          <Route path="/exams/:examId/monitor" element={<MonitorPage />} />
          <Route path="/exams/:examId/report" element={<ReportPage />} />
        </Routes>
      </main>
    </>
  );
}
```
**Explanation:**
- **The report is a live query** (Step 24). Confirming or dismissing reloads it, and the counts
  update at once.
- **"Began" is when the condition began; "Lasted" is from start to end.** A flag still open shows
  how long it had lasted when it was raised, followed by `+`.
- **The snapshot opens full size** in a new tab, still served by the API.
- **Confirm / Dismiss** is the human in the loop: the model raised a question, and a person answers
  it. A dismissed flag stays in the record, marked dismissed, so the decision is auditable.

**Run / Test:** open the **Report** of the exam you rehearsed in Step 35.
**✅ You should now see:**
- the identity card ("Recognised" at a time, with its score);
- the counts by kind;
- one row per flag with its snapshot: the phone in your hand, your turned head, the second person.

Dismiss one: it changes to `dismissed`, and "to review" drops by one.
**⚠️ Common mistakes:**
- Broken images: the files in `backend/snapshots/` were deleted, or uvicorn runs from another
  folder, so `SNAPSHOT_DIR` points elsewhere. Start it from `backend`.

---

### Step 38: A full rehearsal
**Goal:** run one complete exam from start to finish, as a final check that every part works
together.
**File:** none
**Code:**
```bash
# three terminals, all in proctoring-demo/backend with the venv active (frontend in a fourth)
uvicorn app.main:app --reload --port 8020        # 1. the API
python -m aiosmtpd -n -l localhost:1025          # 2. the test SMTP server
python -m scripts.alert_probe 4                  # 3. (optional) the raw event feed of exam 4
# 4. in proctoring-demo/frontend
npm run dev
```
**Explanation:** the checklist, with what each item proves:

| # | Do | Proves |
|---|---|---|
| 1 | Register two examinees (you and a friend); enroll both with 3 webcam photos | unique names, enrollment, look-alike check |
| 2 | **Exams** → start "Final" for **you** | an exam needs an enrolled examinee |
| 3 | Open **Examinee camera** in tab A and **Monitor** in tab B; press Start in A | camera socket, alerts socket |
| 4 | Look at the camera | `exam.verified`; the camera page says "Identity confirmed" |
| 5 | Hold a phone up for 4 s | YOLO phone, 3 s persistence, snapshot, live alert |
| 6 | Let your friend sit in your place for 15 s | identity re-check (every 5 s), `wrong_person` after 10 s |
| 7 | Both of you in view for 7 s | YOLO person count, `multiple_persons` after 6 s |
| 8 | (3 flags so far) check the aiosmtpd terminal | the threshold email, once, counts and link only |
| 9 | **Flag incident** in B with a note | the instructor's own flag, with the last frame |
| 10 | **End exam** in B | tab A says "The exam has ended"; open flags are closed |
| 11 | **Report**: confirm two, dismiss one | review, the live report |

**Run / Test:** go through the table in order.
**✅ You should now see:** everything in the "Proves" column. If one row fails, its step's
**Run / Test** is the place to start: Step 11 for YOLO, Step 22 for identity, Step 26 for timing,
Step 29 for email.
**⚠️ Common mistakes:**
- Rushing row 6: the identity is re-checked only every `IDENTITY_CHECK_SECONDS` (5 s), then the
  condition must last `PROCTOR_WRONG_PERSON_SECONDS` (10 s). Expect about 10 to 15 seconds.

---

# Part 9. Understanding and practice

## ML deep dive

### Why we normalise embeddings
The 512 numbers InceptionResnetV1 outputs have a **length** that depends on image quality
(contrast, blur) and a **direction** that encodes identity. Dividing by the length puts every face
on a sphere of radius 1. Then:
- **cosine similarity = dot product**: `cos(a, b) = a·b` when `|a| = |b| = 1`;
- **cosine and L2 agree**: `|a − b|² = 2 − 2cos(a, b)`. Ranking by either gives the same order, so
  pgvector's `<=>` (cosine) and `<->` (L2) would name the same examinee first;
- **one threshold fits every pair**: 0.47 means the same for every face and photo.

A three-number example (real vectors have 512):
```
a = (0.6, 0.8, 0)   b = (0.8, 0.6, 0)   c = (0, 0, 1)        all of length 1
cos(a, b) = 0.48 + 0.48 + 0 = 0.96   -> same person;  a <=> b = 0.04
cos(a, c) = 0                        -> unrelated;    a <=> c = 1.00
```

### How the identity thresholds were chosen (FAR / FRR)
- **FAR** (false accept rate) is how often two different people score above a threshold;
  **FRR** (false reject rate) is how often the same person scores below it.
- Raising the threshold lowers FAR and raises FRR.
- Marsad measured stock VGGFace2 on aligned LFW (`marsad/docs/ml.md`) and set:
  - **`MATCH_ACCEPT` = 0.47** at FAR = 0.1% (TAR 93.4%);
  - **`MATCH_REVIEW` = 0.39** at FAR = 1% (TAR 94.5%).
- The fine-tuned ArcFace checkpoint reached only 53.3% TAR at FAR 0.1%, so stock is in use.

**In an exam, which error hurts more?**
- A false **wrong_person** accuses an honest examinee.
- A missed impostor is bad, but a person still watches the exam.

That is why the demo turns `uncertain` into *no* alert and requires the wrong-person condition to
**last 10 s**. Each identity check compares the face with every enrolled examinee's photos: with 30
examinees × 3 photos = 90 comparisons at FAR 0.1%, a stranger has about a `1 − 0.999⁹⁰ ≈ 9%` chance
per check of being taken for *someone*. The auto-mark level (0.70) and the persistence cut that
sharply.

### The twins margin, with numbers
The examinee is **Lea**; her identical twin **Maya** is also enrolled and was confirmed as a
different person at enrollment (Step 16). One identity check scores **Lea 0.66** and **Maya 0.60**:
1. **`decide`**: 0.66 ≥ 0.47 and the lead is 0.06 ≥ 0.05, so it is an **accept** for Lea.
2. **Twin rule**: they are a confirmed pair and 0.06 < 0.10 (`TWIN_REVIEW_MARGIN`), so it becomes a
   **review**.
3. **Verdict**: `uncertain`, so no `wrong_person` condition. Nobody is accused, and the instructor
   sees "Uncertain: a person should check" on the monitor.

Now Maya sits the exam in Lea's place and scores **Maya 0.78**, **Lea 0.61**:
1. `decide`: the lead of 0.17 ≥ 0.05 is an **accept** for Maya.
2. Twin rule: 0.17 ≥ 0.10, so it is unchanged.
3. Two-photo agreement: Maya's two best photos average 0.74, so it is unchanged.
4. Auto-mark level: 0.78 ≥ 0.70, so it is unchanged.
5. Verdict: **`wrong_person`**. After 10 s it becomes a flag, with Maya's score and "0.61 against
   Lea" in the report.

Between those two cases the system admits it cannot tell, which is exactly what a stock face model
can honestly do with identical twins.

### Why every condition must last
Suppose YOLO falsely sees a phone in 5% of frames (p = 0.05). At about 2 frames per second, 3
seconds is about 6 frames. Six *independent* false detections in a row have probability
`0.05⁶ ≈ 1.6 × 10⁻⁸`. The duration turns a noisy detector into a reliable signal.

Two caveats:
- Errors are **not independent** when the scene does not change. A phone-shaped object on the desk
  is "seen" on every frame. Duration cannot fix that; only a person reviewing the snapshot can,
  which is why every flag starts as `unreviewed`.
- Detectors flicker, so a real phone may be missed in one frame. The **5 s gap tolerance** keeps
  one real phone from becoming many short events, and the **60 s cooldown** keeps one fidgety
  minute from becoming twenty flags.

### Timeline of one condition (phone, 3 s, gap 5 s, cooldown 60 s)
```
time (s)   0    1    2    3    4    5    6    7    8    9   10 ... 69   70
phone      X    X    -    X    -    -    -    -    -    -    X        X
watcher   new  1s  (gap) 3s=>OPEN                        CLOSE  quiet... new
                         violation started_at = 0          ended_at = 3
```

### Containment vs IoU
A face box of 30×40 inside a person box of 100×200: IoU = 1200 / 20000 = 0.06, but containment =
1200 / 1200 = **1.0**. The question is "is this face inside that person?", so containment is the
right measure. IoU (used by the person tracker in Marsad) is for comparing two boxes of the *same*
kind.

### YOLO confidence bars
Each detection has a confidence. A lower bar finds more real phones (higher recall) and more
phone-shaped objects (lower precision). Marsad's 0.25 for phones and 0.35 for people reflect that a
real phone is small and often half hidden, so its scores are lower. Persistence then filters the
extra false positives.

### Tensor shapes, end to end (one exam frame)
```
JPEG ──decode──► PIL RGB (H, W, 3)
     ├─MTCNN.detect──► boxes (N, 4), probabilities (N,), landmarks (N, 5, 2)
     │   └─(identity check only) extract ─► (K, 3, 160, 160) ─► normalise ─► InceptionResnetV1 ─► (K, 512) ─► L2
     └─YOLO11n.predict(imgsz=640, classes=[0, 67])──► boxes.xyxy (M, 4), conf (M,), cls (M,)
```

## Practice exercises

1. **Looking away** (Marsad has no such check). Using the five MTCNN landmarks of `Face.landmarks`:
   - estimate the head's yaw as `(nose_x − (left_eye_x + right_eye_x)/2) / (right_eye_x − left_eye_x)`;
   - add a `looking_away` condition when its absolute value stays above 0.35 for 8 s;
   - add it to the schema's `CHECK`, `default_durations`, `labels.js` and `KIND_LABELS`.
2. **An empty seat.** Marsad ignores an empty seat on purpose. Add an `examinee_absent` condition
   when there are no people for 20 s, and decide whether it should be a flag at all.
3. **The moment it began.** The snapshot is the frame that *confirmed* a flag, seconds after it
   began. Keep the last 5 s of frames in a `collections.deque` (bounded by time and bytes), and
   save the frame closest to `started_at` as well, like Marsad's ring buffer for clips.
4. **A short clip instead of a snapshot.** Encode the buffered frames around a flag into an MP4 with
   `imageio-ffmpeg` (Marsad's choice), at 5 fps, from 5 s before the start to 5 s after the end.
5. **Seat zones.** Allow two examinees in one camera:
   - anchor each one's seat to the person box containing their face (`seat_box_for_face` in Marsad);
   - run the checks per seat.
6. **Protect the snapshots.**
   - Add a simple instructor token (a long random value in `.env`).
   - Require it in an `Authorization` header on `/violations/*`.
   - Fetch the image with `fetch` and show it through `URL.createObjectURL`, as Marsad's clip
     player does.
7. **Retention.** Delete snapshot files (then the key) 7 days after a flag is dismissed and 90 days
   otherwise, with a periodic task. Those are Marsad's clip retention defaults.
8. **Tune the durations honestly.** Record a 10-minute session where nothing wrong happens, count
   the false flags at each setting, and plot false flags against the duration.
9. **YOLOv8n vs YOLO11n.** Set `YOLO_WEIGHTS=yolov8n.pt` and compare frames per second and how
   reliably a held phone is found.
10. **Grace window.** Like Marsad: if the examinee is not recognised within `GRACE_MINUTES`, mark
    the exam `absent` and email the examinee.
11. **Pair a second camera** with a one-time code (Marsad's `POST /api/exams/pair`), streaming into
    the same exam from a phone.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| "Camera permission was refused" | Allow the camera in the address bar and reload. Only `http://localhost` or HTTPS may use it. |
| The camera is busy | Another tab or app uses it, for example the monitor tab of an earlier rehearsal with its camera on. Close it. |
| `blocked by CORS policy`, or sockets closed with 1008 | `CORS_ORIGINS` must be exactly `http://localhost:5190`. Restart uvicorn after editing `.env`. |
| `could not open extension control file ... vector.control` | pgvector is not installed for this PostgreSQL (Step 2). |
| `vector type not found in the database` | The schema of Step 3 was not run in the database named in `DATABASE_URL`. |
| `torch.__version__` shows `+cu…` and a 2 GB download | Ultralytics was installed before the CPU torch. Recreate the venv in the order of Step 4. |
| CUDA vs CPU | This demo is CPU-only, like Marsad, so `torch.cuda.is_available()` is `False`, as expected. A GPU needs the CUDA wheels and moving the models and tensors to `cuda`. Not needed for one webcam. |
| Slow: under 1 frame per second | Each frame runs two detectors. Lower `YOLO_IMAGE_SIZE` to 480; raise `IDENTITY_CHECK_SECONDS` to 10; use `useCamera({ width: 640, height: 480 })` on the camera page; set `TORCH_THREADS` to your physical core count. |
| Stuck on "checking that you are the registered examinee" | The verdict is `uncertain` or `unknown`. Re-enroll with webcam photos in the same light, or look at the scores with Step 22's test. |
| The phone is never flagged | YOLO does not see it (Step 11 test): hold it upright, screen or back to the camera. |
| "Face not visible" never fires | It needs a *person* box with no face, for 25 s. Lower the duration for testing. Note that leaving the frame entirely produces nothing, by design. |
| Many `wrong_person` flags on the real examinee | Their scores fall below the review threshold in this light, so they are `unknown`. Enroll again with captures from the exam seat. |
| The monitor shows nothing | No frames yet (open the examinee camera), or the alerts socket is refused (CORS). `python -m scripts.alert_probe <id>` tells you which. |
| No email | Read `SELECT * FROM notifications_log;`, where the reason is stored. Is aiosmtpd running, and is `INSTRUCTOR_EMAIL` set? |
| The VGGFace2 or YOLO download fails | Download the files by hand (Step 8, common mistakes). |

## What I could not find in Marsad or had to choose

- **There is no looking-away check in Marsad,** and no wrong-person check during monitoring.
  - Marsad's checks are exactly face not visible, multiple persons and phone, plus the instructor's
    Flag incident.
  - Identity is checked at pre-attendance only.
  - The demo's `wrong_person` check and `PROCTOR_WRONG_PERSON_SECONDS` / `IDENTITY_CHECK_SECONDS`
    are my additions, built from Marsad's decision rules. Looking away is a practice exercise.
- **Marsad's exam arrivals do not apply the confirmed-twins rule** (only attendance does). The demo
  applies it to identity, because otherwise a twin could be flagged as the wrong person.
- **Marsad runs YOLO11n, not YOLOv8.** YOLOv8 works by changing `YOLO_WEIGHTS`.
- **Marsad stores evidence clips, not snapshots, and never emails proctoring alerts or evidence.**
  The snapshots and the threshold email are the demo's, as requested. The email carries no image.
- **Marsad's checks are per seat zone** in a shared room. The demo uses the whole frame as one seat.
  One difference follows: Marsad ignores a phone in an empty seat, while the demo reports any phone.
- **An observation, not verified:** Marsad's `YoloObjectDetector.detect` passes an RGB numpy array to
  Ultralytics. Ultralytics documents numpy input as BGR (OpenCV's order). The demo passes the PIL
  image instead, which Ultralytics converts itself. It may be worth checking in Marsad whether that
  channel swap affects phone detection.
- **No accounts:** the demo has no instructor login. Anyone who can reach port 8020 can review flags
  and see snapshots. Marsad restricts both to the student's instructor and directors, and logs every
  access to evidence.
- **Chosen by me, not taken from Marsad:**
  - the ports (8020, 5190);
  - `SERIAL` ids;
  - the `verifying` phase instead of a roster's pre-attendance with a grace window;
  - the in-process threading model;
  - `smtplib`;
  - the pinned versions of `psycopg` (3.2.10), `python-dotenv` (1.1.1) and `aiosmtpd` (1.4.6), and
    the pgvector build tag v0.8.1. Ultralytics 8.4.155 is the version in Marsad's working
    environment, and every other pin is Marsad's.
- **What was verified before handing this over:**
  - all 32 Python code blocks compile;
  - all 18 JavaScript/JSX blocks parse (esbuild);
  - the pure-logic checks of Steps 9, 13, 14, 26 and 27 were run and print exactly the outputs
    shown.
  - The full project was **not** run end to end here, because you asked to build it yourself.
    If a step fails, the **Run / Test** of the step before it tells you where to look.
