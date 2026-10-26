# Mrsad API (`marsad/backend`)

Mrsad's server, built on FastAPI, SQLAlchemy 2 (async) with Alembic, and PostgreSQL with
pgvector. It:
- verifies the SIS's RS256 tokens and mirrors the SIS's academic data;
- runs face recognition and proctoring in a separate process pool;
- holds attendance, the absence automation and the exam registers;
- sends notices by email and WhatsApp;
- serves the dashboard's API and its two WebSockets (`/ws/events`, `/ws/camera`).

What it does, and why, is in [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

## Set up (once)
Python 3.13, from this folder. The full walkthrough is in the [root README](../../README.md).
```bash
py -3.13 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt          # the API, its tests and tools
.venv/Scripts/python -m pip install -r requirements-ml.txt           # torch (CPU wheels) and friends
.venv/Scripts/python -m pip install --no-deps -r requirements-nodeps.txt   # facenet-pytorch; --no-deps is deliberate
.venv/Scripts/python -m pip install -e ../ML                         # the inference package
cp .env.example .env    # DATABASE_URL, SIS_SERVICE_KEY (the SIS's SERVICE_KEY), ADMIN_JWT_SECRET
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m app.cli create-platform-admin --email you@example.org
```
- **The requirements files:**
  - `requirements.txt`: the API itself;
  - `requirements-dev.txt`: adds the tests and tools;
  - the other two: face recognition (see their comments).
- **Without the ML packages** the API still runs, and the face endpoints answer 503
  (`/api/health` says so).
- **Proctoring also needs Ultralytics (YOLO)**, which no requirements file pins yet (see
  [docs/CLEANUP_REPORT.md](../docs/CLEANUP_REPORT.md)).
- **Every setting** is described in `.env.example`.

## Run
```bash
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```
Keep it to **one worker**:
- the live camera sessions and the event hub live in this process;
- the inference pool is its own set of processes.

The startup log says whether face recognition is ready, and names any notification channel
that is not set up. `GET /api/health` reports the same.

## Test
```bash
.venv/Scripts/python -m pytest                      # the whole suite
.venv/Scripts/python -m ruff check app tests
.venv/Scripts/python -m ruff format --check app tests
.venv/Scripts/python -m mypy                        # strict, over app/
```
- **The database:** the tests run against the real `mrsad_test` database, never the development
  one. Copy `.env.test.example` to `.env.test` first.
- **One run at a time:** a fixture empties every table before each test, so never run two pytest
  sessions at once.
- **`tests/live/`** signs in to a real, freshly seeded SIS, and is skipped when none is
  reachable.
- **The end-to-end suite** drives this API through the dashboard (see the root README).

## Layout
```
app/
  main.py            the composition root: settings, shared services, routers, background tasks
  cli.py             create-platform-admin
  core/              shared by every feature; imports no feature
    auth.py          SIS and Platform Admin token verification
    sis_client.py    the ONLY module that calls the SIS
    sis_ports.py     the narrow interfaces each feature uses of it
    config.py  database.py  orm.py  enums.py  errors.py  deps.py  passwords.py  rate_limit.py
    security_headers.py  schemas.py  migrations.py
    inference.py     the process pool that owns the face and object models
    identity/        Principal, visible_sections (the one scoping query), the Platform Admin model
    reference/       the academic data mirrored from the SIS, and its sync
    notifications/   channels (SMTP, Twilio), the outbox (queue, commit_and_deliver), templates
    realtime/        the event hub and the WebSocket protocol
    audit/           notification and manual-override logs
  features/          one folder per feature: routes, service code, schemas, models, jobs
    admin/ identity/ sync/ scheduling/ attendance/ enrollment/ absence_automation/
    notifications/ proctoring/ (with clips/) reporting/ (with workspace/) health/
  router.py          mounts every feature's router
  ws.py              /ws/events and /ws/camera (the camera handler per session kind is a feature's)
  ticker.py          the background ticker, running attendance's and proctoring's jobs
  models.py          imports every model, so Alembic sees the whole schema (import `app.models`)
                     These four sit beside main.py because they import features. No old layer
                     folder and no compatibility alias is left (docs/CLEANUP_REPORT.md, "The
                     2026-10-13 pass").
alembic/             the migrations (DDL is the only raw SQL anywhere)
tests/               pytest; fake_sis.py stands in for the SIS at the HTTP boundary
```
The layout and the reasons for it are in
[docs/ARCHITECTURE_REFACTOR.md](../docs/ARCHITECTURE_REFACTOR.md).
