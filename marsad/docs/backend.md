# Marsad backend

The Marsad API lives in `marsad/backend/`.
- **Stack:** Python 3.13, FastAPI, async SQLAlchemy 2 (asyncpg), Alembic, PostgreSQL 17 with
  pgvector, and pydantic-settings.
- **Inference:** face recognition and proctoring run in a separate process pool, through the
  `mrsad_ml` package ([ml.md](ml.md)).

![Backend architecture](design/04-backend-architecture.svg)

## 1. Run it locally

The database comes from `marsad/docker-compose.yml`: pgvector on port **5434**, plus the
`mrsad_test` database. `start.sh` at the repo root starts everything (see the root README). To
run the API by hand:

```bash
cd marsad/backend
py -3.13 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pip install -r requirements-ml.txt
.venv/Scripts/python -m pip install --no-deps -r requirements-nodeps.txt   # facenet-pytorch
.venv/Scripts/python -m pip install -e ../ML
cp .env.example .env                       # then fill in the values
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m app.cli create-platform-admin --email you@example.org
.venv/Scripts/python -m uvicorn app.main:app --port 8000 --workers 1
```

- **`--no-deps` is deliberate.** facenet-pytorch pins an old torch and numpy that can't install
  on Python 3.13, and the right versions come from `requirements-ml.txt`.
- **The API refuses to start against a database that is behind its migrations.** It tells you
  to run `alembic upgrade head`.
- **Interactive docs:** <http://localhost:8000/docs>.
- **Health:** <http://localhost:8000/api/health> reports the database, the face model and the
  notification channels.

## 2. Layout

```
app/
  main.py          create_app(): middleware, error handlers, routers, lifespan (model warm-up,
                   ticker, clip worker, periodic SIS sync)
  router.py        mounts every feature under /api
  models.py        imports every model so Alembic sees the whole schema
  ticker.py        background loop: ends overdue sessions, closes exam grace windows, ends exams
  cli.py           python -m app.cli create-platform-admin
  core/            shared code; imports no feature
    config/        the only reader of the environment (Settings, grouped by topic)
    middleware/    CORS, security headers, exception handlers
    auth/          SIS RS256 and admin HS256 token checks, passwords, rate limits
    dependencies/  guards: UniversityUser, DirectorUser, TeachingUser, PlatformAdminUser
    sis_client/    the ONLY code that calls the SIS (client.py) and its interfaces (ports.py)
    database/      async engine and session, ORM base, the migrations check
    inference/     the spawn process pool that owns the models
    identity/      token to Principal, visible_sections (the one scoping query)
    reference/     tables mirrored from the SIS, and the sync
    notifications/ outbox, SMTP and Twilio channels, letter templates
    realtime/      the in-process event hub, WebSocket auth
    audit/         notifications_log, manual_override_log
  features/<name>/ __init__.py (what other features may import) and the layer folders it needs:
                   models/ dto/ validators/ repositories/ services/ controllers/ routes/
                   dependencies/ jobs/
alembic/           migrations
scripts/           check_structure.py, audit_duplicate_faces.py, diagnose_false_accept.py/.sql
tests/             pytest; fake_sis.py (a contract double); live/ (against the real mock SIS)
```

**Layer rules,** checked by `python scripts/check_structure.py`:
- **Repositories** hold the queries. They never commit.
- **Services** hold the rules and import nothing from FastAPI.
- **Controllers** are the request handlers: plain `async def`s with no decorator. Each guards
  itself with a dependency in its signature (`UniversityUser`, `TeachingUser`, `DirectorUser`,
  `PlatformAdminUser`), calls one service, maps errors to `APIError` and returns a DTO. A
  handler's name is its OpenAPI operationId, so don't rename one.
- **Routes** are the route table only: `router = APIRouter(prefix=..., tags=[...])`, then one
  `router.add_api_route(path, <controller>.<handler>, methods=[...], response_model=...)` per
  endpoint, in API order. No handler code lives there. The WebSockets follow the same split
  (`features/realtime/controllers/websocket_controller.py`, `routes/websocket_routes.py`).
- **Features import each other only through `__init__.py`,** and `core` imports no feature.

The absence state machine and the token verification are older, frozen code, and they keep
their queries inline.

## 3. Features and endpoints

| Feature | Main endpoints | Notes |
|---|---|---|
| identity | `POST /api/auth/login`, `GET /api/me`, `/api/branding`, `/api/sections` | the one-page sign-in; the logo is proxied from the SIS |
| admin | `/api/admin/auth/login`, `/api/admin/universities` (+ `/sync`), `/api/admin/accounts`, `/api/admin/account` (+ `/password`) | Platform Admin accounts only (administrators and partners alike) |
| sync | `POST /api/sync` | re-reads the SIS on demand; also runs periodically and lazily |
| scheduling | `/api/attendance/current`, `/api/dashboard/today`, `/api/adhoc-sessions` | session auto-detection in the university's timezone |
| attendance | `/api/attendance/sessions` (+ `/end`, `/finalize`, `/records/{student}`, `/suggestions/{student}`), `/api/attendance/pending-finalization` | only Finalize creates absences |
| enrollment | `/api/students`, `/api/students/{id}/face-enrollment` (+ `/verify`) | director only; duplicate and twin checks |
| proctoring | `/api/exams` (+ `/pair`, `/{exam}/camera-codes`, `/close-grace`, `/end`, `/events`, `/events/{event}/clip/stream`) | flags with evidence clips |
| absence_automation | `/api/courses/{id}/automation-config`, `/api/drop-prompts` | the §4.6 state machine; Yes drops in the SIS first |
| notifications | `/api/notifications`, `/api/notifications/channels` | the send log, the channel status |
| reporting | `/api/reports/*`, `/api/me/records` | read-only queries, never pushed |
| health | `GET /api/health` | public |
| realtime | `WS /ws/camera`, `WS /ws/events` | first message is the auth; Origin checked |

The full list, about 70 operations, is in the OpenAPI page at `/docs`.

**Public routes are exactly these four:**
- `GET /api/health`
- `POST /api/auth/login`
- `POST /api/admin/auth/login`
- `POST /api/exams/pair`

`tests/test_security.py` fails if a new one appears.

## 4. Sign-in, roles and scope

- **University users:** `POST /api/auth/login` passes the password once, server to server, to
  the SIS. The SIS's RS256 token is verified with the SIS public key: the signature, `iss`,
  `aud=mrsad`, `exp` and `sub`. The password is never stored or logged.
- **Platform Admin:** a bcrypt check against `platform_admins`, and an HS256 token with
  `aud=mrsad-platform-admin`. **Each guard accepts only its own token type.**
- **Platform accounts: administrators and partners (2026-11-28).** `platform_admins` holds every
  local account. `kind` is `administrator` (made with `python -m app.cli create-platform-admin`)
  or `partner` (added by another account in Settings, `added_by_id` records who). **Both kinds
  have exactly the same access**, and neither ever reaches university data.
  - `GET /api/admin/accounts` lists every account (no password material); `POST` adds a partner
    (name, email, a first password of at least 12 characters, hashed off the event loop).
  - `GET`/`PATCH /api/admin/account` read and change **your own** name and email;
    `POST /api/admin/account/password` changes your own password. **There is no route that
    changes or removes another account**, for any kind; `tests/test_api_admin_accounts.py`
    checks that `PATCH`, `PUT` and `DELETE` on another account's id answer 404/405.
  - Changing your email or password needs your current password, checked through the admin
    failure limiter (per account, counted on arrival). A wrong one is 403 `wrong_password`.
  - **A password change ends every older session.** It sets `password_changed_at` (whole seconds,
    from the app clock), the guard refuses a token issued before it (401 `session_ended`), and the
    response is a fresh token for the tab that made the change. Admin tokens now take their issue
    time from the app clock too, so both sides of that comparison use one clock.
  - A partner's email may not be another account's (409 `email_taken`) or a synced student's or
    instructor's (409 `email_of_university_user`): the sign-in form tries platform accounts first,
    so such an account would lock that person out. **Known limit:** only emails Marsad has synced
    can be checked; a director's email, or an SIS login name that differs from the person's
    synced email, cannot be.
  - Removing an account is not offered anywhere (it was not part of the request); today it needs
    the database.
- **Rate limits:** failures are counted per identifier and per client, on arrival, before the
  check. A wrong password always gets the same 401, after at least one second.
- **Role and university come from the verified token,** never from stored data.
  `visible_sections()` is the single scoping query:
  - a director sees the whole university;
  - an instructor sees their assigned sections;
  - a student sees the sections they are enrolled in.
- **An unknown user triggers one lazy sync** from the SIS. A university that is not onboarded
  gets 403 `university_not_onboarded`.

## 5. Runtime pieces

- **One uvicorn worker, always.** Several things live in this process:
  - the event hub, live sessions, K-of-T counters and the ticker;
  - the branding cache, login limiters and the inference pool.

  A second worker would miss events and run the ticker twice.
- **Inference pool:** worker processes started with spawn, which load MTCNN, InceptionResnetV1
  and YOLO once. They turn bytes into vectors and boxes, and every decision stays in the API
  process.
- **Ticker** (`app/ticker.py`):
  - ends sessions at their scheduled end, but never finalizes them;
  - closes exam grace windows;
  - ends exams.
- **Notifications:** the log row is written inside the business transaction, and delivery
  happens after the commit. A mail server being down never rolls back an absence. Each attempt
  ends `sent` or `failed` with the reason.
- **Evidence clips:** exam frames wait in an in-memory ring buffer. Only a flagged moment is
  encoded (ffmpeg, H.264) and written under `CLIP_STORAGE_DIR`. Clips are streamed only to the
  flagged student's instructor and to directors, and every access is logged. A scheduled purge
  (`CLIP_PURGE_INTERVAL_SECONDS`) deletes clips past their retention.
- **Clock:** nothing reads the wall clock directly. `app.state.clock` is the single source of
  "now", which keeps the scheduling code testable.

## 6. Database

- **ORM only.** Every schema change is an Alembic migration.
- **Enums** are stored as VARCHAR with a CHECK constraint.
- **Timestamps** are UTC `timestamptz`. Timetable times are local `time` in the university's
  IANA timezone.
- **Face vectors** are `vector(512)`, searched with `cosine_distance` and always filtered by
  `model_version`.
- **Human-in-the-loop rules are CHECK constraints.** An AI attendance row must carry a
  confidence. A reviewed proctoring event must carry `reviewed_by`.

![Marsad ERD](design/02-erd-mrsad.svg)

The schema as SQL is [design/schema.sql](design/schema.sql). It is reference only; the
migrations remain the source of truth.

## 7. Configuration

Every setting is read by `app/core/config/` from `backend/.env`. `backend/.env.example`
documents each variable with its default.

| Group | Variables |
|---|---|
| Core | `ENVIRONMENT`, `DATABASE_URL`, `CORS_ORIGINS` (exact origins only) |
| SIS | `SIS_BASE_URL`, `SIS_SERVICE_KEY` (= the SIS's `SERVICE_KEY`), `SIS_JWT_ISSUER`, `SIS_JWT_AUDIENCE`, `SIS_SYNC_INTERVAL_MINUTES`, … |
| Admin and login | `ADMIN_JWT_SECRET` (at least 32 characters), `ADMIN_JWT_TTL_SECONDS`, `LOGIN_MAX_FAILURES_PER_*`, `LOGIN_WINDOW_SECONDS`, `BCRYPT_ROUNDS` |
| Recognition | `FACE_CHECKPOINT_SOURCE`, `MATCH_*`, `CONFIRM_*`, `ENROLL_*`, `DUPLICATE_*`, `TWIN_REVIEW_MARGIN`, `MTCNN_*`, `INFERENCE_*` (see [ml.md](ml.md)) |
| Proctoring | `YOLO_*`, `PROCTOR_*_SECONDS`, `CAMERA_CODE_MINUTES`, `CAMERA_PAIR_*` |
| Clips | `CLIP_ENABLED`, `CLIP_STORAGE_DIR`, `CLIP_*_ROLL_SECONDS`, `CLIP_RETENTION_*_DAYS`, … |
| Notifications | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS`; `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM` |

**Notification credentials are optional.** If one is missing, the API starts, logs which
channel is not configured, and records every attempt on that channel as `failed`.

## 8. Tests and checks

```bash
.venv/Scripts/python -m pytest                       # needs the mrsad_test database; tests/live only if the SIS runs
.venv/Scripts/python -m pytest --ignore=tests/live   # without the SIS
.venv/Scripts/python -m ruff check . && .venv/Scripts/python -m ruff format --check .
.venv/Scripts/python -m mypy                         # strict
.venv/Scripts/python -m alembic check                # models and migrations agree
.venv/Scripts/python scripts/check_structure.py      # layers and boundaries
```

- **The suite wipes `mrsad_test` before each test.** Never run two pytest sessions at once.
- **Setup refuses any database whose name doesn't end in `_test`.**
- **`tests/test_ml_characterization.py` pins every decision boundary.** A failure there means
  behaviour changed; don't update the test to make it pass.

## 9. Logging and security

- **No personal data in logs.** A log line never holds a token, password, email, phone number,
  name or student number. Who an event concerned lives in the audit tables.
- **Security headers** are on every response.
- **WebSockets** check `Origin` against `CORS_ORIGINS` before accepting. They take the token in
  their first message, never in the URL.
- **CPU-heavy work,** such as bcrypt, never runs on the event loop.
