# Attendance demo: face recognition from scratch

*A step-by-step tutorial for rebuilding Marsad's face-recognition attendance by hand, as a small
standalone project called `attendance-demo/`. Every file is written out in full in this document;
you type it yourself. Written 2026-11-18 from the Marsad code on the `build/mrsad-implementation`
branch (paths below are relative to the repository root, `senior_project/`).*

What you will build:

1. add a student (unique name, optional email) from a React page;
2. enroll the student's face from uploaded files or webcam captures, stored as 512-number vectors
   in PostgreSQL with pgvector;
3. a list of all students that shows who is enrolled;
4. live recognition on the webcam: many faces in one frame, each with a box, a name and a score,
   and **Unknown** below the threshold;
5. Marsad's look-alike ("twins") logic, rule for rule;
6. attendance sessions: start, mark recognised students present (once each), end;
7. absence counting with a threshold and a warning email over SMTP.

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

**Part 2. The ML model**
- [Step 8: Load the face detector and the face embedder](#step-8-load-the-face-detector-and-the-face-embedder)
- [Step 9: From image bytes to face vectors](#step-9-from-image-bytes-to-face-vectors)
- [Step 10: Feel the cosine similarity with two photos](#step-10-feel-the-cosine-similarity-with-two-photos)

**Part 3. Students and enrollment API**
- [Step 11: The students endpoints](#step-11-the-students-endpoints)
- [Step 12: The enrollment endpoint](#step-12-the-enrollment-endpoint)

**Part 4. The React app**
- [Step 13: Create the Vite React app](#step-13-create-the-vite-react-app)
- [Step 14: A small API client](#step-14-a-small-api-client)
- [Step 15: The students page](#step-15-the-students-page)
- [Step 16: A webcam hook](#step-16-a-webcam-hook)
- [Step 17: The enrollment page](#step-17-the-enrollment-page)

**Part 5. Live recognition of many faces**
- [Step 18: The identity decision](#step-18-the-identity-decision)
- [Step 19: Every pgvector query in one module](#step-19-every-pgvector-query-in-one-module)
- [Step 20: Recognise every face in a frame](#step-20-recognise-every-face-in-a-frame)
- [Step 21: The recognition endpoint and WebSocket](#step-21-the-recognition-endpoint-and-websocket)
- [Step 22: The WebSocket client and the overlay](#step-22-the-websocket-client-and-the-overlay)
- [Step 23: The live page](#step-23-the-live-page)

**Part 6. The twins logic**
- [Step 24: The look-alike rules as pure functions](#step-24-the-look-alike-rules-as-pure-functions)
- [Step 25: Apply the rules during recognition](#step-25-apply-the-rules-during-recognition)
- [Step 26: One face one identity at enrollment](#step-26-one-face-one-identity-at-enrollment)

**Part 7. Attendance sessions**
- [Step 27: K of T confirmation](#step-27-k-of-t-confirmation)
- [Step 28: The sessions service](#step-28-the-sessions-service)
- [Step 29: The sessions endpoints and marking from the camera](#step-29-the-sessions-endpoints-and-marking-from-the-camera)
- [Step 30: The sessions pages](#step-30-the-sessions-pages)

**Part 8. Absences and email**
- [Step 31: Sending email over SMTP](#step-31-sending-email-over-smtp)
- [Step 32: The absence rule](#step-32-the-absence-rule)
- [Step 33: Run the rule when a session ends and on demand](#step-33-run-the-rule-when-a-session-ends-and-on-demand)
- [Step 34: The notifications page](#step-34-the-notifications-page)
- [Step 35: Running the rule automatically](#step-35-running-the-rule-automatically)

**Part 9. Understanding and practice**
- [ML deep dive](#ml-deep-dive)
- [Practice exercises](#practice-exercises)
- [Troubleshooting](#troubleshooting)
- [What I could not find in Marsad or had to choose](#what-i-could-not-find-in-marsad-or-had-to-choose)

---

## How Marsad does it

This is what the real project does, with the file that does it. The demo copies these choices
unless a note says otherwise.

### The face pipeline

| What | Marsad | Where |
|---|---|---|
| Face detector | **MTCNN** from `facenet-pytorch` 2.6.0 (`keep_all=True`, `post_process=False`, `select_largest=False`, CPU). YOLO is **not** used for faces; it is only used in proctoring, for people and phones. | `marsad/ML/mrsad_ml/recognition/infrastructure/inference/mtcnn_face_detector.py` (`MtcnnFaceDetector`) |
| Which detections count | probability ≥ **0.95** and both sides ≥ **40 px** | `marsad/ML/mrsad_ml/recognition/rules/face_filter.py` (`keeps_face`), defaults in `recognition/config/face_detector_config.py` |
| Alignment and crop | MTCNN's box plus a **20 px** margin, resized to **160×160** (`MTCNN.extract`). No landmark warp by default. A five-point warp exists as an experiment (`infrastructure/imaging/five_point_warp.py`) and is not used. | `mtcnn_face_detector.py`, `recognition/config/model_facts.py` (`IMAGE_SIZE = 160`) |
| Normalisation | `(x / 255 − 0.5) / 0.5`, so pixels go from 0..255 to −1..1. MTCNN's own `(x − 127.5) / 128` is switched off with `post_process=False`, so only one convention exists. | `marsad/ML/mrsad_ml/recognition/preprocessing/pixel_normalisation.py` (`normalise`) |
| Embedding model | **InceptionResnetV1**, output **512** numbers, L2-normalised to length 1. | `marsad/ML/mrsad_ml/recognition/infrastructure/inference/facenet_embedder.py` (`FaceEmbedder.embed`) |
| Which weights | **Stock VGGFace2** weights (`FACE_CHECKPOINT_SOURCE=vggface2`), a team decision recorded as D-ML-7. The team's fine-tuned checkpoint (`marsad/ML/finetuned_facenet_arcface_final.pth`, an ArcFace fine-tune) can be selected with `FACE_CHECKPOINT_SOURCE=finetuned`. It lost the evaluation: TAR at FAR 0.1% was 93.4% for stock against 53.3% for the fine-tune. | `marsad/backend/app/core/config/recognition.py`, `marsad/docs/ml.md` |
| Loading a checkpoint | `torch.load(..., weights_only=True)`, unwrap `backbone_state_dict` / `state_dict` / `model_state_dict` if present, drop the `logits.*` classifier keys, then `load_state_dict(strict=True)`. **Never `strict=False`**: it would accept a different architecture and produce meaningless vectors. | `marsad/ML/mrsad_ml/recognition/infrastructure/loading/checkpoint_reader.py`, `facenet_weights.py` (`load_finetuned`) |
| Model identity | `model_version` = SHA-256 of the weights file (`281cebca8662…` for stock VGGFace2). Every stored vector carries it, and vectors of different versions are never compared. | `facenet_weights.py`, `loading/weights_fingerprint.py` |
| Where it runs | A **separate process** (`ProcessPoolExecutor`, `spawn`), so torch never runs inside the API process. | `marsad/backend/app/core/inference/pool.py` |

### Matching

| What | Marsad | Where |
|---|---|---|
| Distance | **Cosine**. pgvector's `<=>` is cosine *distance* = 1 − cosine similarity. Vectors have length 1, so similarity is a dot product. | `marsad/backend/app/features/enrollment/repositories/embedding_repository.py` (`best_per_student`) |
| One score per student | A student has 3–5 photos. `MATCH_COMBINE=max` keeps the closest photo (`mean` and `centroid` also exist). | same file, plus `marsad/ML/mrsad_ml/recognition/rules/student_scoring.py` |
| Thresholds | **accept ≥ 0.47** and the runner-up at least **0.05** behind; **review ≥ 0.39** (a suggestion for a human); otherwise reject. 0.47 is the measured FAR = 0.1% point and 0.39 the FAR = 1% point of stock VGGFace2 on aligned LFW. | `marsad/ML/mrsad_ml/recognition/rules/match_rule.py` (`decide`), `marsad/docs/ml.md` |
| Auto-mark level | an accept below **0.70** becomes a suggestion (`MATCH_AUTO_MARK_LEVEL`, added after a painting on the wall marked an absent student) | `marsad/ML/mrsad_ml/recognition/rules/auto_mark_level.py` |
| Many faces per frame | MTCNN returns every face; all crops are embedded in **one batch**; each face is decided **independently** against the session's roster. | `recognition/pipelines/recognition_pipeline.py`, `marsad/backend/app/features/attendance/services/live_attendance_service.py` (`process_frame`) |
| K of T | a student is marked only after **3 accepts within 10 s**; a review never counts | `marsad/ML/mrsad_ml/recognition/tracking/attendance_tracker.py` |

### The look-alike ("twins") logic

Marsad has no per-student thresholds. Look-alikes are handled by four rules:

1. **The margin rule** (inside `decide`): an accept needs the best student to lead the runner-up
   by at least `MATCH_MARGIN` (0.05); otherwise it is a review with `ambiguous=True`. This is the
   general "two students look alike" protection.
2. **One face, one identity at enrollment** (`marsad/backend/app/features/enrollment/services/duplicate_service.py`,
   rules in `marsad/ML/mrsad_ml/recognition/rules/duplicate_rule.py`): the new photos are compared
   with every other student under a per-university lock.
   - The same photo file (SHA-256), or similarity ≥ 0.97, is refused with no override.
   - A likely match (≥ `MATCH_ACCEPT`) or a possible match (≥ `MATCH_REVIEW`) needs the director's
     answer. To say "they are different people (twins)", the director gives a written reason,
     which is stored in `confirmed_distinct_pairs` and audited.
3. **The twin rule during recognition** (`marsad/ML/mrsad_ml/recognition/rules/twin_rule.py`,
   applied by `marsad/backend/app/features/enrollment/services/recognition_service.py`
   `guard_confirmed_twins`): if the top two candidates are a confirmed-distinct pair and the lead
   is below `TWIN_REVIEW_MARGIN` (0.10), the accept becomes a review that names both students. The
   model cannot reliably separate identical twins, so a person decides.
4. **Two-photo agreement** (`marsad/ML/mrsad_ml/recognition/rules/photo_agreement.py`, applied by
   `enrollment/services/agreement_service.py`): the mean of the decided student's **two best**
   photos must also clear the thresholds. A face that resembles only one photo is downgraded.

The order per face is: `decide` → twin rule → two-photo agreement → auto-mark level → K of T.

### pgvector

- **Table:** `face_embeddings(id uuid, student_id → students, embedding vector(512),
  model_version varchar(64), created_at)`
  (`marsad/backend/app/features/enrollment/models/face_embedding.py`, migration
  `marsad/backend/alembic/versions/20260917_ac018e9d954b_initial_schema.py`).
- **Indexes:** a B-tree on `(student_id, model_version)` and an **HNSW** index
  `USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)`.
- **Query:** `SELECT student_id, MIN(embedding <=> :face) … WHERE model_version = :v AND
  student_id IN (:roster) GROUP BY student_id ORDER BY 2 LIMIT 2`, with similarity = 1 − distance.
  Because of the GROUP BY the HNSW index is not used. That is deliberate: a roster is small, and an
  exact search is always right.
- **Other tables:** `face_photo_hashes` (SHA-256 of each photo file) and
  `confirmed_distinct_pairs` (twins).

### Attendance rules and email

- **Sessions** go `active → ended → finalized` (`marsad/backend/app/features/attendance/services/attendance_service.py`).
  - An AI mark is a draft: `marked_by='ai'`, with a confidence, `unreviewed`.
  - **Only Finalize**, clicked by the instructor, writes the absences.
- **The absence count is computed, never stored:** finalized lecture absences plus exam absences
  (`marsad/backend/app/features/absence_automation/services/state_machine.py`, `final_absence_counts`).
- **Thresholds per course,** with spec defaults **warning = 3, drop = 6, re-ask = 1**
  (`DEFAULT_WARNING_THRESHOLD` and the others in `state_machine.py`).
  - At `count ≥ warning` the student and the instructor get an email and a WhatsApp message,
    **once ever** (`warning_sent_at`).
  - At the drop threshold, the instructor gets an in-platform drop prompt.
- **Email:** `aiosmtplib` with STARTTLS and login, configured by `SMTP_HOST`, `SMTP_PORT`,
  `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` and `SMTP_STARTTLS`
  (`marsad/backend/app/core/notifications/channels.py`, `EmailChannel`).
  - Every attempt goes into `notifications_log`, `pending → sent | failed`, with the reason.
  - A missing credential is logged as **failed**, never skipped.
  - Delivery happens **after** the database commit (`core/notifications/outbox.py`).

### Frontend

- **Capture:** `getUserMedia` at 1280×720; a frame is a **JPEG blob at quality 0.92** drawn
  through a canvas (`marsad/frontend/src/shared/hooks/useCamera.js`).
- **Transport:** a **WebSocket** (`/ws/camera`), never HTTP polling.
  - The first message is the sign-in token, the second binds the socket to a session; then
    binary JPEG frames.
  - The server answers every frame with an `ack`, and the browser sends the next frame **400 ms
    after the ack** (`marsad/frontend/src/shared/api/ws.js`, `openCameraStream`). At most one
    frame is in flight, so a slow server lowers the frame rate (about 1–2 frames/s on CPU) instead
    of building a queue.
- **Live updates:** a second socket, `/ws/events`, carries the live events.

---

## Overview and architecture

```mermaid
flowchart LR
    subgraph Browser["Browser (React + Vite, port 5180)"]
        SP[Students page] -->|POST /students| API
        EP[Enroll page<br/>files or webcam] -->|POST /students/id/enroll<br/>multipart photos| API
        LP[Live page<br/>webcam + canvas overlay] <-->|WebSocket /ws/recognize<br/>JPEG frame out, JSON ack back| API
        SE[Sessions pages] -->|/sessions ...| API
    end
    subgraph Backend["FastAPI (port 8010)"]
        API[routers] --> SVC[services<br/>enrollment, recognition,<br/>sessions, automation]
        SVC --> ML[ml<br/>MTCNN + InceptionResnetV1<br/>decide, twins, K-of-T]
        SVC --> EMAIL[SMTP email]
    end
    SVC <-->|psycopg + pgvector| DB[(PostgreSQL 17<br/>+ pgvector<br/>attendance_demo)]
```

The demo keeps Marsad's ideas and drops its scale. These simplifications are called out again
where they happen:

| Marsad | Demo | Why |
|---|---|---|
| Models in a separate process pool | models in the API process, behind a lock | one process is easier to follow; the code that calls the model is the same |
| async SQLAlchemy + Alembic | psycopg 3 + one SQL file | you see the exact SQL and the pgvector operator |
| universities, courses, sections, rosters from the SIS | one list of students, and every session covers all of them | the task scope |
| `active → ended → finalized` | `active → ended`; ending writes the absences (Finalize is merged into End) | one button fewer; it is still a person who ends it |
| email + WhatsApp, to the student and the instructor | email to the student | the task scope |

**Ports:** backend **8010**, frontend **5180**. They are deliberately not Marsad's ports (8000, 5174,
5173, 4000), so both can run at the same time.

**Final folder layout:**

```
attendance-demo/
├── database/
│   └── schema.sql
├── backend/
│   ├── .env
│   ├── .gitignore
│   ├── requirements-ml.txt
│   ├── requirements-nodeps.txt
│   ├── requirements.txt
│   ├── scripts/
│   │   ├── __init__.py
│   │   ├── compare_photos.py
│   │   └── ws_probe.py
│   └── app/
│       ├── __init__.py
│       ├── config.py
│       ├── db.py
│       ├── main.py
│       ├── ml/
│       │   ├── __init__.py
│       │   ├── model.py
│       │   ├── embedding.py
│       │   ├── matching.py
│       │   ├── twins.py
│       │   └── tracker.py
│       ├── services/
│       │   ├── __init__.py
│       │   ├── face_search.py
│       │   ├── enrollment.py
│       │   ├── recognition.py
│       │   ├── sessions.py
│       │   ├── email.py
│       │   └── automation.py
│       └── routers/
│           ├── __init__.py
│           ├── students.py
│           ├── enrollment.py
│           ├── recognition.py
│           ├── sessions.py
│           └── automation.py
└── frontend/
    ├── .env
    ├── vite.config.js
    └── src/
        ├── main.jsx
        ├── App.jsx
        ├── index.css
        ├── api.js
        ├── ws.js
        ├── overlay.js
        ├── hooks/useCamera.js
        └── pages/
            ├── StudentsPage.jsx
            ├── EnrollPage.jsx
            ├── LivePage.jsx
            ├── SessionsPage.jsx
            ├── SessionDetailPage.jsx
            └── NotificationsPage.jsx
```

Commands below use **Windows PowerShell** first, with macOS/Linux where they differ. Run every
backend command from `attendance-demo/backend` with the virtual environment active, and every
frontend command from `attendance-demo/frontend`.

---

# Part 1. Setup

### Step 1: Install Python, Node and PostgreSQL
**Goal:** have the three runtimes the demo needs, at the versions Marsad uses.
**File:** none (installers)
**Code:**
```bash
# Windows (PowerShell). winget ships with Windows 11.
winget install Python.Python.3.13
winget install OpenJS.NodeJS.LTS          # Node 22.x
winget install PostgreSQL.PostgreSQL.17   # remember the password you give the "postgres" user

# macOS (Homebrew)
brew install python@3.13 node@22 postgresql@17
brew services start postgresql@17

# Ubuntu / Debian (PostgreSQL from the PGDG repository: https://www.postgresql.org/download/linux/ubuntu/)
sudo apt install python3.13 python3.13-venv nodejs npm postgresql-17
```
**Explanation:**
- **Python 3.13** is what Marsad's backend runs (`marsad/backend/pyproject.toml`, `target-version = "py313"`).
  The package pins in Step 4 are the ones Marsad installs on 3.13.
- **Node 22** (at least 22.12): current Vite needs it, and so does Marsad's frontend
  (`"engines": {"node": ">=22.12"}` in `marsad/frontend/package.json`).
- **PostgreSQL 17**: Marsad's database image is `pgvector/pgvector:pg17`. Here we install the plain
  server and add pgvector ourselves in Step 2.
- On Windows the PostgreSQL tools live in `C:\Program Files\PostgreSQL\17\bin`. Add that folder to
  your PATH (Start → "Edit the system environment variables" → Environment Variables → Path),
  or type the full path to `psql.exe`.

**Run / Test:**
```bash
python --version        # Windows: py -3.13 --version
node --version
psql --version
```
**✅ You should now see:** `Python 3.13.x`, `v22.x.x`, `psql (PostgreSQL) 17.x`.
**⚠️ Common mistakes:**
- Several Pythons are installed and `python` is not 3.13. On Windows use `py -3.13` explicitly.
- `psql` is "not recognized": the `bin` folder is not on PATH yet. Open a **new** terminal after
  changing PATH.

---

### Step 2: Install the pgvector extension
**Goal:** give PostgreSQL the `vector` type and the `<=>` cosine-distance operator.
**File:** none (build and install)
**Code:**
```bash
# --- Windows ---
# Needs "Visual Studio 2022 Build Tools" with the "Desktop development with C++" workload, and git.
# Open "x64 Native Tools Command Prompt for VS 2022" AS ADMINISTRATOR (this is cmd.exe, not PowerShell):
set "PGROOT=C:\Program Files\PostgreSQL\17"
cd %TEMP%
git clone --branch v0.8.1 https://github.com/pgvector/pgvector.git
cd pgvector
nmake /F Makefile.win
nmake /F Makefile.win install

# --- macOS (Homebrew) ---
brew install pgvector

# --- Ubuntu / Debian (PGDG repository) ---
sudo apt install postgresql-17-pgvector
```
**Explanation:**
- pgvector is a C extension, so it must be built for *your* PostgreSQL version. The Windows
  `nmake` build reads `PGROOT` to find PostgreSQL's headers and copies `vector.dll` and
  `vector.control` into the PostgreSQL install. That is why it needs an administrator prompt.
- Any pgvector of version 0.5 or later has HNSW indexes, which the schema uses. Marsad's database
  reports 0.8.x.
- Installing makes the extension **available**; each database still has to turn it on with
  `CREATE EXTENSION vector;`, which happens in Step 3.

**Run / Test:**
```bash
psql -U postgres -c "SELECT name, default_version FROM pg_available_extensions WHERE name = 'vector';"
```
**✅ You should now see:**
```
  name  | default_version
--------+-----------------
 vector | 0.8.1
(1 row)
```
**⚠️ Common mistakes:**
- `'nmake' is not recognized`: you are in a normal terminal, not the *x64 Native Tools* prompt.
- "Access is denied" during `install`: the prompt is not running as administrator.
- Homebrew's pgvector is built for Homebrew's PostgreSQL. If you installed PostgreSQL another way,
  build pgvector from source (`make && make install` with that server's `pg_config` on PATH).

---

### Step 3: Create the database and its schema
**Goal:** one database, `attendance_demo`, with every table the demo will use.
**File:** `attendance-demo/database/schema.sql` (create)
**Code:**
```sql
-- attendance-demo database schema. Run once (Step 3):
--   psql -U postgres -d attendance_demo -f database/schema.sql
-- Every statement is idempotent (IF NOT EXISTS), so running it twice is harmless.
-- Marsad keeps its schema in Alembic migrations (marsad/backend/alembic/versions/); this one file
-- is the same idea, much smaller.

CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Students. In Marsad they are mirrored from the SIS (marsad/backend/app/core/reference/models/people.py);
--    here we type them in. The name is unique, ignoring case and surrounding spaces.
CREATE TABLE IF NOT EXISTS students (
    id              SERIAL PRIMARY KEY,
    name            TEXT NOT NULL CHECK (length(trim(name)) > 0),
    email           TEXT,
    warning_sent_at TIMESTAMPTZ,            -- set ONCE, when the absence warning goes out (Step 32)
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_students_name ON students (lower(trim(name)));

-- 2. One row per enrollment photo: 512 numbers, never the photo itself.
--    Mirrors marsad/backend/app/features/enrollment/models/face_embedding.py.
CREATE TABLE IF NOT EXISTS face_embeddings (
    id            SERIAL PRIMARY KEY,
    student_id    INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    embedding     vector(512) NOT NULL,
    model_version VARCHAR(64) NOT NULL,     -- SHA-256 of the weights file that produced the vector
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_face_embeddings_student_model
    ON face_embeddings (student_id, model_version);
-- Approximate nearest-neighbour index for cosine search, exactly Marsad's parameters.
CREATE INDEX IF NOT EXISTS ix_face_embeddings_embedding_hnsw
    ON face_embeddings USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64);

-- 3. Twins: two students a person confirmed are different people although their faces are close.
--    Mirrors confirmed_distinct_pairs (marsad/backend/app/features/enrollment/models/confirmed_distinct_pair.py).
CREATE TABLE IF NOT EXISTS confirmed_distinct_pairs (
    student_a_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    student_b_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    similarity   REAL NOT NULL,             -- how close they were when confirmed
    reason       TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (student_a_id, student_b_id),
    CHECK (student_a_id < student_b_id)     -- one row per pair, always stored smallest id first
);

-- 4. Attendance sessions (one class meeting).
CREATE TABLE IF NOT EXISTS attendance_sessions (
    id         SERIAL PRIMARY KEY,
    title      TEXT NOT NULL CHECK (length(trim(title)) > 0),
    status     TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'ended')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at   TIMESTAMPTZ
);

-- 5. One row per student per session. The UNIQUE constraint is what "deduplicated" means.
--    Mirrors marsad/backend/app/features/attendance/models/attendance.py.
CREATE TABLE IF NOT EXISTS attendance (
    id         SERIAL PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES attendance_sessions(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    status     TEXT NOT NULL CHECK (status IN ('present', 'absent')),
    marked_by  TEXT NOT NULL CHECK (marked_by IN ('ai', 'instructor')),
    confidence REAL,                        -- the model's score; only for marks by the AI
    marked_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT one_row_per_student_per_session UNIQUE (session_id, student_id),
    -- Human in the loop: whatever the AI marks must say how sure it was (Marsad has the same CHECK).
    CONSTRAINT ai_marks_have_confidence CHECK (marked_by <> 'ai' OR confidence IS NOT NULL)
);

-- 6. Every email attempt, sent or failed, with the reason. Mirrors Marsad's notifications_log.
CREATE TABLE IF NOT EXISTS notifications_log (
    id         SERIAL PRIMARY KEY,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL CHECK (kind IN ('absence_warning')),
    recipient  TEXT,
    status     TEXT NOT NULL CHECK (status IN ('pending', 'sent', 'failed')),
    error      TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    sent_at    TIMESTAMPTZ
);
```
**Explanation:**
- **`CREATE EXTENSION vector`** turns pgvector on *in this database*. It must come before any
  `vector(512)` column.
- **`vector(512)`** is a fixed-length array of 512 floats. InceptionResnetV1 outputs 512 numbers,
  and pgvector refuses a vector of any other length, a useful safety net.
- **`model_version`** is the guard Marsad relies on: two vectors made by different weights live in
  different spaces, and comparing them gives nonsense. Every query filters on it.
- **The HNSW index** with `vector_cosine_ops` matches the operator we query with (`<=>`, cosine
  distance). Like Marsad, our "best per student" query uses GROUP BY, so the index is not used for
  it; it is there to show how you would scale.
- **`UNIQUE (session_id, student_id)`** is the deduplication: the database itself refuses a second
  row for the same student in the same session, so two cameras can never double-mark anyone.
- **`ai_marks_have_confidence`** encodes "the AI must say how sure it was" in the database, not
  just in Python.
- **The unique index on `lower(trim(name))`** makes "Sara Nassar" and " sara nassar" the same
  name. A plain `UNIQUE (name)` would allow both.

> In Marsad, ids are UUIDs and the schema is managed by Alembic (`marsad/backend/alembic/versions/`).
> Here we use `SERIAL` integers and one SQL file, because short ids are easier to type in curl
> commands while you learn.

**Run / Test:**
```bash
cd attendance-demo
psql -U postgres -c "CREATE DATABASE attendance_demo;"
psql -U postgres -d attendance_demo -f database/schema.sql
psql -U postgres -d attendance_demo -c "\dt"
```
**✅ You should now see:** six tables listed: `attendance`, `attendance_sessions`,
`confirmed_distinct_pairs`, `face_embeddings`, `notifications_log`, `students`.
**⚠️ Common mistakes:**
- `ERROR: could not open extension control file ".../vector.control"`: Step 2 did not install
  into *this* PostgreSQL. Check the server version with `psql -U postgres -c "SELECT version();"`.
- `psql: FATAL: password authentication failed`: use the password you chose for `postgres` when
  installing PostgreSQL.

---

### Step 4: Create the backend project and install packages
**Goal:** a virtual environment with exactly Marsad's versions of torch, facenet-pytorch and FastAPI.
**File:** `attendance-demo/backend/requirements-ml.txt`, `requirements-nodeps.txt`,
`requirements.txt`, `.gitignore` (create)
**Code:**
```text
# attendance-demo/backend/requirements-ml.txt
# torch comes from PyTorch's CPU wheel index, not PyPI (same as marsad/backend/requirements-ml.txt).
# On macOS remove the two "+cpu" suffixes.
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
# attendance-demo/backend/requirements-nodeps.txt
# Installed with --no-deps ON PURPOSE: facenet-pytorch 2.6.0 pins torch<2.3 and numpy<2, which do
# not exist for Python 3.13. Its real needs (torch, torchvision, numpy, pillow, requests, tqdm) are
# in requirements-ml.txt. Marsad does exactly this (marsad/backend/requirements-nodeps.txt).
facenet-pytorch==2.6.0
```
```text
# attendance-demo/backend/requirements.txt
fastapi==0.141.1
uvicorn[standard]==0.53.0
python-multipart==0.0.32
psycopg[binary]==3.2.10
pgvector==0.5.0
python-dotenv==1.1.1
# a local SMTP server that prints emails instead of sending them (Step 31)
aiosmtpd==1.4.6
```
```text
# attendance-demo/backend/.gitignore
.venv/
__pycache__/
.env
*.pt
*.pth
```
Then create the package folders and install:
```bash
# Windows PowerShell
cd attendance-demo\backend
mkdir app, app\ml, app\services, app\routers, scripts
New-Item app\__init__.py, app\ml\__init__.py, app\services\__init__.py, app\routers\__init__.py, scripts\__init__.py -ItemType File
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-ml.txt
pip install --no-deps -r requirements-nodeps.txt
pip install -r requirements.txt

# macOS / Linux
cd attendance-demo/backend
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
- **Three requirement files:**
  - torch's CPU wheels come from a different index;
  - facenet-pytorch must be installed without its (impossible) pins;
  - everything else is ordinary PyPI.
- **CPU only:** inference on one face takes a few hundred milliseconds on a laptop CPU, which is
  enough for attendance. Marsad runs on CPU too.
- **The `__init__.py` files** make `app`, `app.ml`, `app.services`, `app.routers` and `scripts`
  importable packages, so `from app.config import ...` works.
- **`.gitignore`** keeps the virtual environment, your secrets (`.env`) and weight files out of git.

**Run / Test:**
```bash
python -c "import torch, facenet_pytorch, fastapi, psycopg, pgvector; print(torch.__version__, fastapi.__version__)"
```
**✅ You should now see:** `2.14.0+cpu 0.141.1`
**⚠️ Common mistakes:**
- `pip install facenet-pytorch` **without** `--no-deps` tries to downgrade torch to <2.3 and fails
  on Python 3.13. Use the separate file with `--no-deps`.
- PowerShell refuses `Activate.ps1` ("running scripts is disabled"): run
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.
- On macOS, `torch==2.14.0+cpu` is "not found": remove `+cpu` (macOS wheels have no suffix).

---

### Step 5: Settings in one place
**Goal:** every number and secret comes from `backend/.env`, read by one module.
**File:** `attendance-demo/backend/app/config.py` (create) and `attendance-demo/backend/.env` (create)
**Code:**
```python
"""Every setting of the attendance demo, read once from backend/.env.

Mirrors Marsad's app/core/config/ package (marsad/backend/app/core/config/), which uses
pydantic-settings. Here python-dotenv + os.getenv keep it to plain Python. The defaults are
Marsad's defaults; each comment names the Marsad setting.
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
    raise RuntimeError("DATABASE_URL is not set: put it in attendance-demo/backend/.env (Step 5)")
# Exact browser origins allowed to call the API (scheme://host:port, no trailing slash).
CORS_ORIGINS = [origin.strip() for origin in _text("CORS_ORIGINS", "http://localhost:5180").split(",") if origin.strip()]

# --- the face model (Marsad: FACE_CHECKPOINT_*, INFERENCE_TORCH_THREADS) ------------------------
FACE_CHECKPOINT_PATH = _text("FACE_CHECKPOINT_PATH")  # empty = stock VGGFace2 (what Marsad uses)
TORCH_THREADS = _int("TORCH_THREADS", 2)

# --- which detections count (Marsad: MTCNN_*) ----------------------------------------------------
MTCNN_MIN_PROBABILITY = _float("MTCNN_MIN_PROBABILITY", 0.95)
MTCNN_MIN_FACE_SIZE = _int("MTCNN_MIN_FACE_SIZE", 40)
MTCNN_MARGIN = _int("MTCNN_MARGIN", 20)

# --- the identity decision (Marsad: MATCH_*, TWIN_REVIEW_MARGIN) --------------------------------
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

# --- live attendance (Marsad: CONFIRM_K, CONFIRM_WINDOW_SECONDS, MAX_FRAME_BYTES) ---------------
CONFIRM_K = _int("CONFIRM_K", 3)
CONFIRM_WINDOW_SECONDS = _float("CONFIRM_WINDOW_SECONDS", 10.0)
MAX_FRAME_BYTES = 4 * 1024 * 1024

# --- absences and email (Marsad: warning_threshold default 3, SMTP_*) ---------------------------
ABSENCE_WARNING_THRESHOLD = _int("ABSENCE_WARNING_THRESHOLD", 3)
AUTOMATION_INTERVAL_MINUTES = _int("AUTOMATION_INTERVAL_MINUTES", 0)  # 0 = off (Step 35)
SMTP_HOST = _text("SMTP_HOST")
SMTP_PORT = _int("SMTP_PORT", 587)
SMTP_STARTTLS = _bool("SMTP_STARTTLS", True)
SMTP_USERNAME = _text("SMTP_USERNAME")
SMTP_PASSWORD = _text("SMTP_PASSWORD")
SMTP_FROM = _text("SMTP_FROM")
```
```env
# attendance-demo/backend/.env  (never commit this file)
DATABASE_URL=postgresql://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/attendance_demo
CORS_ORIGINS=http://localhost:5180

# Face model. Empty = stock VGGFace2 (Marsad's choice). To try the team's checkpoint instead:
# FACE_CHECKPOINT_PATH=C:/path/to/finetuned_facenet_arcface_final.pth
FACE_CHECKPOINT_PATH=
TORCH_THREADS=2

MTCNN_MIN_PROBABILITY=0.95
MTCNN_MIN_FACE_SIZE=40
MTCNN_MARGIN=20

MATCH_ACCEPT=0.47
MATCH_REVIEW=0.39
MATCH_MARGIN=0.05
MATCH_TWO_PHOTO_AGREEMENT=true
MATCH_AUTO_MARK_LEVEL=0.70
TWIN_REVIEW_MARGIN=0.10

ENROLL_MIN_PHOTOS=3
ENROLL_MAX_PHOTOS=5
ENROLL_CONSISTENCY=0.60

CONFIRM_K=3
CONFIRM_WINDOW_SECONDS=10

ABSENCE_WARNING_THRESHOLD=3
AUTOMATION_INTERVAL_MINUTES=0

# Local test SMTP server (Step 31). For Gmail see Step 31.
SMTP_HOST=localhost
SMTP_PORT=1025
SMTP_STARTTLS=false
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=attendance-demo@localhost
```
**Explanation:**
- `load_dotenv(BACKEND_DIR / ".env")` reads the file next to `app/`, wherever you start Python
  from. Real environment variables win over the file.
- **Required vs optional:** `DATABASE_URL` is required, so the app refuses to start without it
  and names the variable, never printing a value. Everything else has Marsad's default.
- `_optional_float` lets `MATCH_AUTO_MARK_LEVEL=` (empty) mean "off", exactly like Marsad.
- Settings used later (twins, K of T, email) are already here, so this file never changes again.
- The numbers are **measured, not guessed**; the [ML deep dive](#ml-deep-dive) explains where 0.47,
  0.39 and 0.05 come from.

**Run / Test:**
```bash
python -c "from app import config; print(config.MATCH_ACCEPT, config.MATCH_REVIEW, config.MATCH_AUTO_MARK_LEVEL, config.CORS_ORIGINS)"
```
**✅ You should now see:** `0.47 0.39 0.7 ['http://localhost:5180']`
**⚠️ Common mistakes:**
- `RuntimeError: DATABASE_URL is not set`: the file is not called exactly `.env`, or it is not in
  `backend/`. Windows Explorer sometimes saves it as `.env.txt`.
- A `#` comment on the same line as a value (`MATCH_ACCEPT=0.47 # note`): keep comments on their
  own line.

---

### Step 6: Database connections
**Goal:** one helper that opens a connection that understands the `vector` type.
**File:** `attendance-demo/backend/app/db.py` (create)
**Code:**
```python
"""Database connections.

Mirrors marsad/backend/app/core/database/ (async SQLAlchemy there). Here: psycopg 3, synchronous,
one short connection per unit of work, rows as dicts.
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
        # Teach this connection the `vector` type: numpy arrays go in as vectors and come out as
        # numpy arrays. Fails if `CREATE EXTENSION vector` was never run in this database.
        register_vector(conn)
        yield conn
```
**Explanation:**
- `with psycopg.connect(...) as conn:` makes the whole block **one transaction**: if anything
  inside raises, nothing it did is saved. This mirrors how Marsad keeps related writes atomic
  (for example, an enrollment's vectors replace the old ones all at once or not at all).
- `row_factory=dict_row` returns rows as `{"id": 1, "name": "Sara"}`, which FastAPI can send as
  JSON directly.
- A new connection per request is fine for a demo (a few milliseconds). A real service uses a
  pool (`psycopg_pool`); Marsad's SQLAlchemy engine has one.

**Run / Test:** start the Python prompt and type the lines after `>>>` (this works the same in
PowerShell, cmd and bash, with no quoting problems):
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
- `psycopg.ProgrammingError: vector type not found in the database`: the schema of Step 3 was run
  in a different database than the one in `DATABASE_URL`.
- `connection refused`: PostgreSQL is not running (Windows: Services → `postgresql-x64-17`).

---

### Step 7: The first FastAPI app and a health check
**Goal:** a running API that proves it can reach the database.
**File:** `attendance-demo/backend/app/main.py` (create)
**Code:**
```python
"""The FastAPI application (mirrors marsad/backend/app/main.py create_app, much smaller)."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import config
from app.db import get_conn

app = FastAPI(title="Attendance demo")

# The React app runs on another origin (port 5180), so the browser needs CORS permission.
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
- **A plain `def` endpoint** (not `async def`) is run by FastAPI in a thread pool, so blocking
  database or model calls do not freeze the server. All our HTTP endpoints are plain `def`.
- **CORS** is the browser's rule that a page on `http://localhost:5180` may only call
  `http://localhost:8010` if the API allows that origin. Marsad lists exact origins in
  `CORS_ORIGINS` too (`marsad/backend/app/core/middleware/cors.py`).
- `/health` is the first thing to check when anything breaks: it proves the API runs, the
  database answers, and pgvector is installed.

**Run / Test:**
```bash
uvicorn app.main:app --reload --port 8010
# in a second terminal:
curl http://localhost:8010/health
```
**✅ You should now see:** `{"status":"ok","pgvector":"0.8.1"}`. The interactive docs are at
http://localhost:8010/docs.
**⚠️ Common mistakes:**
- Running `uvicorn` from the wrong folder: it must be `attendance-demo/backend`, or `app.main`
  cannot be imported.
- Port 8010 already in use: pick another port, and later change `VITE_API_URL` to match.

---

# Part 2. The ML model

### Step 8: Load the face detector and the face embedder
**Goal:** load MTCNN and InceptionResnetV1 once, and name the weights with their SHA-256.
**File:** `attendance-demo/backend/app/ml/model.py` (create)
**Code:**
```python
"""Load the face detector and the face embedder once, and name the embedder's weights.

Mirrors three Marsad files:
- marsad/ML/mrsad_ml/runtime/model_loader.py (each model is loaded once, lazily)
- marsad/ML/mrsad_ml/recognition/infrastructure/loading/facenet_weights.py (stock or fine-tuned)
- marsad/ML/mrsad_ml/recognition/infrastructure/loading/checkpoint_reader.py (strict loading)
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
# Training checkpoints sometimes wrap the weights in one of these keys (same list as Marsad).
_STATE_DICT_KEYS = ("backbone_state_dict", "state_dict", "model_state_dict")


@dataclass(frozen=True)
class Models:
    detector: MTCNN
    embedder: InceptionResnetV1
    source: str  # "vggface2" or "finetuned"
    model_version: str  # SHA-256 of the weights file; stored next to every vector


_models: Models | None = None
_load_lock = threading.Lock()


def file_sha256(path: Path) -> str:
    """SHA-256 of a file, read 1 MiB at a time (weight files are ~100 MB)."""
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
    # Downloads ~107 MB into <torch home>/checkpoints the first time, then reads it from there.
    model = InceptionResnetV1(pretrained="vggface2", classify=False)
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
    # The training run kept VGGFace2's 8631-class classifier ("logits.*"). Recognition only needs
    # the 512-d embedding, and InceptionResnetV1(classify=False) has no logits layer to load into.
    state = {name: tensor for name, tensor in state.items() if not name.startswith("logits.")}
    model = InceptionResnetV1(pretrained=None, classify=False)
    model.load_state_dict(state, strict=True)  # strict: any missing or extra key is an error
    return model, file_sha256(path)


def load_models() -> Models:
    """Build the models the first time, return the same objects every time after."""
    global _models
    with _load_lock:
        if _models is None:
            torch.set_num_threads(config.TORCH_THREADS)
            detector = MTCNN(
                image_size=IMAGE_SIZE,
                margin=config.MTCNN_MARGIN,
                min_face_size=config.MTCNN_MIN_FACE_SIZE,
                keep_all=True,  # every face in the image, not just one
                post_process=False,  # keep 0..255 pixels; we normalise ourselves (Step 9)
                select_largest=False,  # order faces by probability, not size
                device=torch.device("cpu"),
            )
            if config.FACE_CHECKPOINT_PATH:
                embedder, version = _load_finetuned(Path(config.FACE_CHECKPOINT_PATH))
                source = "finetuned"
            else:
                embedder, version = _load_stock_vggface2()
                source = "vggface2"
            embedder.eval()  # inference mode for BatchNorm and Dropout layers
            for parameter in embedder.parameters():
                parameter.requires_grad_(False)  # we never train
            _models = Models(detector, embedder, source, version)
        return _models
```
**Explanation:**
- **MTCNN** is a three-stage face detector (P-Net, R-Net, O-Net) whose weights ship inside the
  `facenet-pytorch` package, so it needs no download. With `keep_all=True` it returns every face.
  That is what makes recognising many students in one frame possible.
- **`post_process=False`** matters: with `True`, MTCNN would standardise pixels as
  `(x − 127.5) / 128`, but we normalise as `(x / 255 − 0.5) / 0.5`. Two conventions in one
  pipeline is a classic silent bug. Marsad switches MTCNN's off for the same reason.
- **InceptionResnetV1** maps a 160×160 RGB face to 512 numbers. `pretrained="vggface2"` uses
  weights trained on the VGGFace2 dataset (3.3 million photos of 9,131 people).
- **The fallback.** With `FACE_CHECKPOINT_PATH` empty, you get the stock weights, which are what
  Marsad uses. If you have the team's `.pth`, point `FACE_CHECKPOINT_PATH` at it.
  - It is a bare `state_dict` of 716 tensors, including two `logits.*` keys we drop.
  - Vectors from it get a different `model_version`, so they are never compared with
    stock-model vectors.
- **`strict=True`.** `strict=False` would happily load a checkpoint of a different network,
  silently leave layers random, and produce vectors that look normal and mean nothing.
- **`model_version`** = SHA-256 of the weights file. The stock file hashes to
  `281cebca8662831adb987a874bdcb36e73f5b1c6dc5ee5878f305e985625d99b`, the same value Marsad stores.
- **The lock** makes sure two requests arriving at startup do not both load 100 MB of weights.

> In Marsad the models live in a separate worker process (`marsad/backend/app/core/inference/pool.py`)
> so the API process never imports torch and a slow inference never blocks it. Here they live in
> the API process behind a lock, which is simpler and fast enough for one classroom.

**Run / Test:**
```bash
python -c "from app.ml.model import load_models; m = load_models(); print(m.source, m.model_version[:16])"
```
**✅ You should now see:** a download progress bar the first time, then `vggface2 281cebca8662831a`.
**⚠️ Common mistakes:**
- The download fails behind a proxy. Download
  `https://github.com/timesler/facenet-pytorch/releases/download/v2.2.9/20180402-114759-vggface2.pt`
  in a browser and put it in `C:\Users\<you>\.cache\torch\checkpoints\` (`~/.cache/torch/checkpoints/`
  on macOS/Linux).
- `Missing key(s) in state_dict` with the team's checkpoint: the file is not an InceptionResnetV1
  checkpoint. Do **not** "fix" it with `strict=False`.

---

### Step 9: From image bytes to face vectors
**Goal:** one function that turns any photo into a list of faces, each with a box, a probability
and a 512-number unit vector.
**File:** `attendance-demo/backend/app/ml/embedding.py` (create)
**Code:**
```python
"""Image bytes in; every face's box, probability and 512-d unit vector out.

Mirrors marsad/ML/mrsad_ml/recognition/:
- infrastructure/inference/mtcnn_face_detector.py (MtcnnFaceDetector.detect)
- rules/face_filter.py (keeps_face)
- preprocessing/pixel_normalisation.py (normalise)
- infrastructure/inference/facenet_embedder.py (FaceEmbedder.embed)
"""

import io
import threading
from dataclasses import dataclass

import numpy as np
import torch
from PIL import Image, UnidentifiedImageError

from app import config
from app.ml.model import EMBEDDING_DIMENSIONS, IMAGE_SIZE, load_models

Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse "decompression bomb" images
_inference_lock = threading.Lock()  # one image through the models at a time


class BadImageError(ValueError):
    """The bytes are not an image PIL can read."""


@dataclass(frozen=True)
class Face:
    box: tuple[float, float, float, float]  # x1, y1, x2, y2 in the image's own pixels
    probability: float  # how sure MTCNN is that this is a face (0..1)
    embedding: np.ndarray  # shape (512,), float32, length 1


def decode_image(data: bytes) -> Image.Image:
    """Bytes -> RGB image, or BadImageError. The bytes are never written anywhere."""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()  # force the full decode now, so a broken file fails here
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise BadImageError("not a readable image") from exc
    return image.convert("RGB")


def keeps_face(probability: float | None, box) -> bool:
    """A detection counts if MTCNN is sure enough and both sides are large enough."""
    width = box[2] - box[0]
    height = box[3] - box[1]
    return (
        probability is not None
        and probability >= config.MTCNN_MIN_PROBABILITY
        and width >= config.MTCNN_MIN_FACE_SIZE
        and height >= config.MTCNN_MIN_FACE_SIZE
    )


def normalise(crops: torch.Tensor) -> torch.Tensor:
    """0..255 pixels -> -1..1, the range the network was trained on: (x/255 - 0.5) / 0.5."""
    return (crops / 255.0 - 0.5) / 0.5


def find_faces(image: Image.Image) -> list[Face]:
    """Detect, crop, normalise and embed every face. Most confident face first."""
    models = load_models()
    with _inference_lock, torch.inference_mode():
        boxes, probabilities = models.detector.detect(image)  # boxes: (N, 4), probabilities: (N,)
        if boxes is None:
            return []
        keep = [index for index, p in enumerate(probabilities) if keeps_face(p, boxes[index])]
        if not keep:
            return []
        # Cut each kept box (+ margin) out of the image and resize it: (K, 3, 160, 160), 0..255.
        crops = models.detector.extract(image, boxes[keep], save_path=None)
        if crops.ndim == 3:  # defensive: a single crop can come back without the batch axis
            crops = crops.unsqueeze(0)
        if tuple(crops.shape[1:]) != (3, IMAGE_SIZE, IMAGE_SIZE):
            raise RuntimeError(f"unexpected crop shape {tuple(crops.shape)}")
        vectors = models.embedder(normalise(crops))  # (K, 512): one forward pass for all faces
        vectors = torch.nn.functional.normalize(vectors, p=2, dim=1)  # every row now has length 1
    faces = [
        Face(
            box=tuple(float(value) for value in boxes[index]),
            probability=float(probabilities[index]),
            embedding=vectors[position].numpy().astype(np.float32),
        )
        for position, index in enumerate(keep)
    ]
    if any(face.embedding.shape != (EMBEDDING_DIMENSIONS,) for face in faces):
        raise RuntimeError("the model returned an unexpected embedding size")
    return sorted(faces, key=lambda face: face.probability, reverse=True)
```
**Explanation:**

1. **`decode_image`** reads the JPEG/PNG from memory. Nothing is saved to disk; Marsad promises the
   same ("frames are analysed and discarded").
2. **`detector.detect(image)`** returns `boxes` with shape `(N, 4)` as `[x1, y1, x2, y2]` and
   `probabilities` with shape `(N,)`, or `None` when there is no face.
3. **`keeps_face`** drops unsure detections (below 0.95) and tiny faces (under 40 px). Tiny faces
   give poor vectors, which give wrong matches.
4. **`extract`** cuts each box out with a 20 px margin and resizes it to 160×160:
   `crops.shape == (K, 3, 160, 160)`, values 0..255, channels first (C, H, W) as PyTorch expects.
5. **`normalise`** maps 0..255 to −1..1. It must be exactly what the network saw in training; a
   different formula still runs but gives worse vectors with no error.
6. **`embedder(...)`** runs all K faces through the network in **one batch**: `(K, 3, 160, 160)` →
   `(K, 512)`. One batch of 9 faces is much faster than 9 separate calls.
7. **`normalize(p=2, dim=1)`** divides each row by its length, so every vector has length 1 and
   cosine similarity becomes a plain dot product (see the [ML deep dive](#ml-deep-dive)).
8. **`inference_mode()`** tells torch not to record gradients: faster and less memory.

**Run / Test:** put any photo of yourself at `backend/me.jpg`, then:
```bash
python -c "from app.ml.embedding import decode_image, find_faces; faces = find_faces(decode_image(open('me.jpg','rb').read())); print(len(faces), [round(f.probability, 3) for f in faces], faces[0].embedding.shape, round(float((faces[0].embedding ** 2).sum()), 4))"
```
**✅ You should now see:** something like `1 [1.0] (512,) 1.0`: one face, a sure detection, 512
numbers, and a squared length of 1.0. A group photo prints a larger first number.
**⚠️ Common mistakes:**
- `IndexError` on `faces[0]`: no face was found. Try a clearer, front-facing photo, larger than
  40 px per face.
- Forgetting `post_process=False` in Step 8 and normalising again here: the vectors are subtly
  wrong and matching quality drops with no error message.

---

### Step 10: Feel the cosine similarity with two photos
**Goal:** see the numbers the thresholds are about, before writing any matching code.
**File:** `attendance-demo/backend/scripts/compare_photos.py` (create)
**Code:**
```python
"""Compare two photos: the cosine similarity of the most confident face in each.

    python -m scripts.compare_photos a.jpg b.jpg
"""

import sys
from pathlib import Path

from app import config
from app.ml.embedding import decode_image, find_faces


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: python -m scripts.compare_photos A.jpg B.jpg")
    vectors = []
    for name in sys.argv[1:]:
        faces = find_faces(decode_image(Path(name).read_bytes()))
        if not faces:
            raise SystemExit(f"{name}: no face found")
        vectors.append(faces[0].embedding)
    similarity = float(vectors[0] @ vectors[1])  # both have length 1, so this IS the cosine
    print(f"cosine similarity = {similarity:.3f}")
    if similarity >= config.MATCH_ACCEPT:
        print(f"-> at or above MATCH_ACCEPT ({config.MATCH_ACCEPT}): would count as the same person")
    elif similarity >= config.MATCH_REVIEW:
        print(f"-> between MATCH_REVIEW ({config.MATCH_REVIEW}) and MATCH_ACCEPT: only a suggestion")
    else:
        print(f"-> below MATCH_REVIEW ({config.MATCH_REVIEW}): different people")


if __name__ == "__main__":
    main()
```
**Explanation:**
- `vectors[0] @ vectors[1]` is the dot product of two 512-vectors. Because both have length 1, it
  equals the cosine of the angle between them: 1.0 for the same direction, about 0 for unrelated.
- This is exactly the number pgvector will compute for us later (`1 − (a <=> b)`).

**Run / Test:**
```bash
python -m scripts.compare_photos me.jpg me2.jpg        # two different photos of you
python -m scripts.compare_photos me.jpg friend.jpg     # you and someone else
```
**✅ You should now see:** typically **0.6–0.85** for two photos of the same person and **−0.1–0.3**
for two different people. Real values depend on light and pose; that spread is why the thresholds
exist.
**⚠️ Common mistakes:**
- Running `python scripts/compare_photos.py` instead of `python -m scripts.compare_photos`: then
  `app` cannot be imported. Use `-m` from the `backend` folder.

---

# Part 3. Students and enrollment API

> **About the test commands.** `curl` examples are written for bash: macOS/Linux terminals, or
> **Git Bash** on Windows. On Windows PowerShell, call `curl.exe` instead of `curl`, or simply use
> the interactive docs at http://localhost:8010/docs ("Try it out" on any endpoint). Both send
> exactly the same request.

### Step 11: The students endpoints
**Goal:** add a student with a unique name, list all students with their enrollment status, and
read one.
**File:** `attendance-demo/backend/app/routers/students.py` (create), `attendance-demo/backend/app/main.py` (edit)
**Code:**
```python
"""Students: add one, list them all, read one.

In Marsad students are mirrored from the SIS, and their enrollment status is listed by
GET /api/students (marsad/backend/app/features/enrollment/routes/student_routes.py).
"""

import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import get_conn
from app.ml.model import load_models

router = APIRouter(tags=["students"])

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"  # "something@something.something", nothing fancier


class StudentIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str | None = Field(default=None, max_length=254, pattern=EMAIL_PATTERN)


# Shared by the list and the single read. Photos are counted only for the CURRENT model_version;
# vectors made by another model are "stale" and can never match (Marsad shows the same banner).
_STUDENT_QUERY = """
    SELECT s.id, s.name, s.email, s.warning_sent_at, s.created_at,
           COUNT(e.id) FILTER (WHERE e.model_version = %(model_version)s) AS photos,
           COUNT(e.id) FILTER (WHERE e.model_version <> %(model_version)s) AS stale_photos,
           (SELECT COUNT(*)
              FROM attendance a
              JOIN attendance_sessions x ON x.id = a.session_id
             WHERE a.student_id = s.id AND a.status = 'absent' AND x.status = 'ended') AS absences
    FROM students s
    LEFT JOIN face_embeddings e ON e.student_id = s.id
"""


def _with_enrolled(row: dict) -> dict:
    return {**row, "enrolled": row["photos"] > 0}


@router.post("/students", status_code=201)
def create_student(body: StudentIn) -> dict:
    name = " ".join(body.name.split())  # "  Sara   Nassar " -> "Sara Nassar"
    if not name:
        raise HTTPException(422, "The name is blank")
    try:
        with get_conn() as conn:
            row = conn.execute(
                "INSERT INTO students (name, email) VALUES (%s, %s) RETURNING id, name, email, created_at",
                (name, body.email),
            ).fetchone()
    except psycopg.errors.UniqueViolation:
        # The unique index on lower(trim(name)) refused it: the database is the judge, not Python.
        raise HTTPException(409, f"A student called {name!r} already exists") from None
    return row


@router.get("/students")
def list_students() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            _STUDENT_QUERY + " GROUP BY s.id ORDER BY lower(s.name)",
            {"model_version": load_models().model_version},
        ).fetchall()
    return [_with_enrolled(row) for row in rows]


@router.get("/students/{student_id}")
def get_student(student_id: int) -> dict:
    with get_conn() as conn:
        row = conn.execute(
            _STUDENT_QUERY + " WHERE s.id = %(student_id)s GROUP BY s.id",
            {"model_version": load_models().model_version, "student_id": student_id},
        ).fetchone()
    if row is None:
        raise HTTPException(404, "No such student")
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
from app.ml.model import load_models
from app.routers import students

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load the models before the first request (Marsad: INFERENCE_WARMUP=true), so a missing or
    # broken checkpoint shows up at startup, not in the middle of somebody's enrollment.
    models = await run_in_threadpool(load_models)
    logger.info("face model %s, model_version %s", models.source, models.model_version[:16])
    yield


app = FastAPI(title="Attendance demo", lifespan=lifespan)

# The React app runs on another origin (port 5180), so the browser needs CORS permission.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(students.router)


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
    }
```
**Explanation:**
- **`StudentIn`** is a Pydantic model: FastAPI validates the JSON body against it and answers 422
  by itself for a missing or too-long name, or an email without `@`.
- **The name rule lives in the database** (the unique index of Step 3). Python only tidies spaces.
  Checking "does this name exist?" in Python and then inserting would let two simultaneous
  requests both pass. The database cannot be raced.
- **`COUNT(...) FILTER (WHERE ...)`** counts two different things in one pass over the joined rows.
- **`absences`** is computed, never stored. It is the same idea as Marsad's `final_absence_counts`.
  The tables are already there from Step 3, so the column simply shows 0 until Part 7.
- **The `lifespan` function** runs once when the server starts: the model loads before the first
  request instead of during it.

**Run / Test:** restart uvicorn (it reloads by itself with `--reload`), then:
```bash
curl -X POST http://localhost:8010/students -H "Content-Type: application/json" -d '{"name": "Sara Nassar", "email": "sara@example.com"}'
curl -X POST http://localhost:8010/students -H "Content-Type: application/json" -d '{"name": "  sara   nassar "}'
curl http://localhost:8010/students
```
**✅ You should now see:**
- the first call: `201` with `{"id":1,"name":"Sara Nassar",...}`;
- the second: `409` with `{"detail":"A student called 'sara nassar' already exists"}`;
- the list: `[{"id":1,"name":"Sara Nassar",...,"photos":0,"stale_photos":0,"absences":0,"enrolled":false}]`.

**⚠️ Common mistakes:**
- Sending the body without `Content-Type: application/json`: FastAPI answers 422 "Input should be
  a valid dictionary".
- A `%` sign inside the SQL string (for example `LIKE 'a%'`) must be written `%%` when the query
  has parameters, because psycopg uses `%s` / `%(name)s` placeholders.

---

### Step 12: The enrollment endpoint
**Goal:** 3–5 photos of a student in; one stored vector per photo out, or a clear refusal and
nothing stored.
**File:** `attendance-demo/backend/app/services/enrollment.py` (create), `attendance-demo/backend/app/routers/enrollment.py` (create), `attendance-demo/backend/app/main.py` (edit)
**Code:**
```python
"""Biometric enrollment: 3-5 photos of one student -> stored vectors, or a refusal and nothing stored.

Mirrors marsad/backend/app/features/enrollment/services/enrollment_service.py (enroll_student).
Step 26 adds the look-alike ("twins") check; this first version checks the photos themselves.
"""

import numpy as np

from app import config
from app.db import get_conn
from app.ml.embedding import BadImageError, decode_image, find_faces
from app.ml.model import load_models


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
    scores = [
        float(vectors[i] @ vectors[j])
        for i in range(len(vectors))
        for j in range(i + 1, len(vectors))
    ]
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
            faces = find_faces(decode_image(data))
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


def require_student(student_id: int) -> dict:
    with get_conn() as conn:
        student = conn.execute("SELECT id, name FROM students WHERE id = %s", (student_id,)).fetchone()
    if student is None:
        raise EnrollmentError(404, "student_not_found", "No such student")
    return student


def save_vectors(conn, student_id: int, vectors: list[np.ndarray], model_version: str) -> None:
    """Replace the student's vectors, inside the caller's transaction (all or nothing)."""
    conn.execute("DELETE FROM face_embeddings WHERE student_id = %s", (student_id,))
    for vector in vectors:
        conn.execute(
            "INSERT INTO face_embeddings (student_id, embedding, model_version) VALUES (%s, %s, %s)",
            (student_id, vector, model_version),
        )


def enroll_student(
    student_id: int,
    photos: list[bytes],
    *,
    confirm_distinct_from: list[int] | None = None,
    distinct_reason: str | None = None,
) -> dict:
    """Replace the student's vectors with these photos' vectors, or refuse and change nothing.

    `confirm_distinct_from` and `distinct_reason` answer the look-alike question of Step 26.
    """
    student = require_student(student_id)
    if not config.ENROLL_MIN_PHOTOS <= len(photos) <= config.ENROLL_MAX_PHOTOS:
        raise EnrollmentError(
            422,
            "wrong_photo_count",
            f"Enrollment needs {config.ENROLL_MIN_PHOTOS} to {config.ENROLL_MAX_PHOTOS} photos; "
            f"{len(photos)} were sent",
        )
    vectors = photo_vectors(photos)
    consistency = weakest_pair(vectors)
    if consistency < config.ENROLL_CONSISTENCY:
        # Usually a batch that mixes two people. Refuse it all: a partial enrollment would attach
        # somebody else's face to this student for good.
        raise EnrollmentError(
            422,
            "inconsistent_photos",
            f"These photos do not seem to show the same person (weakest pair {consistency:.2f}, "
            f"minimum {config.ENROLL_CONSISTENCY:.2f}). Retake them, one person per photo.",
        )
    model_version = load_models().model_version
    with get_conn() as conn:
        save_vectors(conn, student_id, vectors, model_version)
    return {
        "student_id": student_id,
        "name": student["name"],
        "photos": len(vectors),
        "consistency": round(consistency, 3),
        "model_version": model_version[:16],
        "confirmed_distinct": [],
    }
```
```python
"""POST /students/{id}/enroll: multipart photos in, stored vectors out.

Mirrors marsad/backend/app/features/enrollment/routes/face_enrollment_routes.py.
"""

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app import config
from app.services.enrollment import EnrollmentError, enroll_student

router = APIRouter(tags=["enrollment"])


@router.post("/students/{student_id}/enroll")
def enroll(
    student_id: int,
    photos: list[UploadFile] = File(...),
    confirm_distinct_from: list[int] = Form(default=[]),
    distinct_reason: str | None = Form(default=None),
) -> dict:
    # Read at most one byte more than allowed: enough to know a photo is too large.
    payloads = [photo.file.read(config.ENROLL_MAX_PHOTO_BYTES + 1) for photo in photos]
    try:
        return enroll_student(
            student_id,
            payloads,
            confirm_distinct_from=confirm_distinct_from,
            distinct_reason=distinct_reason,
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
from app.ml.model import load_models
from app.routers import enrollment, students

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load the models before the first request (Marsad: INFERENCE_WARMUP=true), so a missing or
    # broken checkpoint shows up at startup, not in the middle of somebody's enrollment.
    models = await run_in_threadpool(load_models)
    logger.info("face model %s, model_version %s", models.source, models.model_version[:16])
    yield


app = FastAPI(title="Attendance demo", lifespan=lifespan)

# The React app runs on another origin (port 5180), so the browser needs CORS permission.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(students.router)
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
    }
```
**Explanation:**
- **Validate everything before writing anything.** The order is:
  1. the student exists;
  2. the photo count is in range;
  3. each photo is an image with exactly one face;
  4. the photos agree with each other.

  Only then do we touch the table. A refusal at any point leaves the old enrollment as it was.
- **Exactly one face per photo**: an enrollment photo must be unambiguous. With two faces, we
  could not know which one is the student.
- **Batch consistency** (`weakest_pair ≥ 0.60`): every pair of photos must look like the same
  person. With 3 photos there are 3 pairs, and the weakest one decides. This catches "photo 3 is
  actually the student's friend".
- **Problems name the photo by its index** (`"photo": 2`), never by its content. That is Marsad's
  rule too.
- **`save_vectors`** runs the DELETE and the INSERTs in one transaction (the `with get_conn()`
  block), so re-enrolling is atomic.
- **The router stays thin:** read the upload, call the service, turn its error into an HTTP error.
  The rules live in `services/`, where they can be tested without HTTP.
- **`photo.file.read(limit + 1)`** never reads more than 8 MB + 1 byte, however large the upload.

**Run / Test:** three photos of the same person (`a.jpg b.jpg c.jpg`), then a group photo:
```bash
curl -F photos=@a.jpg -F photos=@b.jpg -F photos=@c.jpg http://localhost:8010/students/1/enroll
curl -F photos=@a.jpg -F photos=@b.jpg -F photos=@group.jpg http://localhost:8010/students/1/enroll
curl http://localhost:8010/students/1
```
**✅ You should now see:**
- the first call: `{"student_id":1,"name":"Sara Nassar","photos":3,"consistency":0.6..,"model_version":"281cebca8662831a","confirmed_distinct":[]}`;
- the second: `422` with `{"detail":{"code":"photos_rejected",...,"details":[{"photo":2,"problem":"several_faces"}]}}`;
- the student now shows `"photos":3,"enrolled":true`.

In SQL you can see the vectors themselves:
`psql -U postgres -d attendance_demo -c "SELECT student_id, vector_dims(embedding), model_version FROM face_embeddings;"`
**⚠️ Common mistakes:**
- Forgetting `python-multipart` (Step 4): FastAPI refuses to start any endpoint that takes
  `File`/`Form`.
- Testing with 2 photos and getting `wrong_photo_count`: the minimum is 3 (`ENROLL_MIN_PHOTOS`).
  Lower it in `.env` only for quick experiments.

---

# Part 4. The React app

### Step 13: Create the Vite React app
**Goal:** an empty React app on port 5180 with the router installed.
**File:** `attendance-demo/frontend/vite.config.js` (edit), `attendance-demo/frontend/.env`, `src/index.css`, `src/main.jsx`, `src/App.jsx` (edit)
**Code:**
```bash
cd attendance-demo
npm create vite@latest frontend -- --template react
cd frontend
npm install
npm install react-router@7.18.4
# remove the template's demo files we will not use
# Windows PowerShell:
Remove-Item src\App.css; Remove-Item -Recurse src\assets
# macOS / Linux:
rm src/App.css; rm -r src/assets
```
```js
// attendance-demo/frontend/vite.config.js
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// Port 5180 so the demo never collides with Marsad's dev servers (5173, 5174).
export default defineConfig({
  plugins: [react()],
  server: { port: 5180, strictPort: true },
});
```
```env
# attendance-demo/frontend/.env
VITE_API_URL=http://localhost:8010
```
```css
/* attendance-demo/frontend/src/index.css */
:root {
  font-family: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
  color: #1f2937;
  background: #f8fafc;
}
* { box-sizing: border-box; }
body { margin: 0; }
header { display: flex; align-items: center; gap: 2rem; padding: 0.75rem 1.5rem; background: #0f172a; color: #fff; }
header nav { display: flex; gap: 1rem; }
header a { color: #cbd5e1; text-decoration: none; }
header a.active { color: #fff; font-weight: 600; }
main { padding: 1.5rem; max-width: 1100px; margin: 0 auto; }
h1 { margin-top: 0; }
h2 { font-size: 1.1rem; }
.row { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; margin: 0.75rem 0; }
input, textarea, select, button { font: inherit; padding: 0.45rem 0.7rem; border: 1px solid #cbd5e1; border-radius: 6px; }
button { background: #2563eb; color: #fff; border-color: #2563eb; cursor: pointer; }
button:disabled { opacity: 0.5; cursor: default; }
button.secondary { background: #fff; color: #1f2937; border-color: #cbd5e1; }
table { width: 100%; border-collapse: collapse; background: #fff; }
th, td { text-align: left; padding: 0.5rem 0.6rem; border-bottom: 1px solid #e2e8f0; }
.error { color: #b91c1c; }
.ok { color: #15803d; }
.warn { color: #b45309; }
.muted { color: #64748b; }
.card { background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 1rem; margin: 1rem 0; }
.thumbs { display: flex; flex-wrap: wrap; gap: 0.75rem; }
.thumbs figure { margin: 0; text-align: center; }
.thumbs img { width: 120px; height: 90px; object-fit: cover; border-radius: 6px; display: block; }
.stage { position: relative; width: 100%; max-width: 960px; background: #000; }
.stage video { width: 100%; display: block; }
.stage canvas { position: absolute; inset: 0; pointer-events: none; }
video.preview { width: 320px; background: #000; border-radius: 6px; display: block; margin: 0.5rem 0; }
```
```jsx
// attendance-demo/frontend/src/main.jsx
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
// attendance-demo/frontend/src/App.jsx
export default function App() {
  return (
    <>
      <header>
        <strong>Attendance demo</strong>
      </header>
      <main>
        <p>The pages arrive from Step 15.</p>
      </main>
    </>
  );
}
```
**Explanation:**
- **`npm create vite@latest ... --template react`** scaffolds a React app with Vite as the dev
  server and bundler. It is the same toolchain as Marsad's frontend.
- **`react-router` 7** is pinned to Marsad's version. In v7 everything is imported from
  `react-router`; there is no separate `react-router-dom`.
- **`VITE_API_URL`**: only variables starting with `VITE_` reach browser code, and they are baked
  in when Vite starts. Restart `npm run dev` after changing `.env`.
- **`StrictMode`** runs effects twice in development, on purpose, to expose missing cleanup. Our
  camera and WebSocket code cleans up after itself, so you will not notice it.

**Run / Test:**
```bash
npm run dev
```
**✅ You should now see:** `Local: http://localhost:5180/`; the page shows the dark header and "The
pages arrive from Step 15."
**⚠️ Common mistakes:**
- `Port 5180 is in use`: something else uses it. Change the port here **and** in the backend's
  `CORS_ORIGINS`.
- Leaving `import './App.css'` in `App.jsx` after deleting the file: replace the whole file with
  the code above.

---

### Step 14: A small API client
**Goal:** three helpers (`getJson`, `sendJson`, `sendForm`) that turn API errors into readable
messages.
**File:** `attendance-demo/frontend/src/api.js` (create)
**Code:**
```js
// The one place the frontend learns where the API is (Marsad: marsad/frontend/src/config/env.js).
export const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8010').replace(/\/+$/, '');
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
    body = text; // not JSON (for example a plain "Internal Server Error")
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
  // No Content-Type header: the browser writes multipart/form-data with the right boundary itself.
  return handle(await fetch(`${API_URL}${path}`, { method: 'POST', body: form }));
}
```
**Explanation:**
- **Every request goes through `handle`**, so every page shows the same kind of error message:
  - a plain string (`"No such student"`);
  - FastAPI's validation list, joined into one line;
  - our `{code, message, details}` object.
- **`ApiError.detail`** keeps the whole object, so a page can react to a specific `code` (the
  enrollment page does, for `photos_rejected` and `look_alike`).
- **`WS_URL`** is derived from `API_URL`, so the HTTP and WebSocket addresses can never disagree.

**Run / Test:** with the backend running, open http://localhost:5180, press F12 → Console, and run:
```js
await (await fetch('http://localhost:8010/health')).json()
```
**✅ You should now see:** `{status: 'ok', pgvector: '0.8.1', face_model: 'vggface2', model_version: '281cebca8662831a'}`.
That call came from the 5180 origin, so it also proves CORS works.
**⚠️ Common mistakes:**
- The console says `blocked by CORS policy`: `CORS_ORIGINS` in `backend/.env` must be exactly
  `http://localhost:5180`, with no trailing slash. `127.0.0.1` and `localhost` are different origins.

---

### Step 15: The students page
**Goal:** a page to add students and see who is enrolled.
**File:** `attendance-demo/frontend/src/pages/StudentsPage.jsx` (create), `attendance-demo/frontend/src/App.jsx` (edit)
**Code:**
```jsx
// attendance-demo/frontend/src/pages/StudentsPage.jsx
import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router';

import { getJson, sendJson } from '../api.js';

export default function StudentsPage() {
  const [students, setStudents] = useState([]);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setStudents(await getJson('/students'));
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

  async function addStudent(event) {
    event.preventDefault(); // stop the browser's own form submission (a full page reload)
    setError('');
    try {
      await sendJson('/students', 'POST', { name, email: email.trim() || null });
      setName('');
      setEmail('');
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section>
      <h1>Students</h1>
      <form className="row" onSubmit={addStudent}>
        <input
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder="Full name (unique)"
          required
          maxLength={100}
        />
        <input
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          placeholder="Email (for absence warnings)"
          type="email"
        />
        <button type="submit">Add student</button>
      </form>
      {error && <p className="error">{error}</p>}
      {loading ? (
        <p className="muted">Loading…</p>
      ) : students.length === 0 ? (
        <p className="muted">No students yet.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Email</th>
              <th>Face</th>
              <th>Absences</th>
              <th>Warning sent</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {students.map((student) => (
              <tr key={student.id}>
                <td>{student.name}</td>
                <td>{student.email ?? '—'}</td>
                <td>
                  {student.enrolled ? (
                    <span className="ok">Enrolled ({student.photos} photos)</span>
                  ) : (
                    <span className="muted">Not enrolled</span>
                  )}
                  {student.stale_photos > 0 && (
                    <span className="warn"> · {student.stale_photos} from another model: re-enroll</span>
                  )}
                </td>
                <td>{student.absences}</td>
                <td>{student.warning_sent_at ? new Date(student.warning_sent_at).toLocaleString() : '—'}</td>
                <td>
                  <Link to={`/enroll/${student.id}`}>{student.enrolled ? 'Re-enroll' : 'Enroll face'}</Link>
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
// attendance-demo/frontend/src/App.jsx
import { NavLink, Route, Routes } from 'react-router';

import StudentsPage from './pages/StudentsPage.jsx';

export default function App() {
  return (
    <>
      <header>
        <strong>Attendance demo</strong>
        <nav>
          <NavLink to="/" end>Students</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<StudentsPage />} />
        </Routes>
      </main>
    </>
  );
}
```
**Explanation:**
- **`load` is wrapped in `useCallback`** so it is the same function on every render. The effect
  runs it once on mount, and `addStudent` calls it again after a successful insert.
- **The list is reloaded from the server after adding**, instead of being pushed into local
  state. The server is the single source of truth: it trimmed the name, assigned the id, and
  counts photos.
- **`NavLink`** adds the CSS class `active` to the current link (styled in `index.css`); `end`
  makes `/` match only exactly `/`.
- **The "Enroll face" link** points at a route that comes in Step 17. Until then it shows an
  empty page.

**Run / Test:** open http://localhost:5180, add "Karim Aoun" and then "karim aoun".
**✅ You should now see:** Karim appears in the table with "Not enrolled"; the second attempt shows
the red message `A student called 'karim aoun' already exists`. Sara (from Step 11) shows
"Enrolled (3 photos)".
**⚠️ Common mistakes:**
- A blank page with `Failed to fetch` in the console: the backend is not running, or
  `VITE_API_URL` is wrong (restart `npm run dev` after editing `.env`).

---

### Step 16: A webcam hook
**Goal:** one reusable hook that starts the webcam, stops it, and captures a JPEG frame.
**File:** `attendance-demo/frontend/src/hooks/useCamera.js` (create)
**Code:**
```js
// Mirrors marsad/frontend/src/shared/hooks/useCamera.js: getUserMedia + a canvas -> JPEG blob.
import { useCallback, useEffect, useRef, useState } from 'react';

export function useCamera({ width = 1280, height = 720 } = {}) {
  const videoRef = useRef(null); // the <video> element the page renders
  const streamRef = useRef(null); // the MediaStream, so we can stop its tracks later
  const [active, setActive] = useState(false);
  const [error, setError] = useState('');

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop()); // turns the camera light off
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

  /** The current video frame as a JPEG Blob (quality 0.92, as in Marsad), or null if not ready. */
  const capture = useCallback(() => {
    const video = videoRef.current;
    if (!video || !video.videoWidth) return Promise.resolve(null);
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth; // the camera's real resolution, not the size on screen
    canvas.height = video.videoHeight;
    canvas.getContext('2d').drawImage(video, 0, 0);
    return new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.92));
  }, []);

  useEffect(() => stop, [stop]); // turn the camera off when the page goes away

  return { videoRef, active, error, start, stop, capture };
}
```
**Explanation:**
- **`getUserMedia`** asks the browser for the camera. Browsers only allow it on **HTTPS or
  `localhost`** (a "secure context"); that is why the demo runs on localhost.
- **`ideal` sizes** are a wish, not a demand: the browser picks the closest mode the camera
  supports.
- **`capture`** draws the current frame on an off-screen canvas at the camera's real resolution
  and encodes it as JPEG. JPEG at 0.92 is about 100–200 KB at 1280×720, small enough to send a
  few times a second.
- **The cleanup effect** stops the tracks when the component unmounts. Without it, the camera
  light stays on after you leave the page.

**Run / Test:** nothing renders it yet; Step 17 uses it. Check that the dev server still compiles
(no red error overlay at http://localhost:5180).
**✅ You should now see:** the students page, unchanged.
**⚠️ Common mistakes:**
- Calling `start()` when the `<video>` element is not rendered: `videoRef.current` is `null`.
  Pages must always render the `<video>` (hide it rather than leave it out).

---

### Step 17: The enrollment page
**Goal:** pick files or take webcam photos, see thumbnails, enroll, and read any refusal.
**File:** `attendance-demo/frontend/src/pages/EnrollPage.jsx` (create), `attendance-demo/frontend/src/App.jsx` (edit)
**Code:**
```jsx
// attendance-demo/frontend/src/pages/EnrollPage.jsx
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
  const { studentId } = useParams();
  const camera = useCamera({ width: 640, height: 480 });
  const [student, setStudent] = useState(null);
  const [photos, setPhotos] = useState([]); // File (from disk) or Blob (from the webcam)
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null); // an ApiError, so we can read error.detail.code
  const [confirmed, setConfirmed] = useState([]); // look-alikes confirmed as different people (Step 26)
  const [reason, setReason] = useState('');

  useEffect(() => {
    getJson(`/students/${studentId}`).then(setStudent).catch(setError);
  }, [studentId, result]); // reload after an enrollment to show the new photo count

  // Thumbnails: temporary blob: URLs, released when the list changes or the page closes.
  const previews = useMemo(() => photos.map((photo) => URL.createObjectURL(photo)), [photos]);
  useEffect(() => () => previews.forEach((url) => URL.revokeObjectURL(url)), [previews]);

  function addFiles(event) {
    const files = Array.from(event.target.files ?? []);
    setPhotos((current) => [...current, ...files]);
    event.target.value = ''; // lets you pick the same file again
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
      setResult(await sendForm(`/students/${studentId}/enroll`, form));
      setPhotos([]);
      setConfirmed([]);
      setReason('');
    } catch (err) {
      setError(err); // the photos stay, so you can fix the problem and send again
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
        <Link to="/">← Students</Link>
      </p>
      <h1>Enroll {student ? student.name : '…'}</h1>
      {student && (
        <p className="muted">
          {student.enrolled
            ? `Enrolled with ${student.photos} photos. Enrolling again replaces them.`
            : 'Not enrolled yet.'}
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
          <h2>These photos look like other students</h2>
          <p>
            Enroll only if you are sure they are different people (for example twins). Tick each one and
            write why.
          </p>
          {lookAlikes.map((match) => (
            <label key={match.student_id} className="row">
              <input
                type="checkbox"
                checked={confirmed.includes(match.student_id)}
                onChange={() => toggleConfirmed(match.student_id)}
              />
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
                <li key={problem.photo}>
                  Photo #{problem.photo} {PROBLEMS[problem.problem] ?? problem.problem}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {result && (
        <p className="ok">
          Enrolled {result.photos} photos (weakest pair {result.consistency})
          {result.confirmed_distinct.length > 0 &&
            `, confirmed different from ${result.confirmed_distinct.length} look-alike(s)`}
          .
        </p>
      )}
    </section>
  );
}
```
```jsx
// attendance-demo/frontend/src/App.jsx
import { NavLink, Route, Routes } from 'react-router';

import EnrollPage from './pages/EnrollPage.jsx';
import StudentsPage from './pages/StudentsPage.jsx';

export default function App() {
  return (
    <>
      <header>
        <strong>Attendance demo</strong>
        <nav>
          <NavLink to="/" end>Students</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<StudentsPage />} />
          <Route path="/enroll/:studentId" element={<EnrollPage />} />
        </Routes>
      </main>
    </>
  );
}
```
**Explanation:**
- **Photos are collected in the browser first** (`photos` state) and sent together in **one**
  `multipart/form-data` request, because the backend checks them as a batch (one face each, all
  the same person).
- **Webcam captures are `Blob`s without a name**, so `form.append(..., photo.name ?? 'camera-N.jpg')`
  gives them one. FastAPI needs a filename to treat a part as a file.
- **`URL.createObjectURL`** makes a temporary local URL for a thumbnail. It holds memory until
  `revokeObjectURL`, hence the cleanup effect.
- **On an error the photos stay**, so you can remove the bad one (the message says "Photo #2 has
  more than one face") and send again.
- **The look-alike box** reacts to the 409 `look_alike` refusal added in Step 26. Until then it
  never appears; it is written now so this page does not have to change later.

**Run / Test:** on the students page click **Enroll face** next to Karim. Take 3 webcam photos
(turn your head slightly between them) and click **Enroll 3 photo(s)**. Then try 3 photos where
one shows two people.
**✅ You should now see:**
- `Enrolled 3 photos (weakest pair 0.7…)`, and back on the students page "Enrolled (3 photos)";
- the second attempt lists `Photo #… has more than one face`.

**⚠️ Common mistakes:**
- Enrolling **yourself** as two students (for example "Sara" and "Karim" with your own face): it
  works now, but Step 26 will rightly refuse it as a look-alike. Use different people, or delete
  one: `DELETE FROM students WHERE id = …;`.
- Very dark or backlit captures: "no face the detector is sure of". Face a window or a lamp.

---

# Part 5. Live recognition of many faces

### Step 18: The identity decision
**Goal:** turn "how similar is this face to each student" into accept, review or reject, exactly
as Marsad's `decide` does.
**File:** `attendance-demo/backend/app/ml/matching.py` (create)
**Code:**
```python
"""The identity decision for one face: accept, review or reject.

Mirrors marsad/ML/mrsad_ml/recognition/rules/match_rule.py (decide) and the domain types
recognition/domain/candidate.py and match_decision.py. Pure logic: no torch, no database, so it
can be tested with plain numbers.
"""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Candidate:
    """One student's score for one face: the similarity of their closest enrollment photo."""

    student_id: int
    name: str
    similarity: float


@dataclass(frozen=True)
class Decision:
    outcome: str  # "accept" | "review" | "reject"
    student_id: int | None
    name: str | None
    similarity: float  # the best student's score (0.0 when nobody is enrolled)
    runner_up: float | None  # the second-best student's score, if there is one
    reason: str  # why, in words (shown on the live page, handy while learning)


def decide(candidates: Iterable[Candidate], *, accept: float, review: float, margin: float) -> Decision:
    """Accept: score >= accept AND at least `margin` ahead of the runner-up. Review: score >= review
    (including a high score whose runner-up is too close). Reject: anything lower."""
    ranked = sorted(candidates, key=lambda candidate: candidate.similarity, reverse=True)
    if not ranked:
        return Decision("reject", None, None, 0.0, None, "nobody is enrolled")
    best = ranked[0]
    runner_up = ranked[1].similarity if len(ranked) > 1 else None
    clear = runner_up is None or best.similarity - runner_up >= margin
    if best.similarity >= accept and clear:
        return Decision("accept", best.student_id, best.name, best.similarity, runner_up, "above accept with a clear lead")
    if best.similarity >= review:
        why = "runner-up too close" if best.similarity >= accept else "between review and accept"
        return Decision("review", best.student_id, best.name, best.similarity, runner_up, why)
    return Decision("reject", None, None, best.similarity, runner_up, "below review")


def label(decision: Decision) -> str:
    """What the overlay writes on a face's box."""
    if decision.outcome == "accept":
        return decision.name or "?"
    if decision.outcome == "review":
        return f"{decision.name}?"
    return "Unknown"
```
**Explanation:**
- **A `Candidate` is one student, not one photo.** Step 19's query already keeps each student's
  closest photo.
- **Three outcomes, not two:**
  - **accept**: confident enough that, after the extra checks of Part 6 and K-of-T, the AI may
    write a draft "present";
  - **review**: plausible, so a person should look; the overlay writes `Sara?`, and it never
    counts towards a mark;
  - **reject**: below 0.39 the false-match rate is so high that even showing a name would mislead,
    so it is `Unknown`.
- **The margin is the first line of defence against look-alikes.** If the best student is 0.52
  and the second is 0.50, the model cannot tell them apart, so the face becomes a review instead
  of a coin flip.
- **The runner-up is a *different student*.** Two photos of the same student never compete,
  because the query groups by student.

**Run / Test:**
```bash
python -c "from app.ml.matching import Candidate as C, decide; t = dict(accept=0.47, review=0.39, margin=0.05); print(decide([C(1, 'Sara', 0.62), C(2, 'Maya', 0.31)], **t).outcome); print(decide([C(1, 'Sara', 0.52), C(2, 'Maya', 0.50)], **t).reason); print(decide([C(1, 'Sara', 0.42)], **t).outcome); print(decide([C(1, 'Sara', 0.20)], **t).outcome)"
```
**✅ You should now see:**
```
accept
runner-up too close
review
reject
```
**⚠️ Common mistakes:**
- Comparing only with the threshold and forgetting the margin: two similar-looking students will
  then be swapped on alternate frames.
- Sorting ascending: the "best" becomes the worst. Similarity is higher-is-closer; pgvector's
  *distance* is lower-is-closer.

---

### Step 19: Every pgvector query in one module
**Goal:** the four database searches recognition and enrollment need, written with pgvector's
`<=>` operator.
**File:** `attendance-demo/backend/app/services/face_search.py` (create)
**Code:**
```python
"""Every pgvector query of the demo.

Mirrors marsad/backend/app/features/enrollment/repositories/embedding_repository.py
(best_per_student, best_photo_similarities) and confirmed_pair_repository.py
(are_confirmed_distinct). `<=>` is pgvector's cosine DISTANCE: 1 - cosine similarity.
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
    exclude_student_id: int | None = None,
    min_similarity: float | None = None,
) -> list[Candidate]:
    """The closest students to one face: one score per student (their closest photo), best first.

    limit=None returns every student; exclude_student_id and min_similarity are for enrollment.
    """
    rows = conn.execute(
        """
        SELECT s.id AS student_id,
               s.name,
               1 - MIN(e.embedding <=> %(face)s) AS similarity
        FROM face_embeddings e
        JOIN students s ON s.id = e.student_id
        WHERE e.model_version = %(model_version)s
          AND (%(exclude)s::int IS NULL OR s.id <> %(exclude)s::int)
        GROUP BY s.id, s.name
        HAVING %(min_similarity)s::float8 IS NULL
            OR 1 - MIN(e.embedding <=> %(face)s) >= %(min_similarity)s::float8
        ORDER BY similarity DESC
        LIMIT %(limit)s
        """,
        {
            "face": embedding,
            "model_version": model_version,
            "exclude": exclude_student_id,
            "min_similarity": min_similarity,
            "limit": limit,
        },
    ).fetchall()
    return [Candidate(row["student_id"], row["name"], float(row["similarity"])) for row in rows]


def photo_similarities(
    conn: psycopg.Connection, student_id: int, embedding: np.ndarray, *, model_version: str, limit: int = 2
) -> list[float]:
    """One student's `limit` most similar photos to this face, most similar first."""
    rows = conn.execute(
        """
        SELECT 1 - (embedding <=> %(face)s) AS similarity
        FROM face_embeddings
        WHERE student_id = %(student_id)s AND model_version = %(model_version)s
        ORDER BY embedding <=> %(face)s
        LIMIT %(limit)s
        """,
        {"face": embedding, "student_id": student_id, "model_version": model_version, "limit": limit},
    ).fetchall()
    return [float(row["similarity"]) for row in rows]


def are_confirmed_distinct(conn: psycopg.Connection, first: int, second: int) -> bool:
    """True if a person confirmed these two students are different people (twins)."""
    a, b = sorted((first, second))  # pairs are stored smallest id first
    row = conn.execute(
        "SELECT 1 FROM confirmed_distinct_pairs WHERE student_a_id = %s AND student_b_id = %s",
        (a, b),
    ).fetchone()
    return row is not None


def look_alikes(
    conn: psycopg.Connection,
    vectors: list[np.ndarray],
    *,
    student_id: int,
    model_version: str,
    min_similarity: float,
) -> list[Candidate]:
    """Every OTHER student at least `min_similarity` close to any of these vectors, closest first."""
    closest: dict[int, Candidate] = {}
    for vector in vectors:
        for candidate in top_candidates(
            conn,
            vector,
            model_version=model_version,
            limit=None,
            exclude_student_id=student_id,
            min_similarity=min_similarity,
        ):
            known = closest.get(candidate.student_id)
            if known is None or candidate.similarity > known.similarity:
                closest[candidate.student_id] = candidate
    return sorted(closest.values(), key=lambda candidate: candidate.similarity, reverse=True)
```
**Explanation:**
- **`e.embedding <=> %(face)s`** is the cosine distance between a stored vector and the new face.
  `register_vector` (Step 6) lets us pass the numpy array directly; pgvector receives it as a
  `vector(512)`.
- **`MIN(...) ... GROUP BY s.id`** keeps each student's **closest** photo, which is Marsad's
  `MATCH_COMBINE=max`. A student with one poor photo is not penalised for it.
- **`1 - MIN(distance)`** turns distance back into similarity, so everything above this module
  thinks in "higher is closer".
- **`WHERE e.model_version = ...`** never compares vectors from two different models.
- **`LIMIT 2`**: `decide` needs exactly the best and the runner-up (Marsad's `DECISION_CANDIDATES = 2`).
- **`%(exclude)s::int IS NULL OR ...`** is an "optional filter" written in SQL. The `::int` cast
  tells PostgreSQL the type of a parameter that may be NULL.
- **The HNSW index is not used here**, because the GROUP BY needs every row of every student.
  For a class of tens of students an exact scan is fast and always right, which is the same choice
  Marsad makes. `EXPLAIN` in the [ML deep dive](#ml-deep-dive) shows when the index *is* used.
- **`look_alikes`** runs the search once per new photo and keeps each other student's highest
  score. Step 26 uses it.

**Run / Test:** with Sara enrolled (Step 12), use a *different* photo of her, `d.jpg`:
```bash
python
>>> from app.db import get_conn
>>> from app.ml.embedding import decode_image, find_faces
>>> from app.ml.model import load_models
>>> from app.services.face_search import top_candidates
>>> face = find_faces(decode_image(open('d.jpg', 'rb').read()))[0]
>>> with get_conn() as conn:
...     print(top_candidates(conn, face.embedding, model_version=load_models().model_version))
...
>>> exit()
```
**✅ You should now see:** something like
`[Candidate(student_id=1, name='Sara Nassar', similarity=0.71...), Candidate(student_id=2, name='Karim Aoun', similarity=0.12...)]`.
With one of the enrolled photos themselves the score is close to 1.0, since it is the same image.
**⚠️ Common mistakes:**
- `operator does not exist: vector <=> numeric[]`: `register_vector` was not called on this
  connection. Always use `get_conn()`.
- Forgetting `::int` / `::float8` on parameters that can be `None`: PostgreSQL answers
  "could not determine data type of parameter $3".

---

### Step 20: Recognise every face in a frame
**Goal:** one function: image bytes in, every face with its box and its decision out.
**File:** `attendance-demo/backend/app/services/recognition.py` (create)
**Code:**
```python
"""Recognise every face in one frame.

Mirrors marsad/backend/app/features/attendance/services/live_attendance_service.py (process_frame),
without the marking, which comes in Part 7. Step 25 adds the look-alike rules to identify().
"""

from dataclasses import dataclass

import numpy as np
import psycopg

from app import config
from app.db import get_conn
from app.ml.embedding import Face, decode_image, find_faces
from app.ml.matching import Candidate, Decision, decide, label
from app.ml.model import load_models
from app.services.face_search import top_candidates


@dataclass(frozen=True)
class RecognisedFace:
    face: Face
    decision: Decision
    twin: Candidate | None = None  # the other student of a confirmed twin pair (Step 25)

    def to_json(self) -> dict:
        decision = self.decision
        return {
            "box": [round(value, 1) for value in self.face.box],
            "probability": round(self.face.probability, 3),
            "outcome": decision.outcome,
            "label": label(decision),
            "student_id": decision.student_id,
            "name": decision.name,
            "similarity": round(decision.similarity, 3),
            "runner_up": None if decision.runner_up is None else round(decision.runner_up, 3),
            "reason": decision.reason,
            "twin": None if self.twin is None else self.twin.name,
        }


@dataclass(frozen=True)
class Recognition:
    width: int  # the frame's size, so the browser can scale the boxes onto the video
    height: int
    faces: list[RecognisedFace]

    def to_json(self) -> dict:
        return {"width": self.width, "height": self.height, "faces": [face.to_json() for face in self.faces]}


def identify(conn: psycopg.Connection, embedding: np.ndarray, model_version: str) -> tuple[Decision, Candidate | None]:
    """The decision for one face."""
    candidates = top_candidates(conn, embedding, model_version=model_version, limit=2)
    decision = decide(candidates, accept=config.MATCH_ACCEPT, review=config.MATCH_REVIEW, margin=config.MATCH_MARGIN)
    return decision, None


def recognise_image(data: bytes) -> Recognition:
    """JPEG/PNG bytes -> every face with its decision. Raises BadImageError for a non-image."""
    image = decode_image(data)
    faces = find_faces(image)  # one batch through the network, however many faces
    model_version = load_models().model_version
    results: list[RecognisedFace] = []
    with get_conn() as conn:  # one connection for all the faces of this frame
        for face in faces:
            decision, twin = identify(conn, face.embedding, model_version)
            results.append(RecognisedFace(face, decision, twin))
    return Recognition(image.width, image.height, results)
```
**Explanation:**
- **Many faces per frame** follows from two choices made earlier: MTCNN with `keep_all=True`
  (Step 8) returns every face, and the embedder handles a batch (Step 9). Here each face is
  **decided independently**, one database search each.
- **`identify` is the single place where a face becomes a decision.** Part 6 extends exactly this
  function, and nothing else has to change.
- **Two faces may both be decided as the same student** (for example a person and their printed
  photo). Marsad decides faces independently too; [Practice exercises](#practice-exercises) has an
  exercise on assigning faces to students one-to-one.
- **`to_json`** rounds the numbers: the browser does not need 17 decimals, and messages stay small.

**Run / Test:**
```bash
python -c "from app.services.recognition import recognise_image; r = recognise_image(open('group.jpg', 'rb').read()); print(r.width, r.height); [print(f['label'], f['similarity'], f['reason']) for f in r.to_json()['faces']]"
```
**✅ You should now see:** the image size, then one line per face, for example
`Sara Nassar 0.68 above accept with a clear lead` and `Unknown 0.18 below review`.
**⚠️ Common mistakes:**
- Opening one database connection per face: it works but is slow with a full classroom. One
  connection per frame is enough.

---

### Step 21: The recognition endpoint and WebSocket
**Goal:** `POST /recognize` for testing one image, and `WS /ws/recognize` for the live camera
with Marsad's ack-based back-pressure.
**File:** `attendance-demo/backend/app/routers/recognition.py` (create), `attendance-demo/backend/app/main.py` (edit), `attendance-demo/backend/scripts/ws_probe.py` (create)
**Code:**
```python
"""Recognition over HTTP (one image, for testing) and over a WebSocket (the live camera).

Mirrors marsad/backend/app/features/realtime/routes/websocket_routes.py (/ws/camera) and
marsad/backend/app/features/attendance/routes/camera_stream.py (stream_frames).
"""

from fastapi import APIRouter, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app import config
from app.ml.embedding import BadImageError
from app.services.recognition import recognise_image

router = APIRouter(tags=["recognition"])


@router.post("/recognize")
def recognize(image: UploadFile = File(...)) -> dict:
    data = image.file.read(config.MAX_FRAME_BYTES + 1)
    if len(data) > config.MAX_FRAME_BYTES:
        raise HTTPException(413, "The image is larger than 4 MB")
    try:
        return recognise_image(data).to_json()
    except BadImageError:
        raise HTTPException(422, "Not a readable image") from None


@router.websocket("/ws/recognize")
async def recognize_socket(websocket: WebSocket) -> None:
    # CORS does not protect WebSockets, so check the page's Origin ourselves, as Marsad does
    # (marsad/backend/app/core/realtime/protocol.py). Command-line tools send no Origin at all.
    origin = websocket.headers.get("origin")
    if origin is not None and origin not in config.CORS_ORIGINS:
        await websocket.close(code=1008)  # 1008 = policy violation
        return
    await websocket.accept()
    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            data = message.get("bytes")
            if data is None:
                continue  # only binary messages are frames; ignore text
            if len(data) > config.MAX_FRAME_BYTES:
                await websocket.send_json({"type": "ack", "error": "frame_too_large"})
                continue
            try:
                # The model and the database block: run them in a worker thread so the event loop
                # keeps serving other sockets meanwhile.
                recognition = await run_in_threadpool(recognise_image, data)
            except BadImageError:
                await websocket.send_json({"type": "ack", "error": "bad_image"})
                continue
            # The ack: the browser sends its next frame only after receiving this.
            await websocket.send_json({"type": "ack", **recognition.to_json()})
    except WebSocketDisconnect:
        return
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
from app.ml.model import load_models
from app.routers import enrollment, recognition, students

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load the models before the first request (Marsad: INFERENCE_WARMUP=true), so a missing or
    # broken checkpoint shows up at startup, not in the middle of somebody's enrollment.
    models = await run_in_threadpool(load_models)
    logger.info("face model %s, model_version %s", models.source, models.model_version[:16])
    yield


app = FastAPI(title="Attendance demo", lifespan=lifespan)

# The React app runs on another origin (port 5180), so the browser needs CORS permission.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(students.router)
app.include_router(enrollment.router)
app.include_router(recognition.router)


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
    }
```
```python
"""Send one image over the recognition WebSocket and print the ack.

    python -m scripts.ws_probe group.jpg            # recognition only
    python -m scripts.ws_probe group.jpg 1          # also feed attendance session 1 (Part 7)
"""

import json
import sys
from pathlib import Path

from websockets.sync.client import connect  # installed with uvicorn[standard]


def main() -> None:
    if len(sys.argv) not in (2, 3):
        raise SystemExit("usage: python -m scripts.ws_probe IMAGE [SESSION_ID]")
    url = "ws://localhost:8010/ws/recognize"
    if len(sys.argv) == 3:
        url += f"?session_id={int(sys.argv[2])}"
    with connect(url) as socket:
        socket.send(Path(sys.argv[1]).read_bytes())  # bytes -> one binary WebSocket message
        print(json.dumps(json.loads(socket.recv()), indent=2))


if __name__ == "__main__":
    main()
```
**Explanation:**
- **Why a WebSocket and not one HTTP request per frame?** One connection stays open, so each
  frame skips the connect and header overhead and the server can push answers. Marsad's camera
  uses `/ws/camera` for the same reason.
- **Back-pressure.** The server answers every frame with an `ack`, and the client sends the next
  frame only after it. At most one frame is in flight, so a slow CPU means fewer frames per
  second, never a growing queue of stale frames. Attendance gains nothing from a frame ten seconds
  old.
- **`run_in_threadpool`** matters inside an `async def` WebSocket handler. Calling the blocking
  model directly would freeze every other connection while it runs.
- **The Origin check**: browsers send the page's origin on a WebSocket handshake, but CORS rules do
  not apply to WebSockets. Any website could open a socket to your API unless the server checks.
- **`message["type"] == "websocket.disconnect"`**: `receive()` returns raw ASGI messages, and a
  closed socket arrives as one of them rather than as an exception.

> In Marsad the first WebSocket message is a sign-in token and the second binds the socket to a
> session (`marsad/backend/app/features/realtime/routes/websocket_routes.py`, `_authenticate_camera`).
> The demo has no accounts, so it starts streaming at once. Step 29 adds the session as a query
> parameter.

**Run / Test:**
```bash
curl -F image=@group.jpg http://localhost:8010/recognize
python -m scripts.ws_probe group.jpg
```
**✅ You should now see:** the same JSON twice (the second has `"type": "ack"` first):
`{"width": 1600, "height": 1067, "faces": [{"box": [...], "label": "Sara Nassar", "outcome": "accept", "similarity": 0.68, ...}, {"label": "Unknown", ...}]}`.
**⚠️ Common mistakes:**
- `ModuleNotFoundError: websockets`: you installed plain `uvicorn` instead of `uvicorn[standard]`.
- Sending the frame as text (base64 in JSON): it works but is a third larger and slower. Send
  bytes.

---

### Step 22: The WebSocket client and the overlay
**Goal:** a browser function that streams frames with the ack protocol, and one that draws boxes
and labels on a canvas over the video.
**File:** `attendance-demo/frontend/src/ws.js` (create), `attendance-demo/frontend/src/overlay.js` (create)
**Code:**
```js
// attendance-demo/frontend/src/ws.js
// Mirrors openCameraStream in marsad/frontend/src/shared/api/ws.js: send a frame, wait for its ack,
// wait intervalMs, send the next. At most one frame is ever in flight.
import { WS_URL } from './api.js';

export function openRecognitionStream({ sessionId = null, grabFrame, onResult, onStatus, intervalMs = 400 }) {
  const query = sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : '';
  const socket = new WebSocket(`${WS_URL}/ws/recognize${query}`);
  let stopped = false;
  let timer = null;

  async function sendNext() {
    if (stopped || socket.readyState !== WebSocket.OPEN) return;
    let blob = null;
    try {
      blob = await grabFrame();
    } catch {
      blob = null; // the camera hiccupped: skip this tick
    }
    if (stopped) return;
    if (!blob) {
      timer = setTimeout(sendNext, intervalMs);
      return;
    }
    socket.send(await blob.arrayBuffer()); // binary message = one JPEG frame
  }

  socket.onopen = () => {
    onStatus?.('streaming');
    sendNext();
  };
  socket.onmessage = (message) => {
    const data = JSON.parse(message.data);
    if (data.type === 'ack') {
      onResult?.(data);
      timer = setTimeout(sendNext, intervalMs); // the next frame leaves only after this ack
    } else if (data.type === 'session_closed') {
      stopped = true;
      onStatus?.('session closed');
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
```
```js
// attendance-demo/frontend/src/overlay.js
// Draws each face's box, label and score on a <canvas> laid exactly over the <video>.
const COLOURS = { accept: '#16a34a', review: '#d97706', reject: '#dc2626' };

export function drawFaces(canvas, video, result) {
  // The canvas is as big as the video ON SCREEN; the boxes are in the FRAME's pixels.
  const width = video.clientWidth;
  const height = video.clientHeight;
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, width, height);
  if (!result?.faces || !result.width) return;

  const scaleX = width / result.width;
  const scaleY = height / result.height;
  ctx.lineWidth = 3;
  ctx.font = '15px system-ui, sans-serif';

  for (const face of result.faces) {
    const [x1, y1, x2, y2] = face.box;
    const colour = COLOURS[face.outcome] ?? COLOURS.reject;
    const left = x1 * scaleX;
    const top = y1 * scaleY;
    ctx.strokeStyle = colour;
    ctx.strokeRect(left, top, (x2 - x1) * scaleX, (y2 - y1) * scaleY);

    const text = `${face.label} ${face.similarity.toFixed(2)}${face.sighting ? ` · ${face.sighting}` : ''}`;
    const labelWidth = ctx.measureText(text).width + 10;
    const labelTop = Math.max(0, top - 22); // keep the label inside the canvas at the top edge
    ctx.fillStyle = colour;
    ctx.fillRect(left, labelTop, labelWidth, 22);
    ctx.fillStyle = '#ffffff';
    ctx.fillText(text, left + 5, labelTop + 16);
  }
}
```
**Explanation:**
- **`openRecognitionStream`** returns a `stop` function, so the page can stop with one call (and
  React can call it on unmount).
- **`intervalMs = 400`** is Marsad's pause after each ack. On a CPU at roughly 0.3–0.6 s per frame,
  you get about 1–2 frames per second. That is plenty, because K-of-T needs 3 accepts within 10
  seconds.
- **Scaling.** The server reports boxes in the frame's own pixels (for example 1280×720), but the
  video may be shown at 960×540. `scaleX` and `scaleY` map one onto the other. That is why the ack
  includes `width` and `height`.
- **Colours**: green = accept, orange = review (a suggestion), red = Unknown.
- **`face.sighting`** stays empty until Part 7, when it shows K-of-T progress such as `2/3`.

**Run / Test:** these are plain modules with nothing to see yet. The dev server must still compile
with no red overlay.
**✅ You should now see:** no errors in the terminal running `npm run dev`.
**⚠️ Common mistakes:**
- Sizing the canvas with CSS only: a canvas has its own pixel size (`canvas.width`), and CSS just
  stretches it, so boxes come out blurry and misplaced. Set `canvas.width` and `canvas.height`.

---

### Step 23: The live page
**Goal:** open the webcam, stream to the backend, and draw every recognised face live.
**File:** `attendance-demo/frontend/src/pages/LivePage.jsx` (create), `attendance-demo/frontend/src/App.jsx` (edit)
**Code:**
```jsx
// attendance-demo/frontend/src/pages/LivePage.jsx
import { useEffect, useRef, useState } from 'react';

import { useCamera } from '../hooks/useCamera.js';
import { drawFaces } from '../overlay.js';
import { openRecognitionStream } from '../ws.js';

export default function LivePage() {
  const camera = useCamera();
  const canvasRef = useRef(null);
  const stopStreamRef = useRef(null);
  const lastAckRef = useRef(0);
  const [status, setStatus] = useState('idle');
  const [result, setResult] = useState(null);
  const [fps, setFps] = useState(0);

  async function start() {
    if (!(await camera.start())) return;
    stopStreamRef.current = openRecognitionStream({
      grabFrame: camera.capture,
      onResult: (data) => {
        const now = performance.now();
        if (lastAckRef.current) setFps(1000 / (now - lastAckRef.current));
        lastAckRef.current = now;
        setResult(data);
      },
      onStatus: setStatus,
    });
  }

  function stop() {
    stopStreamRef.current?.();
    stopStreamRef.current = null;
    camera.stop();
    lastAckRef.current = 0;
    setResult(null);
    setFps(0);
    setStatus('idle');
  }

  // Stop streaming if the user navigates away (the camera hook stops the camera itself).
  useEffect(() => () => stopStreamRef.current?.(), []);

  // Redraw the overlay every time a new ack arrives.
  useEffect(() => {
    if (canvasRef.current && camera.videoRef.current) drawFaces(canvasRef.current, camera.videoRef.current, result);
  }, [result, camera.videoRef]);

  return (
    <section>
      <h1>Live recognition</h1>
      <div className="row">
        {camera.active ? <button onClick={stop}>Stop</button> : <button onClick={start}>Start camera</button>}
        <span className="muted">Status: {status}</span>
        {camera.active && <span className="muted">{fps.toFixed(1)} frames/s</span>}
      </div>
      {camera.error && <p className="error">{camera.error}</p>}
      <div className="stage">
        <video ref={camera.videoRef} muted playsInline />
        <canvas ref={canvasRef} />
      </div>
      {result?.faces?.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Label</th>
              <th>Similarity</th>
              <th>Runner-up</th>
              <th>Why</th>
            </tr>
          </thead>
          <tbody>
            {result.faces.map((face, index) => (
              <tr key={index}>
                <td>{face.label}</td>
                <td>{face.similarity.toFixed(3)}</td>
                <td>{face.runner_up === null ? '—' : face.runner_up.toFixed(3)}</td>
                <td>{face.reason}{face.twin ? ` (twin: ${face.twin})` : ''}</td>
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
// attendance-demo/frontend/src/App.jsx
import { NavLink, Route, Routes } from 'react-router';

import EnrollPage from './pages/EnrollPage.jsx';
import LivePage from './pages/LivePage.jsx';
import StudentsPage from './pages/StudentsPage.jsx';

export default function App() {
  return (
    <>
      <header>
        <strong>Attendance demo</strong>
        <nav>
          <NavLink to="/" end>Students</NavLink>
          <NavLink to="/live">Live</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<StudentsPage />} />
          <Route path="/enroll/:studentId" element={<EnrollPage />} />
          <Route path="/live" element={<LivePage />} />
        </Routes>
      </main>
    </>
  );
}
```
**Explanation:**
- **The `<video>` and the `<canvas>` share one `.stage` box.** The canvas sits on top
  (`position: absolute; inset: 0` in `index.css`) and ignores the mouse (`pointer-events: none`).
- **The frame rate shown is measured** as the time between two acks. It is what the whole loop
  achieves: capture, upload, detection, embedding, search and the 400 ms pause.
- **`result` drives the drawing.** Each ack replaces it, and the effect redraws. Nothing is
  remembered between frames yet; Part 7 adds memory (K-of-T) on the server.
- **The video is not mirrored.** A mirrored preview would need the boxes mirrored too; keeping it
  plain avoids that bug.

**Run / Test:** open http://localhost:5180/live, click **Start camera**, and allow the camera. Stand
in front of it, then ask someone who is not enrolled to join you.
**✅ You should now see:**
- a green box with your name and a score (around 0.6–0.85);
- a red **Unknown** box on the other person;
- the table lists both faces with their runner-up and the reason;
- about 1–2 frames/s on a laptop CPU.

**⚠️ Common mistakes:**
- Everyone is orange (`Name?`): you are between 0.39 and 0.47, usually because the enrollment
  photos were taken in different light. Re-enroll with webcam captures in the room you test in.
- Boxes are offset from faces: the canvas is not exactly on top of the video. Check the `.stage`
  CSS from Step 13.

---

# Part 6. The twins logic

Marsad protects against look-alikes in four places (see [How Marsad does it](#the-look-alike-twins-logic)).
The margin rule is already in `decide` (Step 18). This part adds the other three: the twin rule
and two-photo agreement during recognition, plus the auto-mark level, and "one face, one
identity" at enrollment.

### Step 24: The look-alike rules as pure functions
**Goal:** the twin rule, two-photo agreement and the auto-mark level, as small functions you can
test with numbers.
**File:** `attendance-demo/backend/app/ml/twins.py` (create)
**Code:**
```python
"""Marsad's look-alike rules, as pure functions (no database, no torch).

Mirrors marsad/ML/mrsad_ml/recognition/rules/:
- twin_rule.py         review_confirmed_twins
- photo_agreement.py   two_best_mean, require_agreement
- auto_mark_level.py   require_auto_mark_level
Each rule can only make a decision MORE cautious (accept -> review, review -> reject), never less.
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
        raise ValueError("a student has at least one photo")
    best = sorted(similarities, reverse=True)[:2]
    return sum(best) / len(best)


def require_agreement(decision: Decision, agreement: float | None, *, accept: float, review: float) -> Decision:
    """Hold the decision to the thresholds a second time, on its student's two-best-photo mean."""
    if decision.outcome == "reject" or agreement is None:
        return decision
    if agreement < review:
        return replace(
            decision, outcome="reject", student_id=None, name=None,
            reason=f"only one photo agrees (two-photo mean {agreement:.2f})",
        )
    if decision.outcome == "accept" and agreement < accept:
        return replace(decision, outcome="review", reason=f"two-photo mean {agreement:.2f} below accept")
    return decision


def require_auto_mark_level(decision: Decision, level: float | None) -> Decision:
    """An accept below the auto-mark level is only a suggestion. level=None switches it off."""
    if level is None or decision.outcome != "accept" or decision.similarity >= level:
        return decision
    return replace(decision, outcome="review", reason=f"below the auto-mark level {level:.2f}")
```
**Explanation:**
- **The twin rule.** The margin rule already turns "best 0.52, runner-up 0.50" into a review. For
  students a person has *confirmed* are twins, Marsad wants a wider safety gap: within
  `TWIN_REVIEW_MARGIN` (0.10) it is a review that names both. Identical twins really do score
  about the same, and a stock model cannot separate them reliably.
- **Two-photo agreement.** A stranger may happen to resemble *one* of Sara's three photos (an odd
  angle, a shadow). Requiring her **two best** photos to agree on average catches that. On Marsad's
  held-out test set it cut strangers auto-accepted from 15.9% to 10.5% of frames, without losing a
  genuine accept (`marsad/docs/ml.md`).
- **The auto-mark level** (0.70). The 0.47 threshold was measured for *one* comparison, but a
  camera compares every face with every photo of every student, many times a minute. A picture on
  the wall repeats the same comparison on every frame. Below 0.70 an accept becomes a suggestion
  (`marsad/docs/ml.md`).
- **`dataclasses.replace`** builds a copy with some fields changed; `Decision` is frozen, so a
  rule can never edit a decision in place by accident.

**Run / Test:**
```bash
python -c "from app.ml.matching import Decision as D; from app.ml.twins import *; a = D('accept', 1, 'Sara', 0.66, 0.60, ''); print(review_confirmed_twins(a, confirmed_distinct=True, margin=0.10).outcome, review_confirmed_twins(a, confirmed_distinct=False, margin=0.10).outcome); print(round(two_best_mean([0.66, 0.41, 0.35]), 3), require_agreement(a, two_best_mean([0.66, 0.20]), accept=0.47, review=0.39).outcome); print(require_auto_mark_level(D('accept', 1, 'Sara', 0.55, 0.2, ''), 0.70).outcome, require_auto_mark_level(D('accept', 1, 'Sara', 0.81, 0.2, ''), 0.70).outcome)"
```
**✅ You should now see:**
```
review accept
0.535 review
review accept
```
- twins at 0.66 against 0.60 (lead 0.06 < 0.10): review, but only if they are confirmed twins;
- two-photo means of 0.535 (still fine) and 0.43 (an accept becomes a review);
- 0.55 is below the level, 0.81 above it.

**⚠️ Common mistakes:**
- Applying the rules in a different order than Marsad. The order matters for the reason you see,
  not for safety (every rule only tightens). Keep Marsad's order: twins → agreement → level.

---

### Step 25: Apply the rules during recognition
**Goal:** every face now goes through `decide` → twin rule → two-photo agreement → auto-mark level.
**File:** `attendance-demo/backend/app/services/recognition.py` (edit, whole file)
**Code:**
```python
"""Recognise every face in one frame.

Mirrors marsad/backend/app/features/attendance/services/live_attendance_service.py (process_frame),
without the marking, which comes in Part 7. The order of rules in identify() is Marsad's:
decide -> guard_confirmed_twins -> guard_photo_agreement -> require_auto_mark_level.
"""

from dataclasses import dataclass

import numpy as np
import psycopg

from app import config
from app.db import get_conn
from app.ml.embedding import Face, decode_image, find_faces
from app.ml.matching import Candidate, Decision, decide, label
from app.ml.model import load_models
from app.ml.twins import require_agreement, require_auto_mark_level, review_confirmed_twins, two_best_mean
from app.services.face_search import are_confirmed_distinct, photo_similarities, top_candidates


@dataclass(frozen=True)
class RecognisedFace:
    face: Face
    decision: Decision
    twin: Candidate | None = None  # the other student of a confirmed twin pair

    def to_json(self) -> dict:
        decision = self.decision
        return {
            "box": [round(value, 1) for value in self.face.box],
            "probability": round(self.face.probability, 3),
            "outcome": decision.outcome,
            "label": label(decision),
            "student_id": decision.student_id,
            "name": decision.name,
            "similarity": round(decision.similarity, 3),
            "runner_up": None if decision.runner_up is None else round(decision.runner_up, 3),
            "reason": decision.reason,
            "twin": None if self.twin is None else self.twin.name,
        }


@dataclass(frozen=True)
class Recognition:
    width: int  # the frame's size, so the browser can scale the boxes onto the video
    height: int
    faces: list[RecognisedFace]

    def to_json(self) -> dict:
        return {"width": self.width, "height": self.height, "faces": [face.to_json() for face in self.faces]}


def guard_confirmed_twins(
    conn: psycopg.Connection, decision: Decision, candidates: list[Candidate]
) -> tuple[Decision, Candidate | None]:
    """Mirrors marsad/backend/app/features/enrollment/services/recognition_service.py.

    The database is asked only when the rule could apply: an accept whose runner-up is within the margin.
    """
    margin = config.TWIN_REVIEW_MARGIN
    if (
        margin <= 0
        or decision.outcome != "accept"
        or len(candidates) < 2
        or decision.runner_up is None
        or decision.similarity - decision.runner_up >= margin
    ):
        return decision, None
    best, other = candidates[0], candidates[1]  # top_candidates returns best first
    distinct = are_confirmed_distinct(conn, best.student_id, other.student_id)
    guarded = review_confirmed_twins(decision, confirmed_distinct=distinct, margin=margin)
    return guarded, (other if guarded is not decision else None)


def guard_photo_agreement(conn: psycopg.Connection, decision: Decision, embedding: np.ndarray, model_version: str) -> Decision:
    """Mirrors marsad/backend/app/features/enrollment/services/agreement_service.py."""
    if not config.MATCH_TWO_PHOTO_AGREEMENT or decision.outcome == "reject" or decision.student_id is None:
        return decision
    similarities = photo_similarities(conn, decision.student_id, embedding, model_version=model_version, limit=2)
    agreement = two_best_mean(similarities) if similarities else None
    return require_agreement(decision, agreement, accept=config.MATCH_ACCEPT, review=config.MATCH_REVIEW)


def identify(conn: psycopg.Connection, embedding: np.ndarray, model_version: str) -> tuple[Decision, Candidate | None]:
    """The decision for one face, after every look-alike rule."""
    candidates = top_candidates(conn, embedding, model_version=model_version, limit=2)
    decision = decide(candidates, accept=config.MATCH_ACCEPT, review=config.MATCH_REVIEW, margin=config.MATCH_MARGIN)
    decision, twin = guard_confirmed_twins(conn, decision, candidates)
    decision = guard_photo_agreement(conn, decision, embedding, model_version)
    decision = require_auto_mark_level(decision, config.MATCH_AUTO_MARK_LEVEL)
    return decision, twin


def recognise_image(data: bytes) -> Recognition:
    """JPEG/PNG bytes -> every face with its decision. Raises BadImageError for a non-image."""
    image = decode_image(data)
    faces = find_faces(image)  # one batch through the network, however many faces
    model_version = load_models().model_version
    results: list[RecognisedFace] = []
    with get_conn() as conn:  # one connection for all the faces of this frame
        for face in faces:
            decision, twin = identify(conn, face.embedding, model_version)
            results.append(RecognisedFace(face, decision, twin))
    return Recognition(image.width, image.height, results)
```
**Explanation:**
- **Only `identify` changed**, plus the two guard functions. The WebSocket, the overlay and the
  JSON did not need to change: that is the payoff of Step 20's design.
- **`guard_confirmed_twins` asks the database only when it could matter** (an accept with a close
  runner-up). Most faces skip the query, which keeps frames fast.
- **`twin`** is returned so the page can say "(twin: Maya)". Marsad shows the instructor both names
  for the same reason.
- **`guard_photo_agreement`** needs the decided student's photo scores *for this face*, which is
  the second query of Step 19.

**Run / Test:** restart nothing (uvicorn reloads by itself), open the live page again, and compare
what you see now with Step 23.
**✅ You should now see:** a face at 0.55 that was a green `Sara Nassar 0.55` is now an orange
`Sara Nassar? 0.55`, with the reason "below the auto-mark level 0.70". A clear face above 0.70
stays green. To watch the twin rule fire, use the numbers from Step 24, or enroll two real
siblings and confirm them as different people in Step 26.
**⚠️ Common mistakes:**
- Lowering `MATCH_AUTO_MARK_LEVEL` to get "more green" without understanding the cost: more
  strangers get marked. Measure it as in [Practice exercises](#practice-exercises) before changing it.

---

### Step 26: One face one identity at enrollment
**Goal:** refuse to enroll photos that already belong to another student, unless a person confirms
the two are different people and says why. That confirmation creates the twin pair.
**File:** `attendance-demo/backend/app/services/enrollment.py` (edit, whole file)
**Code:**
```python
"""Biometric enrollment: 3-5 photos of one student -> stored vectors, or a refusal and nothing stored.

Mirrors marsad/backend/app/features/enrollment/services/enrollment_service.py (enroll_student) and
duplicate_service.py (find_duplicates, resolve): "one face, one identity".
"""

import numpy as np
import psycopg

from app import config
from app.db import get_conn
from app.ml.embedding import BadImageError, decode_image, find_faces
from app.ml.matching import Candidate
from app.ml.model import load_models
from app.services.face_search import look_alikes

# Any fixed number. pg_advisory_xact_lock(ENROLLMENT_LOCK) lets one enrollment at a time run the
# look-alike check and the save (Marsad: a per-university lock, duplicate_repository.lock_enrollments).
ENROLLMENT_LOCK = 4242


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
    scores = [
        float(vectors[i] @ vectors[j])
        for i in range(len(vectors))
        for j in range(i + 1, len(vectors))
    ]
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
            faces = find_faces(decode_image(data))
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


def require_student(student_id: int) -> dict:
    with get_conn() as conn:
        student = conn.execute("SELECT id, name FROM students WHERE id = %s", (student_id,)).fetchone()
    if student is None:
        raise EnrollmentError(404, "student_not_found", "No such student")
    return student


def save_vectors(conn, student_id: int, vectors: list[np.ndarray], model_version: str) -> None:
    """Replace the student's vectors, inside the caller's transaction (all or nothing)."""
    conn.execute("DELETE FROM face_embeddings WHERE student_id = %s", (student_id,))
    for vector in vectors:
        conn.execute(
            "INSERT INTO face_embeddings (student_id, embedding, model_version) VALUES (%s, %s, %s)",
            (student_id, vector, model_version),
        )


def confirmed_partners(conn: psycopg.Connection, student_id: int) -> set[int]:
    """Students already confirmed as different people from this one (earlier enrollments)."""
    rows = conn.execute(
        """
        SELECT CASE WHEN student_a_id = %(id)s THEN student_b_id ELSE student_a_id END AS other
        FROM confirmed_distinct_pairs
        WHERE student_a_id = %(id)s OR student_b_id = %(id)s
        """,
        {"id": student_id},
    ).fetchall()
    return {row["other"] for row in rows}


def _public(matches: list[Candidate]) -> list[dict]:
    """What the page may show about a look-alike: who, and how close. Never a vector."""
    return [{"student_id": m.student_id, "name": m.name, "similarity": round(m.similarity, 3)} for m in matches]


def enroll_student(
    student_id: int,
    photos: list[bytes],
    *,
    confirm_distinct_from: list[int] | None = None,
    distinct_reason: str | None = None,
) -> dict:
    """Replace the student's vectors with these photos' vectors, or refuse and change nothing."""
    student = require_student(student_id)
    if not config.ENROLL_MIN_PHOTOS <= len(photos) <= config.ENROLL_MAX_PHOTOS:
        raise EnrollmentError(
            422,
            "wrong_photo_count",
            f"Enrollment needs {config.ENROLL_MIN_PHOTOS} to {config.ENROLL_MAX_PHOTOS} photos; "
            f"{len(photos)} were sent",
        )
    vectors = photo_vectors(photos)
    consistency = weakest_pair(vectors)
    if consistency < config.ENROLL_CONSISTENCY:
        raise EnrollmentError(
            422,
            "inconsistent_photos",
            f"These photos do not seem to show the same person (weakest pair {consistency:.2f}, "
            f"minimum {config.ENROLL_CONSISTENCY:.2f}). Retake them, one person per photo.",
        )
    model_version = load_models().model_version
    confirmed_now = set(confirm_distinct_from or [])
    reason = (distinct_reason or "").strip()

    with get_conn() as conn:
        # From here to COMMIT, one enrollment at a time: two people enrolling look-alikes at the
        # same moment cannot both pass the check. The lock is released at COMMIT or ROLLBACK.
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (ENROLLMENT_LOCK,))
        matches = look_alikes(
            conn,
            vectors,
            student_id=student_id,
            model_version=model_version,
            min_similarity=config.DUPLICATE_LIKELY_SIMILARITY,
        )
        # Tier 1: (almost) the same image as another student's. No override, ever.
        same_image = [m for m in matches if m.similarity >= config.DUPLICATE_SAME_IMAGE_SIMILARITY]
        if same_image:
            raise EnrollmentError(
                409,
                "same_image",
                "These photos are (almost) identical to another student's. A photo can stand for one student only.",
                {"matches": _public(same_image)},
            )
        # Tier 2: a likely match. A person must confirm each one is a different person, with a reason.
        already = confirmed_partners(conn, student_id)
        new_matches = [m for m in matches if m.student_id not in already]
        unconfirmed = [m for m in new_matches if m.student_id not in confirmed_now]
        if unconfirmed:
            raise EnrollmentError(
                409,
                "look_alike",
                "These photos look like other students. Confirm each is a different person, and say why.",
                {"matches": _public(new_matches)},
            )
        if new_matches and not reason:
            raise EnrollmentError(422, "reason_required", "Say why these students are different people")
        for match in new_matches:
            first, second = sorted((student_id, match.student_id))
            conn.execute(
                """
                INSERT INTO confirmed_distinct_pairs (student_a_id, student_b_id, similarity, reason)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (student_a_id, student_b_id)
                DO UPDATE SET similarity = EXCLUDED.similarity, reason = EXCLUDED.reason
                """,
                (first, second, match.similarity, reason),
            )
        save_vectors(conn, student_id, vectors, model_version)

    return {
        "student_id": student_id,
        "name": student["name"],
        "photos": len(vectors),
        "consistency": round(consistency, 3),
        "model_version": model_version[:16],
        "confirmed_distinct": [m.student_id for m in new_matches],
    }
```
**Explanation:**
- **Why at enrollment?** If Sara's photos were enrolled as "Karim", the camera would mark the wrong
  person forever, and no threshold could fix it. The check happens once, where a person is present
  to answer.
- **The tiers:**
  - ≥ 0.97 is the same (or nearly the same) photo, so it is refused with no override. One photo
    can only ever stand for one person.
  - ≥ 0.47 (`DUPLICATE_LIKELY_SIMILARITY`, by default `MATCH_ACCEPT`) is a likely match. It needs a
    tick for each look-alike *and* a written reason.
- **The confirmation creates the twin pair** in `confirmed_distinct_pairs`. That row is what
  Step 25's twin rule looks for during recognition. The two features are one mechanism.
- **Pairs confirmed earlier** (`confirmed_partners`) are not asked again on a re-enrollment.
- **The advisory lock:** without it, two enrollments of the same face at the same second could
  each find "no look-alike" and both save. `pg_advisory_xact_lock` is a lock on a number, held
  until the transaction ends.
- **Everything is still all-or-nothing:** the look-alike check, the pair rows and the new vectors
  are one transaction. A refusal (an exception inside `with get_conn()`) rolls all of it back.

> Marsad has one more tier: a *possible* match at ≥ `MATCH_REVIEW` (0.39) that needs a confirmation
> without a reason. It also stores a SHA-256 of every photo file (`face_photo_hashes`), so the
> identical file is caught even before embedding, and it writes an audit row for every blocked or
> confirmed attempt (`marsad/backend/app/features/enrollment/services/duplicate_service.py`). The
> demo keeps the two tiers that teach the idea. Adding the third is a
> [practice exercise](#practice-exercises).

**Run / Test:** add a student "Test Twin" and try to enroll **your own** photos for them (you are
already enrolled as yourself). Then tick the box, write "test: same person on purpose", and send
again.
```bash
curl -X POST http://localhost:8010/students -H "Content-Type: application/json" -d '{"name": "Test Twin"}'
curl -F photos=@me1.jpg -F photos=@me2.jpg -F photos=@me3.jpg http://localhost:8010/students/3/enroll
curl -F photos=@me1.jpg -F photos=@me2.jpg -F photos=@me3.jpg -F confirm_distinct_from=1 -F "distinct_reason=test: same person on purpose" http://localhost:8010/students/3/enroll
```
**✅ You should now see:**
- the first enrollment: `409 {"detail":{"code":"look_alike",...,"details":{"matches":[{"student_id":1,"name":"...","similarity":0.8...}]}}}`.
  If you reuse the exact files you enrolled yourself with, the code is `same_image` instead, and
  no confirmation helps.
- the second: success with `"confirmed_distinct":[1]`;
- in `psql`: `SELECT * FROM confirmed_distinct_pairs;` shows the pair.
- On the live page your face now has two close candidates: an orange `…?` box with "runner-up
  too close", or "confirmed twins, too close to tell apart".

Delete the test student afterwards (`DELETE FROM students WHERE name = 'Test Twin';`; the pair
and vectors go with it, thanks to `ON DELETE CASCADE`).
**⚠️ Common mistakes:**
- Forgetting the lock and "testing" with one browser tab: the race only appears under concurrent
  requests. The lock costs nothing; keep it.

---

# Part 7. Attendance sessions

### Step 27: K of T confirmation
**Goal:** mark a student only after 3 accepts within 10 seconds; one lucky frame is not enough.
**File:** `attendance-demo/backend/app/ml/tracker.py` (create)
**Code:**
```python
"""K of T: a student is marked present after K accepts within T seconds.

Mirrors marsad/ML/mrsad_ml/recognition/tracking/attendance_tracker.py (AttendanceTracker) and
the per-session live state of marsad/backend/app/features/attendance/services/live_session_registry.py.
Lives in memory only: a restart loses partial counts, which is harmless (students are still in the
room and are counted again within seconds).
"""

import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta

from app import config
from app.ml.matching import Decision


@dataclass(frozen=True)
class Sighting:
    outcome: str  # "ignored" | "already_present" | "suggested" | "counting" | "marked"
    count: int = 0  # accepts inside the window so far
    confidence: float | None = None  # when marked: the best score among the confirming accepts

    def text(self) -> str:
        """Short text for the overlay."""
        if self.outcome == "counting":
            return f"{self.count}/{config.CONFIRM_K}"
        return {"marked": "marked present", "already_present": "present", "suggested": "suggestion"}.get(self.outcome, "")


class SessionTracker:
    """Who has been marked in one session, and who is partway there."""

    def __init__(self, *, confirm_k: int, window_seconds: float, already_present: set[int]) -> None:
        self.confirm_k = confirm_k
        self.window = timedelta(seconds=window_seconds)
        self.marked: set[int] = set(already_present)
        self._hits: dict[int, deque[tuple[datetime, float]]] = {}
        self._lock = threading.Lock()  # two cameras may feed one session at the same time

    def observe(self, decision: Decision, now: datetime) -> Sighting:
        with self._lock:
            student_id = decision.student_id
            if decision.outcome == "reject" or student_id is None:
                return Sighting("ignored")
            if student_id in self.marked:
                return Sighting("already_present")  # seeing them again means nothing new
            if decision.outcome == "review":
                return Sighting("suggested")  # a review NEVER counts towards K
            hits = self._hits.setdefault(student_id, deque())
            hits.append((now, decision.similarity))
            while hits and now - hits[0][0] > self.window:
                hits.popleft()  # forget accepts older than the window
            if len(hits) < self.confirm_k:
                return Sighting("counting", len(hits))
            best = max(score for _, score in hits)  # describe the evidence at its clearest
            del self._hits[student_id]
            self.marked.add(student_id)
            return Sighting("marked", self.confirm_k, best)

    def mark_externally(self, student_id: int) -> None:
        """A person set this student's record: the camera stops counting them."""
        with self._lock:
            self.marked.add(student_id)
            self._hits.pop(student_id, None)


_trackers: dict[int, SessionTracker] = {}
_registry_lock = threading.Lock()


def tracker_for(session_id: int, already_present: set[int]) -> SessionTracker:
    """The session's tracker, created on its first frame with whoever is already present."""
    with _registry_lock:
        tracker = _trackers.get(session_id)
        if tracker is None:
            tracker = SessionTracker(
                confirm_k=config.CONFIRM_K,
                window_seconds=config.CONFIRM_WINDOW_SECONDS,
                already_present=already_present,
            )
            _trackers[session_id] = tracker
        return tracker


def existing_tracker(session_id: int) -> SessionTracker | None:
    with _registry_lock:
        return _trackers.get(session_id)


def forget(session_id: int) -> None:
    """The session ended: drop its memory."""
    with _registry_lock:
        _trackers.pop(session_id, None)
```
**Explanation:**
- **Why K of T?** One frame can be wrong: motion blur, a half-turned head, a look-alike passing by.
  Three agreeing accepts within ten seconds almost never happen by chance. Marsad uses exactly
  `CONFIRM_K=3`, `CONFIRM_WINDOW_SECONDS=10`.
- **The deque** holds `(time, score)` for one student; old entries fall off the front as the
  window slides.
- **The stored confidence is the best score** among the confirming accepts, not the last one.
  Marsad chose that because the confidence is what an instructor reviews.
- **The state is per session and in memory.** It is never saved: it is a running count, not a
  record. The *record* is the attendance row written in Step 28.

**Run / Test:**
```bash
python -c "from datetime import datetime, timedelta, UTC; from app.ml.matching import Decision as D; from app.ml.tracker import SessionTracker; t = SessionTracker(confirm_k=3, window_seconds=10, already_present=set()); now = datetime.now(UTC); a = lambda s: D('accept', 1, 'Sara', s, 0.2, ''); print([t.observe(a(s), now + timedelta(seconds=i * 2)).outcome for i, s in enumerate([0.74, 0.81, 0.77])], t.observe(a(0.9), now + timedelta(seconds=7)).outcome); u = SessionTracker(confirm_k=3, window_seconds=10, already_present=set()); print([u.observe(a(0.8), now + timedelta(seconds=i * 6)).outcome for i in range(3)])"
```
**✅ You should now see:**
```
['counting', 'counting', 'marked'] already_present
['counting', 'counting', 'counting']
```
- Three accepts within 4 seconds mark Sara, and the next sighting is "already present".
- Accepts six seconds apart never fill a ten-second window of three.

**⚠️ Common mistakes:**
- Counting frames instead of time: with a fast camera, three frames are 0.3 s and prove nothing.
  K-of-T is about *time*.

---

### Step 28: The sessions service
**Goal:** start a session, mark students present from camera sightings (once each), let a person
override, and end the session by writing the absences.
**File:** `attendance-demo/backend/app/services/sessions.py` (create)
**Code:**
```python
"""Attendance sessions: start, list, read, mark from the camera, override, end.

Mirrors marsad/backend/app/features/attendance/services/attendance_service.py (start_session,
mark_present_by_ai, set_record, finalize_session) and live_attendance_service.py (_record_mark).
"""

from datetime import UTC, datetime

from app.db import get_conn
from app.ml.tracker import Sighting, existing_tracker, forget, tracker_for
from app.services.recognition import Recognition


class SessionNotFoundError(LookupError):
    pass


class SessionClosedError(Exception):
    """The session has ended: the camera must stop."""


def create_session(title: str) -> dict:
    with get_conn() as conn:
        return conn.execute("INSERT INTO attendance_sessions (title) VALUES (%s) RETURNING *", (title,)).fetchone()


def list_sessions(status: str | None = None) -> list[dict]:
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT x.id, x.title, x.status, x.started_at, x.ended_at,
                   COUNT(a.id) FILTER (WHERE a.status = 'present') AS present,
                   COUNT(a.id) FILTER (WHERE a.status = 'absent') AS absent
            FROM attendance_sessions x
            LEFT JOIN attendance a ON a.session_id = x.id
            WHERE %(status)s::text IS NULL OR x.status = %(status)s::text
            GROUP BY x.id
            ORDER BY x.started_at DESC
            """,
            {"status": status},
        ).fetchall()


def get_session(session_id: int) -> dict:
    """The session, and EVERY student with their record in it (or none yet)."""
    with get_conn() as conn:
        session = conn.execute("SELECT * FROM attendance_sessions WHERE id = %s", (session_id,)).fetchone()
        if session is None:
            raise SessionNotFoundError
        records = conn.execute(
            """
            SELECT s.id AS student_id, s.name, a.status, a.marked_by, a.confidence, a.marked_at
            FROM students s
            LEFT JOIN attendance a ON a.student_id = s.id AND a.session_id = %s
            ORDER BY lower(s.name)
            """,
            (session_id,),
        ).fetchall()
    return {**session, "records": records}


def observe_frame(session_id: int, recognition: Recognition) -> list[Sighting]:
    """Feed one frame's decisions to K-of-T, and write a draft 'present' row for each newly marked student."""
    now = datetime.now(UTC)
    with get_conn() as conn:
        session = conn.execute("SELECT status FROM attendance_sessions WHERE id = %s", (session_id,)).fetchone()
        if session is None or session["status"] != "active":
            raise SessionClosedError
        present = {
            row["student_id"]
            for row in conn.execute("SELECT student_id FROM attendance WHERE session_id = %s", (session_id,))
        }
        tracker = tracker_for(session_id, present)
        sightings: list[Sighting] = []
        for item in recognition.faces:
            sighting = tracker.observe(item.decision, now)
            if sighting.outcome == "marked":
                inserted = conn.execute(
                    """
                    INSERT INTO attendance (session_id, student_id, status, marked_by, confidence)
                    VALUES (%s, %s, 'present', 'ai', %s)
                    ON CONFLICT (session_id, student_id) DO NOTHING
                    RETURNING id
                    """,
                    (session_id, item.decision.student_id, sighting.confidence),
                ).fetchone()
                if inserted is None:
                    # A person set this student's record while the camera was counting: theirs wins.
                    sighting = Sighting("already_present")
            sightings.append(sighting)
    return sightings


def set_record(session_id: int, student_id: int, status: str) -> dict:
    """A person sets a student's record by hand. It replaces whatever the AI wrote."""
    with get_conn() as conn:
        if conn.execute("SELECT 1 FROM attendance_sessions WHERE id = %s", (session_id,)).fetchone() is None:
            raise SessionNotFoundError
        row = conn.execute(
            """
            INSERT INTO attendance (session_id, student_id, status, marked_by, confidence)
            VALUES (%s, %s, %s, 'instructor', NULL)
            ON CONFLICT (session_id, student_id)
            DO UPDATE SET status = EXCLUDED.status, marked_by = 'instructor', confidence = NULL, marked_at = now()
            RETURNING session_id, student_id, status, marked_by
            """,
            (session_id, student_id, status),
        ).fetchone()
    tracker = existing_tracker(session_id)
    if tracker is not None:
        tracker.mark_externally(student_id)  # the camera must not overrule a person
    return row


def end_session(session_id: int) -> dict:
    """End the session: everyone without a record becomes 'absent' (Marsad's Finalize)."""
    with get_conn() as conn:
        session = conn.execute(
            "UPDATE attendance_sessions SET status = 'ended', ended_at = now() WHERE id = %s AND status = 'active' RETURNING *",
            (session_id,),
        ).fetchone()
        if session is None:
            if conn.execute("SELECT 1 FROM attendance_sessions WHERE id = %s", (session_id,)).fetchone() is None:
                raise SessionNotFoundError
            raise SessionClosedError
        absent = conn.execute(
            """
            INSERT INTO attendance (session_id, student_id, status, marked_by)
            SELECT %(session)s, s.id, 'absent', 'instructor'
            FROM students s
            WHERE NOT EXISTS (
                SELECT 1 FROM attendance a WHERE a.session_id = %(session)s AND a.student_id = s.id
            )
            RETURNING student_id
            """,
            {"session": session_id},
        ).fetchall()
    forget(session_id)
    return {"session": session, "absent_student_ids": [row["student_id"] for row in absent]}
```
**Explanation:**
- **Deduplication is done twice, on purpose:**
  - the tracker remembers who is already marked, so the camera stops counting them;
  - the database's `UNIQUE (session_id, student_id)` with `ON CONFLICT DO NOTHING` makes a second
    row impossible, even if two cameras mark the same student in the same instant.
- **`marked_by='ai'` with a confidence** is a *draft* written by the model; `'instructor'` is a
  person's decision. Marsad keeps exactly this separation ("what the model saw" against "what a
  human confirmed").
- **`set_record` uses an upsert** (`ON CONFLICT ... DO UPDATE`): one statement that works whether
  or not a row exists. Then it tells the tracker, so the camera does not overrule the person.
- **`end_session` writes the absences in one `INSERT ... SELECT`:** every student with no row in
  this session gets an `absent` row. **The AI never writes an absence.** It only observes who it
  *does* see. An absence is a person's act, attributed to the instructor.
- **`UPDATE ... WHERE status = 'active' RETURNING *`** makes ending idempotent and race-free: if
  two clicks arrive, only one updates a row; the other learns the session is already closed.

> In Marsad a session goes `active → ended → finalized` and only the instructor's **Finalize** writes
> absences, so the instructor can still correct marks between End and Finalize
> (`marsad/backend/app/features/attendance/services/attendance_service.py`, `finalize_session`). The
> demo merges End and Finalize into one button. Overrides on an ended session are still allowed,
> so corrections remain possible.

**Run / Test:** the endpoints come in Step 29. For now, check that it imports:
```bash
python -c "import app.services.sessions; print('ok')"
```
**✅ You should now see:** `ok`
**⚠️ Common mistakes:**
- Writing absences for students "not seen yet" while the session is still running: someone
  arriving late would get an absence and then a second row. Absences exist only at the end.

---

### Step 29: The sessions endpoints and marking from the camera
**Goal:** HTTP endpoints for sessions, and the WebSocket marks students when it is given a session.
**File:** `attendance-demo/backend/app/routers/sessions.py` (create), `attendance-demo/backend/app/routers/recognition.py` (edit, whole file), `attendance-demo/backend/app/main.py` (edit)
**Code:**
```python
"""Attendance sessions over HTTP (mirrors marsad/backend/app/features/attendance/routes/session_routes.py
and record_routes.py)."""

from typing import Literal

import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.sessions import (
    SessionClosedError,
    SessionNotFoundError,
    create_session,
    end_session,
    get_session,
    list_sessions,
    set_record,
)

router = APIRouter(tags=["sessions"])


class SessionIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class RecordIn(BaseModel):
    status: Literal["present", "absent"]


@router.post("/sessions", status_code=201)
def start(body: SessionIn) -> dict:
    title = body.title.strip()
    if not title:
        raise HTTPException(422, "The title is blank")
    return create_session(title)


@router.get("/sessions")
def list_all(status: Literal["active", "ended"] | None = None) -> list[dict]:
    return list_sessions(status)


@router.get("/sessions/{session_id}")
def read(session_id: int) -> dict:
    try:
        return get_session(session_id)
    except SessionNotFoundError:
        raise HTTPException(404, "No such session") from None


@router.patch("/sessions/{session_id}/records/{student_id}")
def override(session_id: int, student_id: int, body: RecordIn) -> dict:
    try:
        return set_record(session_id, student_id, body.status)
    except SessionNotFoundError:
        raise HTTPException(404, "No such session") from None
    except psycopg.errors.ForeignKeyViolation:
        raise HTTPException(404, "No such student") from None


@router.post("/sessions/{session_id}/end")
def end(session_id: int) -> dict:
    try:
        return end_session(session_id)
    except SessionNotFoundError:
        raise HTTPException(404, "No such session") from None
    except SessionClosedError:
        raise HTTPException(409, "This session has already ended") from None
```
```python
"""Recognition over HTTP (one image, for testing) and over a WebSocket (the live camera).

Mirrors marsad/backend/app/features/realtime/routes/websocket_routes.py (/ws/camera) and
marsad/backend/app/features/attendance/routes/camera_stream.py (stream_frames).
"""

from fastapi import APIRouter, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app import config
from app.ml.embedding import BadImageError
from app.services.recognition import recognise_image
from app.services.sessions import SessionClosedError, observe_frame

router = APIRouter(tags=["recognition"])


@router.post("/recognize")
def recognize(image: UploadFile = File(...)) -> dict:
    data = image.file.read(config.MAX_FRAME_BYTES + 1)
    if len(data) > config.MAX_FRAME_BYTES:
        raise HTTPException(413, "The image is larger than 4 MB")
    try:
        return recognise_image(data).to_json()
    except BadImageError:
        raise HTTPException(422, "Not a readable image") from None


@router.websocket("/ws/recognize")
async def recognize_socket(websocket: WebSocket, session_id: int | None = None) -> None:
    # CORS does not protect WebSockets, so check the page's Origin ourselves, as Marsad does
    # (marsad/backend/app/core/realtime/protocol.py). Command-line tools send no Origin at all.
    origin = websocket.headers.get("origin")
    if origin is not None and origin not in config.CORS_ORIGINS:
        await websocket.close(code=1008)  # 1008 = policy violation
        return
    await websocket.accept()
    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            data = message.get("bytes")
            if data is None:
                continue  # only binary messages are frames; ignore text
            if len(data) > config.MAX_FRAME_BYTES:
                await websocket.send_json({"type": "ack", "error": "frame_too_large"})
                continue
            try:
                # The model and the database block: run them in a worker thread so the event loop
                # keeps serving other sockets meanwhile.
                recognition = await run_in_threadpool(recognise_image, data)
            except BadImageError:
                await websocket.send_json({"type": "ack", "error": "bad_image"})
                continue
            payload = {"type": "ack", **recognition.to_json(), "marked": []}
            if session_id is not None:
                try:
                    sightings = await run_in_threadpool(observe_frame, session_id, recognition)
                except SessionClosedError:
                    await websocket.send_json({"type": "session_closed"})
                    await websocket.close()
                    return
                for face, sighting in zip(payload["faces"], sightings, strict=True):
                    face["sighting"] = sighting.text()
                    if sighting.outcome == "marked":
                        payload["marked"].append({"student_id": face["student_id"], "name": face["name"]})
            # The ack: the browser sends its next frame only after receiving this.
            await websocket.send_json(payload)
    except WebSocketDisconnect:
        return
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
from app.ml.model import load_models
from app.routers import enrollment, recognition, sessions, students

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load the models before the first request (Marsad: INFERENCE_WARMUP=true), so a missing or
    # broken checkpoint shows up at startup, not in the middle of somebody's enrollment.
    models = await run_in_threadpool(load_models)
    logger.info("face model %s, model_version %s", models.source, models.model_version[:16])
    yield


app = FastAPI(title="Attendance demo", lifespan=lifespan)

# The React app runs on another origin (port 5180), so the browser needs CORS permission.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(students.router)
app.include_router(enrollment.router)
app.include_router(recognition.router)
app.include_router(sessions.router)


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
    }
```
**Explanation:**
- **`session_id: int | None = None`** on a WebSocket endpoint reads `?session_id=5` from the URL.
  Without it, the socket only recognises (as in Step 21); with it, each ack also carries every
  face's K-of-T progress (`sighting`) and who was just `marked`.
- **The frame is recognised first and marked second.** The same `Recognition` object feeds both
  the overlay JSON and `observe_frame`, so what you see is what was counted.
- **`zip(..., strict=True)`** raises if the two lists ever differ in length, which would be a bug.
  It is better to crash than to attach a sighting to the wrong face.
- **`session_closed`**: when a session ends (from the sessions page), the next frame finds it
  closed, tells the browser, and closes the socket. Marsad's camera does the same.

**Run / Test:**
```bash
curl -X POST http://localhost:8010/sessions -H "Content-Type: application/json" -d '{"title": "Monday lecture"}'
# send the same photo of an enrolled student 3 times (each run is one frame):
python -m scripts.ws_probe sara.jpg 1
python -m scripts.ws_probe sara.jpg 1
python -m scripts.ws_probe sara.jpg 1
curl http://localhost:8010/sessions/1
curl -X POST http://localhost:8010/sessions/1/end
python -m scripts.ws_probe sara.jpg 1
```
**✅ You should now see:**
- the face's `"sighting"` going `"1/3"`, `"2/3"`, then `"marked present"`, with
  `"marked": [{"student_id": 1, "name": "Sara Nassar"}]` (if the three runs took less than 10 s);
- the session read shows Sara `present` / `ai` with a confidence, and everyone else with no record;
- `end` returns the absent ids;
- the last probe prints `{"type": "session_closed"}`.

If Sara's score is below 0.70, she shows `"suggestion"` instead and is never marked by the camera.
That is the auto-mark level at work: use a clearer photo.
**⚠️ Common mistakes:**
- Waiting more than 10 seconds between probe runs: the window slides and the count restarts.

---

### Step 30: The sessions pages
**Goal:** start and end sessions, watch the roster fill in, correct any mark, and run the camera
for a chosen session.
**File:** `attendance-demo/frontend/src/pages/SessionsPage.jsx` (create), `attendance-demo/frontend/src/pages/SessionDetailPage.jsx` (create), `attendance-demo/frontend/src/pages/LivePage.jsx` (edit, whole file), `attendance-demo/frontend/src/App.jsx` (edit)
**Code:**
```jsx
// attendance-demo/frontend/src/pages/SessionsPage.jsx
import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router';

import { getJson, sendJson } from '../api.js';

export default function SessionsPage() {
  const navigate = useNavigate();
  const [sessions, setSessions] = useState([]);
  const [title, setTitle] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setSessions(await getJson('/sessions'));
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
      const session = await sendJson('/sessions', 'POST', { title });
      setTitle('');
      navigate(`/live?session=${session.id}`); // straight to the camera for this session
    } catch (err) {
      setError(err.message);
    }
  }

  async function end(id) {
    if (!window.confirm('End this session? Everyone not marked present becomes absent.')) return;
    try {
      await sendJson(`/sessions/${id}/end`, 'POST');
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section>
      <h1>Sessions</h1>
      <form className="row" onSubmit={start}>
        <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Title, e.g. Monday lecture" required maxLength={120} />
        <button type="submit">Start session</button>
      </form>
      {error && <p className="error">{error}</p>}
      <table>
        <thead>
          <tr>
            <th>Title</th>
            <th>Status</th>
            <th>Started</th>
            <th>Present</th>
            <th>Absent</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {sessions.map((session) => (
            <tr key={session.id}>
              <td>{session.title}</td>
              <td>{session.status}</td>
              <td>{new Date(session.started_at).toLocaleString()}</td>
              <td>{session.present}</td>
              <td>{session.absent}</td>
              <td className="row">
                {session.status === 'active' && <Link to={`/live?session=${session.id}`}>Camera</Link>}
                <Link to={`/sessions/${session.id}`}>Details</Link>
                {session.status === 'active' && (
                  <button className="secondary" onClick={() => end(session.id)}>End</button>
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
// attendance-demo/frontend/src/pages/SessionDetailPage.jsx
import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router';

import { getJson, sendJson } from '../api.js';

export default function SessionDetailPage() {
  const { sessionId } = useParams();
  const [session, setSession] = useState(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setSession(await getJson(`/sessions/${sessionId}`));
      setError('');
    } catch (err) {
      setError(err.message);
    }
  }, [sessionId]);

  useEffect(() => {
    load();
  }, [load]);

  // While the session is active the camera keeps marking people: refresh every 3 seconds.
  useEffect(() => {
    if (session?.status !== 'active') return undefined;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [session?.status, load]);

  async function setStatus(studentId, status) {
    try {
      await sendJson(`/sessions/${sessionId}/records/${studentId}`, 'PATCH', { status });
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function end() {
    if (!window.confirm('End this session? Everyone not marked present becomes absent.')) return;
    try {
      await sendJson(`/sessions/${sessionId}/end`, 'POST');
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!session) return <p className={error ? 'error' : 'muted'}>{error || 'Loading…'}</p>;

  return (
    <section>
      <p>
        <Link to="/sessions">← Sessions</Link>
      </p>
      <h1>{session.title}</h1>
      <p className="muted">
        {session.status === 'active' ? 'Active — the camera is still marking.' : `Ended ${new Date(session.ended_at).toLocaleString()}`}
      </p>
      {session.status === 'active' && (
        <div className="row">
          <Link to={`/live?session=${session.id}`}>Open the camera</Link>
          <button onClick={end}>End session</button>
        </div>
      )}
      {error && <p className="error">{error}</p>}
      <table>
        <thead>
          <tr>
            <th>Student</th>
            <th>Status</th>
            <th>Marked by</th>
            <th>Confidence</th>
            <th>At</th>
            <th>Correct it</th>
          </tr>
        </thead>
        <tbody>
          {session.records.map((record) => (
            <tr key={record.student_id}>
              <td>{record.name}</td>
              <td className={record.status === 'present' ? 'ok' : record.status === 'absent' ? 'error' : 'muted'}>
                {record.status ?? 'not seen yet'}
              </td>
              <td>{record.marked_by ?? '—'}</td>
              <td>{record.confidence === null ? '—' : record.confidence.toFixed(3)}</td>
              <td>{record.marked_at ? new Date(record.marked_at).toLocaleTimeString() : '—'}</td>
              <td className="row">
                <button className="secondary" onClick={() => setStatus(record.student_id, 'present')}>Present</button>
                <button className="secondary" onClick={() => setStatus(record.student_id, 'absent')}>Absent</button>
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
// attendance-demo/frontend/src/pages/LivePage.jsx
import { useEffect, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router';

import { getJson } from '../api.js';
import { useCamera } from '../hooks/useCamera.js';
import { drawFaces } from '../overlay.js';
import { openRecognitionStream } from '../ws.js';

export default function LivePage() {
  const camera = useCamera();
  const canvasRef = useRef(null);
  const stopStreamRef = useRef(null);
  const lastAckRef = useRef(0);
  const [searchParams, setSearchParams] = useSearchParams();
  const sessionId = searchParams.get('session') ?? '';
  const [sessions, setSessions] = useState([]);
  const [status, setStatus] = useState('idle');
  const [result, setResult] = useState(null);
  const [fps, setFps] = useState(0);
  const [marked, setMarked] = useState([]); // names marked present while this page streamed

  useEffect(() => {
    getJson('/sessions?status=active').then(setSessions).catch(() => setSessions([]));
  }, []);

  async function start() {
    if (!(await camera.start())) return;
    setMarked([]);
    stopStreamRef.current = openRecognitionStream({
      sessionId: sessionId || null,
      grabFrame: camera.capture,
      onResult: (data) => {
        const now = performance.now();
        if (lastAckRef.current) setFps(1000 / (now - lastAckRef.current));
        lastAckRef.current = now;
        setResult(data);
        if (data.marked?.length) setMarked((current) => [...current, ...data.marked.map((m) => m.name)]);
      },
      onStatus: (next) => {
        setStatus(next);
        if (next === 'session closed') stop(); // the session was ended elsewhere
      },
    });
  }

  function stop() {
    stopStreamRef.current?.();
    stopStreamRef.current = null;
    camera.stop();
    lastAckRef.current = 0;
    setResult(null);
    setFps(0);
    setStatus((current) => (current === 'session closed' ? current : 'idle'));
  }

  useEffect(() => () => stopStreamRef.current?.(), []);

  useEffect(() => {
    if (canvasRef.current && camera.videoRef.current) drawFaces(canvasRef.current, camera.videoRef.current, result);
  }, [result, camera.videoRef]);

  return (
    <section>
      <h1>Live recognition</h1>
      <div className="row">
        <label>
          Session:{' '}
          <select
            value={sessionId}
            disabled={camera.active}
            onChange={(event) => setSearchParams(event.target.value ? { session: event.target.value } : {})}
          >
            <option value="">None — recognise only</option>
            {sessions.map((session) => (
              <option key={session.id} value={String(session.id)}>{session.title}</option>
            ))}
          </select>
        </label>
        {camera.active ? <button onClick={stop}>Stop</button> : <button onClick={start}>Start camera</button>}
        <span className="muted">Status: {status}</span>
        {camera.active && <span className="muted">{fps.toFixed(1)} frames/s</span>}
        {sessionId && <Link to={`/sessions/${sessionId}`}>Session details</Link>}
      </div>
      {camera.error && <p className="error">{camera.error}</p>}
      {marked.length > 0 && <p className="ok">Marked present: {marked.join(', ')}</p>}
      <div className="stage">
        <video ref={camera.videoRef} muted playsInline />
        <canvas ref={canvasRef} />
      </div>
      {result?.faces?.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Label</th>
              <th>Similarity</th>
              <th>Runner-up</th>
              <th>Why</th>
              <th>K-of-T</th>
            </tr>
          </thead>
          <tbody>
            {result.faces.map((face, index) => (
              <tr key={index}>
                <td>{face.label}</td>
                <td>{face.similarity.toFixed(3)}</td>
                <td>{face.runner_up === null ? '—' : face.runner_up.toFixed(3)}</td>
                <td>{face.reason}{face.twin ? ` (twin: ${face.twin})` : ''}</td>
                <td>{face.sighting ?? '—'}</td>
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
// attendance-demo/frontend/src/App.jsx
import { NavLink, Route, Routes } from 'react-router';

import EnrollPage from './pages/EnrollPage.jsx';
import LivePage from './pages/LivePage.jsx';
import SessionDetailPage from './pages/SessionDetailPage.jsx';
import SessionsPage from './pages/SessionsPage.jsx';
import StudentsPage from './pages/StudentsPage.jsx';

export default function App() {
  return (
    <>
      <header>
        <strong>Attendance demo</strong>
        <nav>
          <NavLink to="/" end>Students</NavLink>
          <NavLink to="/sessions">Sessions</NavLink>
          <NavLink to="/live">Live</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<StudentsPage />} />
          <Route path="/enroll/:studentId" element={<EnrollPage />} />
          <Route path="/sessions" element={<SessionsPage />} />
          <Route path="/sessions/:sessionId" element={<SessionDetailPage />} />
          <Route path="/live" element={<LivePage />} />
        </Routes>
      </main>
    </>
  );
}
```
**Explanation:**
- **The session travels in the URL** (`/live?session=3`), so "Start session" can jump straight to
  the camera, and a reload keeps the choice. `useSearchParams` reads and writes it.
- **The dropdown is disabled while streaming**, because the socket was opened for one session and
  cannot switch mid-stream.
- **The detail page polls every 3 s** while the session is active, so you watch marks appear.
  Marsad pushes these over a second WebSocket (`/ws/events`); polling is simpler and good enough
  here.
- **"Correct it"** buttons call the override endpoint. That is the human in the loop: whatever the
  AI wrote, a person can change it, and the row then says `marked_by: instructor`.
- **`onStatus('session closed')`** stops the camera when the session is ended from another tab.

**Run / Test:**
1. **Sessions** → type "Tuesday lab" → **Start session**. You land on the live page with the
   session selected.
2. **Start camera** and stay in view. The overlay shows `1/3`, `2/3`, then "marked present", and
   "Marked present: <your name>" appears.
3. Open **Session details** in another tab: you are `present` / `ai` with a confidence, and the
   others are "not seen yet".
4. Click **Absent** next to yourself (you are now `instructor`), then **End session**.

**✅ You should now see:** after ending, the others are `absent`, the camera tab shows
"Status: session closed", and the students page shows each absent student's **Absences** at 1.
**⚠️ Common mistakes:**
- Starting the camera with "None" selected: recognition works, but nothing is marked. Pick the
  session first.

---

# Part 8. Absences and email

### Step 31: Sending email over SMTP
**Goal:** one function that sends an email or raises an error that says why, and a local test
server that prints emails instead of delivering them.
**File:** `attendance-demo/backend/app/services/email.py` (create)
**Code:**
```python
"""Send one email over SMTP.

Mirrors EmailChannel in marsad/backend/app/core/notifications/channels.py, which uses aiosmtplib
(async). The standard library's smtplib does the same job synchronously, which suits our plain-def
endpoints.
"""

import smtplib
import ssl
from email.message import EmailMessage

from app import config


class EmailError(Exception):
    """The email was NOT sent. The message says why, and is stored in notifications_log."""


def send_email(*, to: str, subject: str, body: str) -> None:
    if not config.SMTP_HOST or not config.SMTP_FROM:
        # Fail loudly: a missing setting is a failure, never a silent "sent" (a Marsad rule).
        raise EmailError("SMTP_HOST and SMTP_FROM must be set in backend/.env")
    message = EmailMessage()
    message["From"] = config.SMTP_FROM
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20) as smtp:
            if config.SMTP_STARTTLS:
                smtp.starttls(context=ssl.create_default_context())  # encrypt before logging in
            if config.SMTP_USERNAME:
                smtp.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            smtp.send_message(message)
    except (smtplib.SMTPException, OSError) as exc:
        # Unreachable host, refused login, rejected recipient: the provider's words are the best explanation.
        raise EmailError(f"SMTP refused the message: {type(exc).__name__}: {exc}") from exc
```
**Explanation:**
- **Two outcomes only: it returns (sent) or it raises `EmailError` (not sent).** Marsad's
  `Channel.send()` has the same contract, so no caller can mistake a failure for a success.
- **STARTTLS** upgrades the connection to TLS *before* the password is sent. Gmail requires it on
  port 587.
- **Testing locally:** `aiosmtpd` (installed in Step 4) is a tiny SMTP server that accepts any
  message and prints it. Marsad's development setup uses Mailpit for the same purpose. The `.env`
  of Step 5 already points at it (`localhost:1025`, no TLS, no login).
- **Using Gmail for real:**
  1. turn on 2-Step Verification for the Google account;
  2. create an **App password** (Google Account → Security → App passwords); it is 16 letters;
  3. set in `.env`:
     ```env
     SMTP_HOST=smtp.gmail.com
     SMTP_PORT=587
     SMTP_STARTTLS=true
     SMTP_USERNAME=you@gmail.com
     SMTP_PASSWORD=the16letterapppassword
     SMTP_FROM=you@gmail.com
     ```

  Your normal Gmail password will not work, and never put either one in git.

**Run / Test:** in a **second** terminal (venv active, `backend` folder):
```bash
python -m aiosmtpd -n -l localhost:1025
```
then in the first:
```bash
python -c "from app.services.email import send_email; send_email(to='sara@example.com', subject='Test', body='Hello from the attendance demo'); print('sent')"
```
**✅ You should now see:** `sent`, and in the aiosmtpd terminal:
```
---------- MESSAGE FOLLOWS ----------
From: attendance-demo@localhost
To: sara@example.com
Subject: Test
...
Hello from the attendance demo
------------ END MESSAGE ------------
```
Stop aiosmtpd (Ctrl+C) and run the same command again: it now fails with
`EmailError: SMTP refused the message: ConnectionRefusedError: ...`. That is the loud failure.
**⚠️ Common mistakes:**
- `SMTPAuthenticationError (535)` with Gmail: you used the account password instead of an app
  password, or 2-Step Verification is off.
- Leaving `SMTP_STARTTLS=true` with the local test server: aiosmtpd does not speak TLS by default,
  so the connection fails. Use `false` locally.

---

### Step 32: The absence rule
**Goal:** count each student's absences and, when the count reaches the threshold, send one
warning email: **once ever**, logged whether it worked or not.
**File:** `attendance-demo/backend/app/services/automation.py` (create)
**Code:**
```python
"""The absence rule: one warning email, once, when a student reaches the threshold.

Mirrors the "Warning" step of Marsad's state machine
(marsad/backend/app/features/absence_automation/services/state_machine.py: final_absence_counts,
should_warn) and its outbox (marsad/backend/app/core/notifications/outbox.py): decide and queue
inside a transaction, deliver after the commit, log every attempt.
"""

from datetime import datetime

import psycopg

from app import config
from app.db import get_conn
from app.services.email import EmailError, send_email


def absence_count(conn: psycopg.Connection, student_id: int) -> int:
    """Final absences only: rows marked absent in ENDED sessions. Computed every time, never stored."""
    row = conn.execute(
        """
        SELECT COUNT(*) AS n
        FROM attendance a
        JOIN attendance_sessions x ON x.id = a.session_id
        WHERE a.student_id = %s AND a.status = 'absent' AND x.status = 'ended'
        """,
        (student_id,),
    ).fetchone()
    return int(row["n"])


def should_warn(count: int, warning_sent_at: datetime | None) -> bool:
    """Once ever, at the threshold. >= rather than ==, so lowering the threshold catches everyone past it."""
    return warning_sent_at is None and count >= config.ABSENCE_WARNING_THRESHOLD


def warning_text(name: str, count: int) -> tuple[str, str]:
    subject = "Attendance warning"
    body = (
        f"Dear {name},\n\n"
        f"you have reached {count} absences. Continued absences may affect your standing in this course.\n\n"
        "This message was sent automatically by the attendance demo."
    )
    return subject, body


def run_absence_rules(student_ids: list[int] | None = None) -> list[dict]:
    """Check these students (all when None). Returns one entry per warning processed."""
    queued: list[dict] = []
    # 1. Decide and queue, in ONE transaction. FOR UPDATE locks the student rows, so two runs at the
    #    same moment cannot both decide to warn the same student; SKIP LOCKED lets the second run
    #    skip rows the first is handling instead of waiting.
    with get_conn() as conn:
        students = conn.execute(
            """
            SELECT id, name, email, warning_sent_at
            FROM students
            WHERE warning_sent_at IS NULL
              AND (%(ids)s::int[] IS NULL OR id = ANY(%(ids)s::int[]))
            ORDER BY id
            FOR UPDATE SKIP LOCKED
            """,
            {"ids": student_ids},
        ).fetchall()
        for student in students:
            count = absence_count(conn, student["id"])
            if not should_warn(count, student["warning_sent_at"]):
                continue
            conn.execute("UPDATE students SET warning_sent_at = now() WHERE id = %s", (student["id"],))
            log = conn.execute(
                """
                INSERT INTO notifications_log (student_id, kind, recipient, status)
                VALUES (%s, 'absence_warning', %s, 'pending')
                RETURNING id
                """,
                (student["id"], student["email"]),
            ).fetchone()
            queued.append(
                {"log_id": log["id"], "student_id": student["id"], "name": student["name"],
                 "email": student["email"], "absences": count}
            )
    # 2. Deliver AFTER the commit: a slow or broken mail server can never undo the decision above.
    results: list[dict] = []
    for item in queued:
        status, error = "sent", None
        try:
            if not item["email"]:
                raise EmailError("the student has no email address")
            subject, body = warning_text(item["name"], item["absences"])
            send_email(to=item["email"], subject=subject, body=body)
        except EmailError as exc:
            status, error = "failed", str(exc)
        with get_conn() as conn:
            conn.execute(
                "UPDATE notifications_log SET status = %s, error = %s, sent_at = CASE WHEN %s = 'sent' THEN now() END WHERE id = %s",
                (status, error, status, item["log_id"]),
            )
        results.append({**item, "status": status, "error": error})
    return results
```
**Explanation:**
- **The count is computed, never stored** (`absence_count`). A stored counter would drift the
  first time a person corrects a record. Marsad's `final_absence_counts` is the one definition of
  the count for the same reason.
- **Only final absences count:** rows in *ended* sessions. A running session is a draft.
- **`warning_sent_at`** is what makes the warning fire **once ever**. It is set in the same
  transaction that queues the email.
- **Queue, commit, then deliver** (the "outbox" pattern):
  - the decision and the log row (`pending`) are committed first;
  - then the email is sent, and the row becomes `sent` or `failed` with the reason.

  If the server crashes between the two, the log still shows a `pending` row instead of silently
  losing the warning.
- **Never "silently skipped":** a student with no email address still gets a `failed` row saying
  so. Marsad's rule: nothing is ever reported as sent unless it was.

> Marsad's rule also emails the **instructor** and sends **WhatsApp** to both. It counts per student
> + course + semester, with per-course thresholds (warning 3 and drop 6 by default), and at the drop
> threshold it raises an in-platform **drop prompt** for the instructor
> (`marsad/backend/app/features/absence_automation/services/state_machine.py`). The demo has no
> courses, so it keeps one global threshold and the warning step.

**Run / Test:** with aiosmtpd running (Step 31), make Sara absent 3 times:
```bash
for title in A B C; do
  id=$(curl -s -X POST http://localhost:8010/sessions -H "Content-Type: application/json" -d "{\"title\": \"$title\"}" | python -c "import sys, json; print(json.load(sys.stdin)['id'])")
  curl -s -X POST http://localhost:8010/sessions/$id/end > /dev/null
done
python -c "from app.services.automation import run_absence_rules; print(run_absence_rules())"
python -c "from app.services.automation import run_absence_rules; print(run_absence_rules())"
```
(On PowerShell, create and end three sessions on the **Sessions** page instead of the loop.)
**✅ You should now see:**
- the first run: a list with one entry per student who reached 3, Sara's with `'status': 'sent'`,
  and the email in the aiosmtpd terminal. A student without an email shows `'status': 'failed',
  'error': 'the student has no email address'`.
- the second run: `[]`, because nobody is warned twice.

**⚠️ Common mistakes:**
- Expecting a second email at absence 4 or 5: by design there is none (`warning_sent_at` is set).
  To test again: `UPDATE students SET warning_sent_at = NULL;`.

---

### Step 33: Run the rule when a session ends and on demand
**Goal:** ending a session checks its absent students straight away, and `POST /automation/run`
checks everyone.
**File:** `attendance-demo/backend/app/routers/automation.py` (create), `attendance-demo/backend/app/routers/sessions.py` (edit, whole file), `attendance-demo/backend/app/main.py` (edit)
**Code:**
```python
"""The absence rule on demand, and the notification log."""

from fastapi import APIRouter

from app import config
from app.db import get_conn
from app.services.automation import run_absence_rules

router = APIRouter(tags=["automation"])


@router.post("/automation/run")
def run_now() -> dict:
    """Check every student now (the manual trigger)."""
    return {"threshold": config.ABSENCE_WARNING_THRESHOLD, "warnings": run_absence_rules()}


@router.get("/notifications")
def notifications() -> list[dict]:
    with get_conn() as conn:
        return conn.execute(
            """
            SELECT n.id, n.student_id, s.name, n.kind, n.recipient, n.status, n.error, n.created_at, n.sent_at
            FROM notifications_log n
            JOIN students s ON s.id = n.student_id
            ORDER BY n.created_at DESC
            LIMIT 200
            """
        ).fetchall()
```
```python
"""Attendance sessions over HTTP (mirrors marsad/backend/app/features/attendance/routes/session_routes.py
and record_routes.py)."""

from typing import Literal

import psycopg
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.automation import run_absence_rules
from app.services.sessions import (
    SessionClosedError,
    SessionNotFoundError,
    create_session,
    end_session,
    get_session,
    list_sessions,
    set_record,
)

router = APIRouter(tags=["sessions"])


class SessionIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class RecordIn(BaseModel):
    status: Literal["present", "absent"]


@router.post("/sessions", status_code=201)
def start(body: SessionIn) -> dict:
    title = body.title.strip()
    if not title:
        raise HTTPException(422, "The title is blank")
    return create_session(title)


@router.get("/sessions")
def list_all(status: Literal["active", "ended"] | None = None) -> list[dict]:
    return list_sessions(status)


@router.get("/sessions/{session_id}")
def read(session_id: int) -> dict:
    try:
        return get_session(session_id)
    except SessionNotFoundError:
        raise HTTPException(404, "No such session") from None


@router.patch("/sessions/{session_id}/records/{student_id}")
def override(session_id: int, student_id: int, body: RecordIn) -> dict:
    try:
        return set_record(session_id, student_id, body.status)
    except SessionNotFoundError:
        raise HTTPException(404, "No such session") from None
    except psycopg.errors.ForeignKeyViolation:
        raise HTTPException(404, "No such student") from None


@router.post("/sessions/{session_id}/end")
def end(session_id: int) -> dict:
    try:
        result = end_session(session_id)
    except SessionNotFoundError:
        raise HTTPException(404, "No such session") from None
    except SessionClosedError:
        raise HTTPException(409, "This session has already ended") from None
    # The absences are final now: run the rule for exactly these students (Marsad runs its state
    # machine at Finalize, for every absence that just became final).
    result["warnings"] = run_absence_rules(result["absent_student_ids"]) if result["absent_student_ids"] else []
    return result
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
from app.ml.model import load_models
from app.routers import automation, enrollment, recognition, sessions, students

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load the models before the first request (Marsad: INFERENCE_WARMUP=true), so a missing or
    # broken checkpoint shows up at startup, not in the middle of somebody's enrollment.
    models = await run_in_threadpool(load_models)
    logger.info("face model %s, model_version %s", models.source, models.model_version[:16])
    yield


app = FastAPI(title="Attendance demo", lifespan=lifespan)

# The React app runs on another origin (port 5180), so the browser needs CORS permission.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(students.router)
app.include_router(enrollment.router)
app.include_router(recognition.router)
app.include_router(sessions.router)
app.include_router(automation.router)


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
    }
```
**Explanation:**
- **Automatic, at the right moment:** ending a session is the moment absences become final, so
  that is when the rule runs, for exactly the students who were just marked absent. Marsad runs its
  state machine at Finalize in the same way.
- **Manual trigger:** `POST /automation/run` checks everyone. Use it after changing
  `ABSENCE_WARNING_THRESHOLD`, or after correcting records on an ended session.
- **`GET /notifications`** shows the log, including failures and their reasons. That is the
  page you check when someone says "I never got the email".

**Run / Test:** set everyone back (`UPDATE students SET warning_sent_at = NULL;` in psql), keep
aiosmtpd running, start a session on the **Sessions** page and end it.
```bash
curl -X POST http://localhost:8010/automation/run
curl http://localhost:8010/notifications
```
**✅ You should now see:**
- ending a session returns `"warnings": [...]` for any absent student who reached 3;
- `/automation/run` returns `{"threshold": 3, "warnings": [...]}`;
- `/notifications` lists every attempt with `sent` or `failed`.

**⚠️ Common mistakes:**
- Running the rule *inside* the transaction that writes the absences: the email would go out even
  if that transaction later failed. Ours runs after `end_session` has committed.

---

### Step 34: The notifications page
**Goal:** a page with a **Run the absence rule now** button and the notification log.
**File:** `attendance-demo/frontend/src/pages/NotificationsPage.jsx` (create), `attendance-demo/frontend/src/App.jsx` (edit)
**Code:**
```jsx
// attendance-demo/frontend/src/pages/NotificationsPage.jsx
import { useCallback, useEffect, useState } from 'react';

import { getJson, sendJson } from '../api.js';

export default function NotificationsPage() {
  const [log, setLog] = useState([]);
  const [lastRun, setLastRun] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try {
      setLog(await getJson('/notifications'));
      setError('');
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function runNow() {
    setBusy(true);
    try {
      setLastRun(await sendJson('/automation/run', 'POST'));
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h1>Absence warnings</h1>
      <div className="row">
        <button onClick={runNow} disabled={busy}>{busy ? 'Checking…' : 'Run the absence rule now'}</button>
        {lastRun && (
          <span className="muted">
            Threshold {lastRun.threshold}: {lastRun.warnings.length} new warning(s)
          </span>
        )}
      </div>
      {error && <p className="error">{error}</p>}
      <table>
        <thead>
          <tr>
            <th>When</th>
            <th>Student</th>
            <th>To</th>
            <th>Status</th>
            <th>Reason if failed</th>
          </tr>
        </thead>
        <tbody>
          {log.map((entry) => (
            <tr key={entry.id}>
              <td>{new Date(entry.created_at).toLocaleString()}</td>
              <td>{entry.name}</td>
              <td>{entry.recipient ?? '—'}</td>
              <td className={entry.status === 'sent' ? 'ok' : entry.status === 'failed' ? 'error' : 'warn'}>{entry.status}</td>
              <td>{entry.error ?? ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
```
```jsx
// attendance-demo/frontend/src/App.jsx
import { NavLink, Route, Routes } from 'react-router';

import EnrollPage from './pages/EnrollPage.jsx';
import LivePage from './pages/LivePage.jsx';
import NotificationsPage from './pages/NotificationsPage.jsx';
import SessionDetailPage from './pages/SessionDetailPage.jsx';
import SessionsPage from './pages/SessionsPage.jsx';
import StudentsPage from './pages/StudentsPage.jsx';

export default function App() {
  return (
    <>
      <header>
        <strong>Attendance demo</strong>
        <nav>
          <NavLink to="/" end>Students</NavLink>
          <NavLink to="/sessions">Sessions</NavLink>
          <NavLink to="/live">Live</NavLink>
          <NavLink to="/notifications">Warnings</NavLink>
        </nav>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<StudentsPage />} />
          <Route path="/enroll/:studentId" element={<EnrollPage />} />
          <Route path="/sessions" element={<SessionsPage />} />
          <Route path="/sessions/:sessionId" element={<SessionDetailPage />} />
          <Route path="/live" element={<LivePage />} />
          <Route path="/notifications" element={<NotificationsPage />} />
        </Routes>
      </main>
    </>
  );
}
```
**Explanation:**
- **The page shows failures as prominently as successes** (red `failed` with the reason). A
  silent failure is the bug Marsad's notification rules exist to prevent.
- **The manual trigger** is the same endpoint as Step 33, so what you click is what a scheduler
  calls (Step 35).

**Run / Test:** open **Warnings**, click **Run the absence rule now**.
**✅ You should now see:** "Threshold 3: N new warning(s)" and the table with each attempt; the
students page shows the **Warning sent** time for those students.
**⚠️ Common mistakes:**
- Clicking twice and expecting two emails: the second run correctly finds nobody new.

---

### Step 35: Running the rule automatically
**Goal:** run the absence rule on a timer as well, for corrections made after a session ended.
**File:** `attendance-demo/backend/app/main.py` (edit, final version)
**Code:**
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
from app.ml.model import load_models
from app.routers import automation, enrollment, recognition, sessions, students
from app.services.automation import run_absence_rules

logger = logging.getLogger("uvicorn.error")


async def run_rule_periodically(stop: asyncio.Event, interval_seconds: float) -> None:
    """Every interval, run the absence rule. Mirrors marsad/backend/app/ticker.py: one failing pass
    is logged and the next one retries; the loop itself never dies."""
    while not stop.is_set():
        try:
            results = await run_in_threadpool(run_absence_rules)
            if results:
                logger.info("absence rule: %d warning(s) processed", len(results))
        except Exception:
            logger.exception("absence rule pass failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)  # sleep, but wake up on shutdown
        except TimeoutError:
            pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load the models before the first request (Marsad: INFERENCE_WARMUP=true), so a missing or
    # broken checkpoint shows up at startup, not in the middle of somebody's enrollment.
    models = await run_in_threadpool(load_models)
    logger.info("face model %s, model_version %s", models.source, models.model_version[:16])
    stop = asyncio.Event()
    task = None
    if config.AUTOMATION_INTERVAL_MINUTES > 0:
        task = asyncio.create_task(run_rule_periodically(stop, config.AUTOMATION_INTERVAL_MINUTES * 60))
    try:
        yield
    finally:
        stop.set()  # shutting down: let the loop finish its current pass and exit
        if task is not None:
            await task


app = FastAPI(title="Attendance demo", lifespan=lifespan)

# The React app runs on another origin (port 5180), so the browser needs CORS permission.
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(students.router)
app.include_router(enrollment.router)
app.include_router(recognition.router)
app.include_router(sessions.router)
app.include_router(automation.router)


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
    }
```
**Explanation:** there are three ways to run the rule. They can be combined safely, because the
rule is **idempotent**: running it twice sends nothing new.

1. **At the event** (Step 33): when a session ends. This covers almost everything.
2. **Inside the API**, with this step: set `AUTOMATION_INTERVAL_MINUTES=15` in `.env` and
   restart. A background task runs the rule every 15 minutes, catching corrections made after a
   session ended.
   - `asyncio.wait_for(stop.wait(), timeout=...)` sleeps, but wakes up at once when the server
     shuts down, so Ctrl+C never hangs.
   - Marsad's ticker (`marsad/backend/app/ticker.py`) works exactly like this, which is also why
     Marsad must run a **single** uvicorn worker. Two workers would run two tickers.
3. **Outside the API**, with the operating system's scheduler calling the manual endpoint:
   ```bash
   # macOS / Linux: crontab -e, then add this line (every 15 minutes)
   */15 * * * * curl -s -X POST http://localhost:8010/automation/run > /dev/null

   # Windows (cmd or PowerShell): a scheduled task every 15 minutes
   schtasks /Create /SC MINUTE /MO 15 /TN "AttendanceDemoAbsenceRule" /TR "curl.exe -s -X POST http://localhost:8010/automation/run"
   ```
   Remove it with `crontab -e` or `schtasks /Delete /TN "AttendanceDemoAbsenceRule" /F`.

**Run / Test:** set `AUTOMATION_INTERVAL_MINUTES=1` in `.env`, restart uvicorn, mark a student
absent on an *ended* session (Session details → **Absent**) until they reach the threshold, and
wait a minute.
**✅ You should now see:** in the uvicorn log, `absence rule: 1 warning(s) processed`; the email
in aiosmtpd; a new row on the **Warnings** page. Set the interval back to `0` (or 15) afterwards.
**⚠️ Common mistakes:**
- Running uvicorn with `--workers 2` and the timer on: two loops would race. Thanks to
  `FOR UPDATE SKIP LOCKED` nobody gets two emails, but keep one worker anyway, as Marsad does.

---

# Part 9. Understanding and practice

## ML deep dive

### Why we normalise embeddings
The network outputs 512 numbers whose overall **length** depends on things that have nothing to
do with identity: contrast, blur, how sure the network is. The **direction** is what encodes who
it is. Dividing by the length (`normalize(p=2)`) puts every face on the surface of a 512-dimensional
sphere of radius 1. Then:
- **cosine similarity = dot product**: `cos(a, b) = a·b / (|a||b|) = a·b` when `|a| = |b| = 1`;
- **cosine and L2 distance agree**: `|a − b|² = |a|² + |b|² − 2a·b = 2 − 2cos(a, b)`. Ranking by
  either gives the same order, so "cosine vs L2" stops being a choice. pgvector's `<=>` (cosine)
  and `<->` (L2) would rank the same students first.
- **thresholds become comparable** across faces and photos: 0.47 means the same thing for every
  pair.

### The cosine-similarity math, with small numbers
Real vectors have 512 numbers; three are enough to see the idea:
```
a = (0.6, 0.8, 0.0)        |a| = sqrt(0.36 + 0.64 + 0) = 1.0
b = (0.8, 0.6, 0.0)        |b| = 1.0
c = (0.0, 0.0, 1.0)        |c| = 1.0

cos(a, b) = 0.6*0.8 + 0.8*0.6 + 0*0 = 0.96   -> nearly the same direction: same person
cos(a, c) = 0.6*0   + 0.8*0   + 0*1 = 0.00   -> perpendicular: unrelated
pgvector: a <=> b = 1 - 0.96 = 0.04 (distance), a <=> c = 1.00
```
Real faces of one person land around 0.6–0.85 with VGGFace2; different people mostly −0.1–0.3.
The thresholds live in the overlap between those two clouds.

### How the threshold was chosen (FAR / FRR)
Every threshold trades two errors:
- **FAR (false accept rate):** how often two *different* people score above it, so a stranger is
  taken for a student;
- **FRR (false reject rate):** how often two photos of the *same* person score below it, so a
  student goes unrecognised. TAR = 1 − FRR.

Raise the threshold and FAR falls while FRR rises. Marsad measured stock VGGFace2 on aligned LFW
(`marsad/docs/ml.md`) and picked two **operating points**:

| Setting | Value | Measured at | Meaning |
|---|---|---|---|
| `MATCH_ACCEPT` | 0.47 | FAR = **0.1%** (TAR 93.4%) | strangers are accepted 1 time in 1,000 comparisons |
| `MATCH_REVIEW` | 0.39 | FAR = **1%** (TAR 94.5%) | below it, even a suggestion would mislead too often |

The fine-tuned ArcFace checkpoint reached only 53.3% TAR at FAR 0.1% (at 0.548), which is why
Marsad uses the stock weights.

**Why the classroom needs more (the auto-mark level).** FAR is *per comparison*. One unknown face
is compared with every photo of every student: 40 students × 3 photos = 120 comparisons. The
chance that at least one crosses a 0.1% threshold is about `1 − 0.999¹²⁰ ≈ 11%`. Marsad measured
13% on its held-out set, and about one wrong mark in every two sessions. A picture on the wall
repeats the same comparison on every frame, so K-of-T cannot save you there. Requiring 0.70 to
mark automatically brought wrong marks down to about 1 per 100 sessions, while 95% of genuine
faces were still marked automatically (`marsad/docs/ml.md`).

### How the twins margin works, with numbers
Take Sara's three enrollment photos and a face in front of the camera. The best photo score per
student: **Sara 0.66**, **Maya 0.60** (Maya is Sara's twin, confirmed at enrollment).
1. **`decide`**: 0.66 ≥ 0.47, and the lead is 0.66 − 0.60 = 0.06 ≥ 0.05 (`MATCH_MARGIN`), so the
   result is **accept** Sara.
2. **Twin rule**: Sara and Maya are a confirmed pair, and 0.06 < 0.10 (`TWIN_REVIEW_MARGIN`), so
   it becomes **review** ("confirmed twins, too close to tell apart"). The overlay shows
   `Sara Nassar? 0.66 (twin: Maya)`.
3. If they were *not* confirmed twins, step 2 changes nothing. **Two-photo agreement** then looks
   at Sara's two best photos for this face, 0.66 and 0.41: mean 0.535 ≥ 0.47, so it stays accept.
4. **Auto-mark level**: 0.66 < 0.70, so it becomes **review** anyway. The camera would need a
   clearer view (≥ 0.70) to count it.

Change one number to see the rules separate:
- Sara 0.74, Maya 0.60: the lead of 0.14 ≥ 0.10 is an accept even for twins, and 0.74 ≥ 0.70
  counts towards K-of-T.
- Sara 0.52, Maya 0.50: a lead of 0.02 is already a review at step 1 (the margin rule), twins or not.

### Seeing when pgvector's HNSW index is used
```sql
-- Plain nearest-neighbour search: ORDER BY distance LIMIT k can use the HNSW index.
EXPLAIN SELECT id FROM face_embeddings ORDER BY embedding <=> (SELECT embedding FROM face_embeddings LIMIT 1) LIMIT 5;
-- Best photo PER STUDENT: the GROUP BY needs every row, so it is a sequential scan.
EXPLAIN SELECT student_id, MIN(embedding <=> (SELECT embedding FROM face_embeddings LIMIT 1))
FROM face_embeddings GROUP BY student_id;
```
With only a few rows PostgreSQL prefers a sequential scan even for the first query, because it is
cheaper. Insert a few thousand random vectors to see `Index Scan using ix_face_embeddings_embedding_hnsw`.
HNSW is *approximate*: very fast, but it can miss the true nearest neighbour. For a classroom
roster, exact search is both fast and correct, which is why Marsad (and this demo) use it.

### Tensor shapes, end to end
```
JPEG bytes ──decode──► PIL RGB image (H, W, 3), 0..255
          ──MTCNN.detect──► boxes (N, 4) float, probabilities (N,)
          ──keeps_face──► K kept faces
          ──MTCNN.extract──► crops (K, 3, 160, 160) float, 0..255
          ──normalise──► (K, 3, 160, 160), -1..1
          ──InceptionResnetV1──► (K, 512)
          ──L2 normalise──► (K, 512), every row length 1
          ──numpy──► K arrays of shape (512,), float32 ──► pgvector vector(512)
```

## Practice exercises

1. **Combine photos differently.** Marsad supports `MATCH_COMBINE = max | mean | centroid`. Add a
   `MATCH_COMBINE` setting and change `top_candidates`:
   - `AVG(e.embedding <=> %(face)s)` for `mean`;
   - `AVG(e.embedding) <=> %(face)s` for `centroid` (pgvector can average vectors).

   Compare the scores on the live page.
2. **Find your own threshold.** Enroll 5 people with 5 photos each.
   - Write a script that computes every *same-person* pair score and every *different-person* pair
     score, and plot the two histograms.
   - Find the threshold where only 1% of different-person pairs are above it (your FAR = 1% point).
   - Is it near 0.39?
3. **Tune and observe.** Set `MATCH_AUTO_MARK_LEVEL=` (empty, which is off) and hold a printed
   photo of an enrolled student in front of the camera, then try again at 0.70. Write down how
   many frames it takes to be marked each time.
4. **Add the "possible match" tier.** At enrollment, a match between `MATCH_REVIEW` and
   `DUPLICATE_LIKELY_SIMILARITY` should need a confirmation without a reason (Marsad's tier 3).
5. **Catch the identical file early.** Add a `face_photo_hashes(student_id, sha256)` table with a
   unique index on `sha256`, store `hashlib.sha256(photo).hexdigest()` at enrollment, and refuse
   a known hash before running the model at all.
6. **One face, one student per frame.** If two faces in one frame both pick Sara, keep only the
   higher score for Sara and send the other face to its runner-up or to review. (Hint: sort all
   (face, student, score) triples by score and assign greedily.)
7. **Separate End from Finalize**, as in Marsad: `ended` stops the camera, and only a new
   `POST /sessions/{id}/finalize` writes absences and runs the rule.
8. **Email the instructor too**, with an `INSTRUCTOR_EMAIL` setting: one extra `notifications_log`
   row per warning.
9. **Retry failed emails**: a `POST /notifications/{id}/retry` that resends a `failed` row.
10. **Try the fine-tuned checkpoint.** Set `FACE_CHECKPOINT_PATH`, restart, and look at the
    students page: every student now shows "from another model: re-enroll", because the
    `model_version` changed. Re-enroll two people and compare their scores with the stock model's.
11. **Push instead of poll.** Replace the 3-second polling of the session page with a second
    WebSocket that the server notifies when a student is marked (Marsad's `/ws/events`).
12. **Move inference out of the API process** with `concurrent.futures.ProcessPoolExecutor`
    (`mp_context=multiprocessing.get_context("spawn")`), loading the models in the worker's
    initializer, as `marsad/backend/app/core/inference/pool.py` does.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| "Camera permission was refused" / no prompt | The browser remembers the earlier answer. Click the camera icon in the address bar → Allow, then reload. Only `http://localhost` or HTTPS may use the camera; `http://192.168.x.x` may not. |
| The camera is busy | Another app (Teams, Zoom, Marsad in another tab) holds it. Close it. |
| `blocked by CORS policy` in the browser console | `CORS_ORIGINS` must equal the page's origin exactly: `http://localhost:5180`. `127.0.0.1` is a different origin. Restart uvicorn after editing `.env`. |
| The WebSocket closes at once (code 1008) | The same Origin check, on the socket. Fix `CORS_ORIGINS`. |
| `could not open extension control file ... vector.control` | pgvector is not installed for *this* PostgreSQL (Step 2). |
| `vector type not found in the database` | `CREATE EXTENSION vector` never ran in the database named in `DATABASE_URL` (Step 3). |
| CUDA vs CPU | This demo installs CPU-only torch, so `torch.cuda.is_available()` is `False`, which is expected. Marsad runs on CPU as well. A GPU needs the CUDA wheels and `device="cuda"` in Step 8, and you would have to move tensors to the GPU too. It is not worth it for one classroom. |
| Slow frames (under 1 per second) | Use `useCamera({ width: 640, height: 480 })` on the live page; raise `MTCNN_MIN_FACE_SIZE` to 60; set `TORCH_THREADS` to your number of physical cores; close other heavy apps. The 400 ms pause in `ws.js` is a floor you can lower. |
| Everyone is orange (`Name?`) | Scores are between the review and accept thresholds, or below the 0.70 auto-mark level. Re-enroll with webcam captures in the room you test in. Do not lower the thresholds without measuring (exercise 2). |
| Everyone is red `Unknown` | Nobody is enrolled with the **current** model (students page: "from another model"), or the faces are too small. |
| `facenet-pytorch` install tries to install torch 2.2 | You forgot `--no-deps` (Step 4). |
| The VGGFace2 download fails | Download the file by hand (Step 8, common mistakes) into `~/.cache/torch/checkpoints/`. |
| `psycopg` cannot find libpq | You installed `psycopg` without `[binary]`. Use `pip install "psycopg[binary]==3.2.10"`. |
| No email arrives | Look at the **Warnings** page: the reason is there. Locally, is aiosmtpd running? With Gmail, is it an app password, with STARTTLS on port 587? |

## What I could not find in Marsad or had to choose

- **Per-student thresholds** do not exist in Marsad. Look-alikes are handled by the margin rule, the
  confirmed-twins rule, two-photo agreement and enrollment's duplicate tiers. The demo implements
  those, not per-student thresholds.
- **YOLO is not part of attendance.** Marsad detects faces with MTCNN only; YOLO11n (not YOLOv8) is
  used in proctoring for people and phones.
- **The ArcFace fine-tune is not the model in use.** The checkpoint exists and can be loaded, but
  Marsad runs stock VGGFace2 (decision D-ML-7). The demo does the same and keeps the fine-tune as
  an option.
- **There is no landmark alignment in Marsad's default path.** The five-point warp in
  `infrastructure/imaging/five_point_warp.py` is an experiment that is switched off.
- **Email in Marsad** also goes to the instructor and over WhatsApp, per course and semester, with a
  drop prompt at the drop threshold. The demo keeps one global threshold and the student's email.
- **Chosen by me, not taken from Marsad:**
  - the demo ports (8010, 5180);
  - `SERIAL` ids;
  - merging End with Finalize;
  - polling instead of `/ws/events`;
  - the session id as a WebSocket query parameter (Marsad binds with a second message after
    sign-in);
  - `smtplib` instead of `aiosmtplib`;
  - the pinned versions of `psycopg` (3.2.10), `python-dotenv` (1.1.1) and `aiosmtpd` (1.4.6),
    and the pgvector build tag v0.8.1. Every other pin is Marsad's.
- **What was verified before handing this over:**
  - all 31 Python code blocks compile;
  - all 20 JavaScript/JSX blocks parse (esbuild);
  - the pure-logic checks of Steps 18, 24 and 27 were run and print exactly the outputs shown.
  - The full project was **not** run end to end here, because you asked to build it yourself.
  - The steps follow Marsad's code, which is tested. If a step fails for you, the **Run / Test**
    of the step before it tells you where to look.
