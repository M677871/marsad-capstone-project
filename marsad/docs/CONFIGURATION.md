# Configuration

Every setting Mrsad reads, where it is read, and whether you must set it. Values are never shown
here: the `.env.example` files hold placeholders and the long explanations, and the real `.env`
files are git-ignored.

## Where settings come from

| File (git-ignored) | Template (committed) | Read by |
|---|---|---|
| `marsad/backend/.env` | `marsad/backend/.env.example` | the API, through `app/core/config/` |
| `marsad/backend/.env.test` | `marsad/backend/.env.test.example` | the test suite (`tests/conftest.py`), never the API |
| `marsad/.env` | `marsad/.env.example` | Docker Compose (`marsad/docker-compose.yml`) |
| `marsad/frontend/.env` (optional) | `marsad/frontend/.env.example` | Vite, at build time, through `src/config/env.js` |

**The backend reads its environment in one place.** `app/core/config/` defines `Settings`,
built from one typed group per concern, and `get_settings()` returns the one cached instance.
Every other module receives settings from there; nothing else calls `os.environ`. There are two
documented exceptions that run outside the API:
- `alembic/env.py` reads `DATABASE_URL` with its own small settings class, because migrations
  run without the API's other required settings;
- `scripts/audit_duplicate_faces.py`, an offline audit, reads `DATABASE_URL` and the `MATCH_*`
  and `DUPLICATE_*` thresholds itself.

**A missing required setting stops the API at startup** with a `ConfigurationError` that names
the variables and never shows a value. Secrets are `SecretStr`: they do not appear in a repr,
a log line or an error message.

## Backend settings, by group

Columns:
- **Group** is the module in `app/core/config/` that defines the setting.
- **Required** means the API will not start without it. Every other setting has a working
  default.
- **Secret** settings must be at least 32 characters where marked, and are compared by hash in
  every check, never printed.
- **Takes effect in** names the code that uses the value. `main.py` is the composition root: it
  hands a value to the service it builds (the SIS client, the database, the inference pool, the
  ticker).

### `runtime.py`

| Variable | Required | Secret | Takes effect in | Purpose |
|---|---|---|---|---|
| `ENVIRONMENT` | | | `main.py` | `production` stops serving the interactive docs (`/docs`, `/redoc`) and the OpenAPI schema |
| `TICKER_INTERVAL_SECONDS` | | | `main.py` → `app/ticker.py` | How often the background ticker runs; 0 turns it off |

### `database.py`

| Variable | Required | Secret | Takes effect in | Purpose |
|---|---|---|---|---|
| `DATABASE_URL` | yes | contains a password | `main.py` → `core/database/`, `cli.py` | PostgreSQL with pgvector, asyncpg driver |
| `DATABASE_ECHO` | | | `main.py` → `core/database/` | Log every SQL statement (development only) |

### `sis.py`: the mock SIS

| Variable | Required | Secret | Takes effect in | Purpose |
|---|---|---|---|---|
| `SIS_BASE_URL` | | | `main.py` → `core/sis_client/` | The SIS API's base URL |
| `SIS_SERVICE_KEY` | yes | yes (≥ 32) | `main.py` → `core/sis_client/` | Must equal the SIS's `SERVICE_KEY` |
| `SIS_JWT_ISSUER` | | | `core/dependencies/`, `core/realtime/` | The `iss` a SIS token must carry |
| `SIS_JWT_AUDIENCE` | | | `core/dependencies/`, `core/realtime/` | The `aud` a SIS token must carry |
| `SIS_TIMEOUT_SECONDS` | | | `main.py` → `core/sis_client/` | Timeout of one SIS request |
| `SIS_MAX_CONCURRENT_REQUESTS` | | | `main.py` → `core/sis_client/` | Cap on simultaneous SIS requests |
| `SIS_PUBLIC_KEY_TTL_SECONDS` | | | `main.py` → `core/sis_client/` | How long the SIS public key is cached |
| `SIS_PUBLIC_KEY_REFETCH_MIN_SECONDS` | | | `main.py` → `core/sis_client/` | Minimum gap between key refetches after an unknown signature |
| `SIS_SYNC_INTERVAL_MINUTES` | | | `main.py` → `core/reference/services/periodic_sync.py` | Periodic re-sync of every university; 0 turns it off |
| `SIS_LAZY_SYNC_MIN_INTERVAL_SECONDS` | | | `main.py` → `core/reference/services/sync.py` | Minimum gap between on-login syncs |
| `BRANDING_CACHE_SECONDS` | | | `main.py` → `features/identity/` | How long the university's name and logo are cached |

### `auth.py`: the Platform Admin and room-camera pairing

| Variable | Required | Secret | Takes effect in | Purpose |
|---|---|---|---|---|
| `ADMIN_JWT_SECRET` | yes | yes (≥ 32) | `core/dependencies/`, `features/admin/` | Signs the Platform Admin's session tokens |
| `ADMIN_JWT_TTL_SECONDS` | | | `features/admin/` | Lifetime of an admin session token |
| `ADMIN_LOGIN_MAX_FAILURES` | | | `main.py` → `features/admin/` | Failed admin sign-ins allowed per window |
| `ADMIN_LOGIN_WINDOW_SECONDS` | | | `main.py`, `features/admin/` | That window |
| `LOGIN_MAX_FAILURES_PER_IDENTIFIER` | | | `main.py` → `features/identity/` | The one-page login (2026-11-07): attempts per identifier (email) per window before 429 (5) |
| `LOGIN_MAX_FAILURES_PER_CLIENT` | | | `main.py` → `features/identity/` | Attempts per client address per window before 429 (30); a success gives its attempt back |
| `LOGIN_WINDOW_SECONDS` | | | `main.py` → `features/identity/` | That window (900) |
| `LOGIN_FAILURE_MIN_SECONDS` | | | `features/identity/` | The least time a failed login takes, so no failure can be told apart by timing (1.0) |
| `BCRYPT_ROUNDS` | | | `main.py`, `cli.py` | Cost of the admin password hash |
| `CAMERA_PAIR_MAX_FAILURES` | | | `main.py` → `features/proctoring/` | Failed room-camera pairing attempts allowed per client and window |
| `CAMERA_PAIR_WINDOW_SECONDS` | | | `main.py`, `features/proctoring/` | That window |

### `cors.py`

| Variable | Required | Secret | Takes effect in | Purpose |
|---|---|---|---|---|
| `CORS_ORIGINS` | | | `core/middleware/cors.py`, `core/realtime/` | Comma-separated browser origins allowed to call the API and open its sockets |

### `recognition.py`: face recognition and enrollment

| Variable | Required | Secret | Takes effect in | Purpose |
|---|---|---|---|---|
| `FACE_CHECKPOINT_PATH` | | | `main.py` → `core/inference/` | The fine-tuned checkpoint, only when the source is `finetuned` |
| `FACE_CHECKPOINT_SOURCE` | | | `main.py` → `core/inference/` | `vggface2` (decided, D-ML-7) or `finetuned`. Changing it invalidates every stored embedding |
| `INFERENCE_WORKERS` | | | `main.py` → `core/inference/` | Processes in the inference pool |
| `INFERENCE_TORCH_THREADS` | | | `main.py` → `core/inference/` | Torch threads per worker |
| `INFERENCE_TIMEOUT_SECONDS` | | | `main.py` → `core/inference/` | Timeout of one inference call |
| `INFERENCE_WARMUP` | | | `main.py` → `core/inference/` | Load the models at startup |
| `INFERENCE_MULTI_FACE_CHANNELS_LAST` | | | `main.py` → `core/inference/` | Several faces of one frame reach the embedder channels-last: faster, the same decisions (on) |
| `MTCNN_MARGIN`, `MTCNN_MIN_FACE_SIZE`, `MTCNN_MIN_PROBABILITY` | | | `main.py` → `core/inference/` | Face detection and alignment |
| `MATCH_ACCEPT`, `MATCH_REVIEW`, `MATCH_MARGIN` | | | `features/attendance/`, `features/enrollment/`, `features/proctoring/` | The calibrated match thresholds (docs/ML_EVALUATION.md) |
| `MATCH_COMBINE` | | | the same three features | How a student's photos become one score: `max`, `mean` or `centroid` |
| `MATCH_TWO_PHOTO_AGREEMENT` | | | the same three features | The decided student's two best photos must also clear the thresholds (on; docs/ML_PIPELINE.md Part 2) |
| `MATCH_AUTO_MARK_LEVEL` | | | `features/attendance/`, `features/proctoring/` | An accept scoring below this is a suggestion, never a mark; exam arrivals need it too (empty = off; recommended 0.75; docs/ML_PIPELINE.md Part 3) |
| `SUGGESTION_DISMISS_FOR_SESSION` | | | `features/attendance/` | "Dismiss" on a camera suggestion holds for the rest of the session (on) |
| `CONFIRM_K`, `CONFIRM_WINDOW_SECONDS` | | | `features/attendance/` | Confirmations needed, and the window, before a student is marked present |
| `TWIN_REVIEW_MARGIN` | | | `features/attendance/`, `features/enrollment/` | Confirmed twins this close are shown to the instructor, not marked |
| `DUPLICATE_SAME_IMAGE_SIMILARITY`, `DUPLICATE_LIKELY_SIMILARITY`, `DUPLICATE_POSSIBLE_SIMILARITY` | | | `features/enrollment/` | The three duplicate-face tiers |
| `ENROLL_MIN_PHOTOS`, `ENROLL_MAX_PHOTOS`, `ENROLL_CONSISTENCY`, `ENROLL_MAX_PHOTO_BYTES` | | | `features/enrollment/` | What an enrollment needs |
| `ENROLL_QUALITY_GATE` | | | `main.py` → the inference pool | Refuse unusable photos with a reason (off by default) |

Since 2026-11-01 (ML_ARCHITECTURE.md §7), `MATCH_ACCEPT`, `MATCH_REVIEW` and `MATCH_MARGIN` become
one `Thresholds` in a single place, `core/inference/matching_thresholds.py` (`thresholds_from`),
which live attendance, exam arrivals and the enrollment check call. The rows above still name the
features that use them.

### `notifications.py`: email and WhatsApp

Both channels are off until configured. A notice to an unconfigured channel is logged as
`failed`, naming what is missing; it is never reported as sent.

| Variable | Required | Secret | Takes effect in | Purpose |
|---|---|---|---|---|
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_STARTTLS`, `SMTP_TIMEOUT_SECONDS` | | | `core/notifications/` | The mail server |
| `SMTP_USERNAME` | | | `core/notifications/` | Its login |
| `SMTP_PASSWORD` | | yes | `core/notifications/` | Its password (an app password for Gmail) |
| `SMTP_FROM` | when `SMTP_HOST` is set | | `core/notifications/` | The From: address |
| `TWILIO_ACCOUNT_SID`, `TWILIO_WHATSAPP_FROM`, `TWILIO_TIMEOUT_SECONDS` | | | `core/notifications/` | The Twilio account and sender |
| `TWILIO_AUTH_TOKEN` | | yes | `core/notifications/` | Twilio's token |

### `proctoring.py`: exam proctoring

| Variable | Required | Secret | Takes effect in | Purpose |
|---|---|---|---|---|
| `YOLO_WEIGHTS`, `YOLO_IMAGE_SIZE`, `YOLO_PERSON_CONFIDENCE`, `YOLO_PHONE_CONFIDENCE` | | | `main.py` → `core/inference/` | The stock person and phone detector |
| `PROCTOR_FACE_NOT_VISIBLE_SECONDS`, `PROCTOR_MULTIPLE_PERSONS_SECONDS`, `PROCTOR_PHONE_SECONDS` | | | `features/proctoring/` (and its clips) | How long each condition must hold before an event is raised |
| `PROCTOR_COOLDOWN_SECONDS` | | | `features/proctoring/` | Quiet time for a seat and condition after its event closes |
| `CAMERA_CODE_MINUTES` | | | `features/proctoring/` | How long a room-camera pairing code stays usable |

### `clips.py`: evidence clips

| Variable | Required | Secret | Takes effect in | Purpose |
|---|---|---|---|---|
| `CLIP_ENABLED`, `CLIP_SCOPE` | | | `features/proctoring/clips/` | Record clips at all; the seat zone or the whole frame |
| `CLIP_PRE_ROLL_SECONDS`, `CLIP_POST_ROLL_SECONDS`, `CLIP_MAX_SECONDS` | | | `features/proctoring/clips/` | A clip's window and its cap |
| `CLIP_BUFFER_MARGIN_SECONDS`, `CLIP_BUFFER_MAX_MEGABYTES`, `CLIP_ZONE_MARGIN`, `CLIP_FPS` | | | `features/proctoring/clips/` | The in-memory frame buffer and the crop |
| `CLIP_STORAGE_DIR` | | | `features/proctoring/clips/` | Where the files go (git-ignored; relative to `marsad/backend`) |
| `CLIP_FFMPEG_PATH`, `CLIP_ENCODER_PRESET`, `CLIP_ENCODER_CRF`, `CLIP_ENCODE_TIMEOUT_SECONDS` | | | `features/proctoring/clips/` | The encoder |
| `CLIP_RETENTION_DISMISSED_DAYS`, `CLIP_RETENTION_KEPT_DAYS` | | | `features/proctoring/clips/` | Retention, awaiting the university's sign-off |
| `CLIP_PURGE_INTERVAL_SECONDS` | | | `main.py` → the scheduled purge | How often expired clips are purged; 0 turns it off |

### Documented, never read

`DEV_PLATFORM_ADMIN_EMAIL` and `DEV_PLATFORM_ADMIN_PASSWORD` may sit in a developer's `.env` as
a reminder for the local run scripts. The API does not read them; the account is created with
`python -m app.cli create-platform-admin`, and its password lives only as a bcrypt hash.

## Test settings (`marsad/backend/.env.test`)

The tests build their own `Settings` from this file (`tests/conftest.py`), so no test reads the
development `.env`.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | The separate `mrsad_test` database. Every test empties it. |
| `ADMIN_JWT_SECRET` | Any test value of 32 characters or more |
| `SIS_BASE_URL`, `SIS_SERVICE_KEY` | The real mock SIS, for `tests/live/` only (skipped when unreachable) |
| `LIVE_SIS_PASSWORD` | The SIS's seed password, for `tests/live/` only |

## Docker Compose (`marsad/.env`)

| Variable | Purpose |
|---|---|
| `MRSAD_DB_USER`, `MRSAD_DB_NAME`, `MRSAD_DB_PORT` | The PostgreSQL container |
| `MRSAD_DB_PASSWORD` | Its password (required). `DATABASE_URL` in the backend's `.env` must match it. |

## Frontend (`marsad/frontend/.env`, optional)

Vite reads these at build time. `src/config/env.js` is the one module that reads
`import.meta.env`, except the SIS login handshake, which reads its own two settings in
`src/shared/auth/sisLogin.js`.

| Variable | Read in | Purpose |
|---|---|---|
| `VITE_MRSAD_API_URL` | `src/config/env.js` | The API, and the base of the WebSocket URL. The API's `CORS_ORIGINS` must include this dashboard's origin. |
| `VITE_SIS_LOGIN_URL` | `src/shared/auth/sisLogin.js` | The SIS's hosted login page |
| `VITE_AUTH_CALLBACK_URL` | `src/shared/auth/sisLogin.js` | Where the SIS sends the browser back. It must be listed exactly in the SIS's `ALLOWED_REDIRECT_URIS`. |

Since 2026-11-07 (the one-page login) nothing reads `VITE_SIS_LOGIN_URL` or
`VITE_AUTH_CALLBACK_URL`: `sisLogin.js` is in `marsad/_cleanup_trash/`.

The end-to-end suite is configured with `E2E_*` and `PW_CHANNEL` environment variables, listed
with their defaults at the top of `e2e/env.js`.

## Adding a setting

1. Add the field to the group it belongs to in `app/core/config/`, with a type, a default when
   one is safe, and `SecretStr` for anything secret. A new concern gets its own group module,
   listed in `Settings`' bases.
2. Document it in `.env.example`, with a placeholder value and a comment. Never put a real value
   there.
3. Add its row to this page.
4. Read it from the `Settings` instance you are given. Never call `os.environ`.
