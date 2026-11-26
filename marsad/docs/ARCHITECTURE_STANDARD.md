# Architecture standard: feature folders with a layer per concern

*Written 2026-10-26, at the start of the layered refactor. It is the rulebook every refactor batch
follows and every new feature should follow afterwards. The refactor changes structure only: the
API (URLs, status codes, bodies, headers, OpenAPI), the database effect (every SQL statement and
every commit point), the rendered UI and the CSS are proved identical batch by batch (§9).
Progress is recorded in [PROGRESS.md](PROGRESS.md); what is built is in
[ARCHITECTURE.md](ARCHITECTURE.md).*

This standard builds on the 2026-10 refactor ([ARCHITECTURE_REFACTOR.md](ARCHITECTURE_REFACTOR.md)),
which already grouped the backend by feature, and on the 2026-10-26 frontend layout
([FRONTEND_STRUCTURE_PLAN.md](FRONTEND_STRUCTURE_PLAN.md)). What it adds: inside every feature,
each concern gets its own folder.

---

## 1. The rules that do not bend

1. **Behaviour and design stay identical.** No new feature, no redesign, no API or schema change,
   no TypeScript, no new log content.
2. **The two-system boundary** (root CLAUDE.md §1): the SIS client package is the only code that
   talks to the SIS. Nothing under `SIS/` is touched.
3. **ML is out of scope.** The backend keeps calling `mrsad_ml` through `from mrsad_ml import ...`.
   Nothing in `marsad/ML/` changes.
   *(Added 2026-11-01: that held for this refactor. The ML package was restructured afterwards,
   under its own standard: [ML_ARCHITECTURE.md](ML_ARCHITECTURE.md).)*
4. **Frozen pieces move whole, and only their import lines may change** (§7).
5. **Tests change only in import lines and patch-target strings.** A test name, an assertion, a
   count or an id never changes.
6. **Nothing is deleted.** Every file that leaves its path goes to `marsad/_cleanup_trash/<same path>`,
   with a line in its `MANIFEST.md`.

---

## 2. Backend: the project template

```
marsad/backend/
  .env                  real values; git-ignored; never printed or copied
  .env.example          every variable: name, placeholder, comment
  app/
    main.py             create_app(): builds the app-scoped services, registers middleware,
                        exception handlers and routers — in a documented order
    router.py           mounts every feature's router, in the order the OpenAPI lists them
    models.py           imports every model, so Alembic sees the whole schema (`app.models`)
    ticker.py           the background ticker: runs each feature's jobs
    cli.py              python -m app.cli create-platform-admin
    core/               shared kernel; imports no feature
      config/           all configuration (§5)
      middleware/       cross-cutting HTTP concerns (§6)
      errors/           APIError and the uniform error body
      database/         engine and session, the declarative Base, the startup schema check
      auth/             token verification (FROZEN), passwords, the failure rate limiter
      sis_client/       the only SIS integration: the client and its narrow ports
      dependencies/     Depends() providers: app-scoped services, the clock, the auth guards
      dto/              DTOs shared by several features
      enums/            the domain enumerations, one file per area
      logging/          which third-party loggers are quietened
      inference/        the face/YOLO inference process pool (bytes in, vectors out)
      identity/         who the caller is (models/, services/)
      reference/        the SIS-mirrored tables and their sync (models/, services/)
      notifications/    channels, outbox, templates (in-platform rules: CLAUDE.md)
      realtime/         the event hub and the WebSocket protocol (FROZEN auth path)
      audit/            notifications_log, manual_override_log (models/)
    features/<feature>/ §3
```

**Why the composition root sits beside `main.py`.** `router.py`, `models.py` and `ticker.py` import
every feature, and core may import none, so they cannot live in core. `main.py` stays the
application factory. `app.main:app` is still built lazily, so importing it needs no environment.

**Package `__init__` files re-export.** Every core package and every layer folder re-exports its
public names, so callers import from the package (`from app.core.database import Base`,
`from app.core.errors import APIError`). These are part of the design, not compatibility shims.
There is no `sys.modules` alias and no stub left at an old path. The exception is a module whose
*attribute* a test patches (`inference._STATE`, `migrations.database_revision`, `outbox.queue`):
such a test imports the module itself, and the code keeps reading that attribute through its
module.

---

## 3. Backend: the feature template

Every layer is a folder (a package with an `__init__.py`). A folder exists only when the feature
has code for that layer: no empty placeholders, no pass-through layers.

| Folder | Holds | Why it is a layer of its own |
|---|---|---|
| `__init__.py` | the router plus the names other features may use (models, services, types) | The one door into the feature. Another feature imports this, never the feature's files. |
| `models/` | SQLAlchemy models, one file per model or aggregate | The schema is what migrations and Alembic read. Keeping it apart keeps it free of behaviour. |
| `dto/` | Pydantic request and response models (formerly `schemas.py`), one file per resource or use case | These are the API contract. Class names never change, so OpenAPI schema names stay the same. |
| `validators/` | pure validation rules used by DTO validators: no database, no network | One rule, one place, testable alone. The 422 text comes from the same `ValueError` as before. |
| `repositories/` | every database query of the feature: ORM only, using the session they are given | Queries become reviewable in one place. SQL is compared statement by statement (§9). |
| `services/` | business logic and use cases. No FastAPI import, no query | The rules run without HTTP. Tests call them directly with the same signatures. |
| `controllers/` | the request handlers: parse the request, apply guards (in their signatures), call one service or repository, map errors to `APIError`, return a DTO. Plain `async def`s with no decorator, one module per routes module (`scheduling_controller.py`), plus the response builders and camera-stream handlers they share | The logic of an endpoint reads apart from the URL map, and a handler is an ordinary function. |
| `routes/` | the route table only: `router = APIRouter(prefix=..., tags=[...])`, then one `router.add_api_route(path, <controller>.<handler>, methods=[...], response_model=..., status_code=...)` per endpoint, in API order | Every URL, method and status code of a feature is on one screen. No handler code lives here (checked by `check_structure.py`). |
| `dependencies/` | `Depends()` providers for app-scoped objects the feature needs (registries, hubs, limiters, caches) | Wiring lives in one place. A test swaps an object on `app.state`, never in a route. |
| `exceptions/` | the feature's own error types, when it has them | Callers catch a named type, not a string. |
| `jobs/` | background work the feature owns (the ticker's jobs, workers) | The ticker and the lifespan call into it. The jobs stay with the data they change. |

**Conventions this codebase fixes:**
- **Repositories are module-level async functions taking `session` first.** That is the idiom
  used everywhere here. The tests call services directly with `session` as an argument, and a
  class wrapper would force test changes.
- **Services keep their signatures.** A query that moves out of a service is called from the
  same line with the same arguments, so the statement, its order and the transaction are
  unchanged.
- **Commit and rollback stay where they are.** A repository never commits unless the original
  code committed at that exact point.
- **Handlers keep their function names, and routes keep their paths, tags, `response_model`s and
  order.** FastAPI derives the operationId from the handler's name, so this keeps every
  operationId and the OpenAPI document identical. A routes file over about 300 lines is
  split by use case into several routers, mounted in the original order.
- **File names say what they hold:** `adhoc_session_repository.py`, `schedule_service.py`,
  `dashboard_dto.py`, `time_validators.py`, `scheduling_controller.py`, `scheduling_routes.py`.
- **Logger names are log content.** A module keeps the logger name it had. A moved module that
  used `getLogger(__name__)` pins its old dotted name.
- **Error mapping stays in controllers.** Each `except SISError → APIError` site carries its own
  message, so no global handler can reproduce them.

**Dependency direction:** routes → controllers → services → repositories → models. Controllers
and services use
`dto/` and `validators/`. Core is used by all and imports none. A feature imports another feature
only through that feature's `__init__`.

**Sub-features.** `proctoring/clips/` and `reporting/workspace/` are large and self-contained, so
each follows the same template inside its parent.

**Learned from the pilot (scheduling + dashboard, 2026-10-26):**
- **A route handler and a service function may share a name**, because the handler names are the
  operationIds and do not change (`create_adhoc_session`). Importing the function into the
  controller would make the handler call itself. So controllers call such a service through its module
  (`adhoc_session_service.create_adhoc_session(...)`).
- **A use case's commit moves with it into the service**, at the same point in its sequence of
  statements. "Commit and rollback stay where they are" is checked on the SQL trace, which records
  every COMMIT and ROLLBACK in order, test by test.
- **The `app.state` lookups several features repeat** (`get_channels`, `get_event_hub`,
  `get_inference_pool`) live in `core/dependencies/providers.py`. They are called as plain
  functions where the private helpers were, not as `Depends()` parameters, so every route's
  dependency tree and the OpenAPI document stay identical.
- **A DTO that maps a service's read model** imports that type only under `TYPE_CHECKING`. At run
  time, DTOs never import services.
- **Inside a feature, modules import their own layers directly** (`…scheduling.services`), never
  the feature's `__init__`. That leaves isort free to order the `__init__`'s imports without
  creating a cycle.
- **A layer whose modules sit at different heights of the import graph re-exports lazily**, the
  same way the feature surfaces do (`core/surface.py`). `proctoring/services/` and
  `proctoring/clips/services/` are such layers: the clip worker imports `clip_service`,
  `clip_hooks` imports the worker, and `live_proctoring_service` uses the clips. Importing every
  module in the `__init__` would close those loops. Every module under `app/` is checked to import
  first in a fresh interpreter.
- **Line endings:** the working tree is CRLF (`core.autocrlf=true`). New and edited files keep
  CRLF; git stores LF either way.

---

## 4. Design patterns, where they already earn their place

| Pattern | Where | Why |
|---|---|---|
| Repository | every feature's `repositories/` | Queries in one place per feature; SQL compared one by one |
| Service layer | every feature's `services/` | Rules without HTTP |
| DTO | `dto/` (Pydantic) | The API contract, separate from the ORM |
| Dependency injection | `Depends()` providers in `core/dependencies/` and `<feature>/dependencies/` | App-scoped objects on `app.state`; tests replace them there |
| Strategy | notification `Channel` (email, WhatsApp); clip `ClipStorage`, `FrameBuffer`, `ClipEncoder` (`proctoring/clips`) | Already present: a new channel or store is a new class, not an edit |
| Factory | `build_clip_runtime` (clips), `create_app` | Already present: one place picks implementations |
| Ports | `core/sis_client/ports.py`, `proctoring/clips/services/ports.py` | Features depend on narrow interfaces, never on the HTTP client |

**Deliberately not used:** a State pattern for the absence state machine. It is frozen, and its
rules are already pure functions (`should_warn`, `should_prompt`). Generic base repositories,
unit-of-work wrappers and service classes are also left out, because they add nothing to code
whose transactions are already explicit.

---

## 5. Configuration

- `app/core/config/` is a package:
  - one typed group per area (`database.py`, `sis.py`, `auth.py`, `cors.py`, `recognition.py`,
    `notifications.py`, `proctoring.py`, `clips.py`, `runtime.py`);
  - `settings.py`, which composes the groups into **one** `Settings` class with the same flat
    attribute names, the same field order, the same validators and the same defaults;
  - `constants.py`, which holds what is not environment-specific (`MIN_SECRET_LENGTH`,
    `BACKEND_DIR`, and the two local-development defaults: the SIS URL and the CORS origin).
- `from app.core.config import Settings, get_settings, BACKEND_DIR, MIN_SECRET_LENGTH` keeps
  working. `get_settings()` stays the one cached accessor; there is no eager module-level
  `settings`, because importing the app must not need an environment.
- Every URL and secret is read from the environment or `.env`.
  - The only literal URLs left in code are the two development defaults in `constants.py` and
    `src/config/env.js`. They are kept so a working setup never becomes a hard failure.
  - Docker Compose reads `${VAR}`. There are no Dockerfiles.
- Tests build their own `Settings(_env_file=None, …)` from `.env.test` (conftest), unchanged.
- When a required variable is missing or invalid, `get_settings()` fails with the variable names
  and the kind of problem, never a value.
- Every variable, its reader and whether it is required are listed in
  [CONFIGURATION.md](CONFIGURATION.md) (Step 5).

## 6. Middleware

`app/core/middleware/` holds one module per concern. Each module only moves code that already
existed; no middleware is added for its own sake.

| Module | Concern | Was |
|---|---|---|
| `cors.py` | `install_cors(app, settings)`: allowed origins from `.env`; methods, headers and exposed headers as before | inline in `main.py` |
| `security_headers.py` | `SecurityHeadersMiddleware`: pure ASGI; skips WebSockets | `core/security_headers.py` |
| `exception_handlers.py` | `install_error_handlers(app)`: the four handlers and the data-free logging of unhandled errors | `core/errors.py` |

**Registration order** (in `main.py`, unchanged): `install_cors` first, then
`SecurityHeadersMiddleware` (added last, so it is outermost and CORS preflights carry the
headers), then `install_error_handlers`.

There is no request logging or timing today, so none is added. WebSocket connections pass through
untouched: the origin check and first-message authentication stay in `core/realtime/protocol.py`.

---

## 7. Frozen pieces and the documented exceptions

| Piece | Rule | Proof |
|---|---|---|
| `core/auth/tokens.py` (was `core/auth.py`): SIS RS256 and admin HS256 verification | moved whole; only import lines may change | md5 and code-object fingerprints |
| `absence_automation/services/state_machine.py` (was `state_machine.py`): the §4.6 state machine, including `final_absence_counts` | moved whole | same |
| `decide_yes` with `_prompt_context` and `DecisionResult` (the SIS write path) | moved whole, unchanged | same |
| `core/realtime/protocol.py` and the WebSocket handlers' authentication calls | unchanged; the handlers move whole | same |

**Exceptions to the layer rules:**
- The frozen modules keep their inline queries. They are the only services allowed a query.
- The core packages `reference/services/sync.py` (one transaction, D-SYNC-2),
  `identity/services/principal.py`, `identity/services/access.py` and `core/notifications/outbox.py`
  (tests patch its attributes) keep their queries in place.
- `features/auth/Home.jsx` and `AuthCallback.jsx`, and `shared/auth/`, are the login handshake.
  They stay where they are.
- **The frozen files' import lines** changed once, when the core packages moved (arch-17):
  `state_machine.py` and `protocol.py` each have 2 import lines naming the new paths, and nothing
  else changed. `tools/frozen_imports_only.py` proves it against the snapshot, and the code-object
  fingerprints are identical.
- **A route may still commit or roll back.** The transaction boundary stayed where it was (the
  SQL trace proves the COMMIT and ROLLBACK points). A route runs no query, with one exception: the
  frozen WebSocket authentication path (`features/realtime/routes/websocket_routes.py`) looks up
  the session or exam it binds to.
- **Frontend exceptions**, each named in `frontend/scripts/check-structure.mjs`:
  - `shared/auth/sisLogin.js` reads its own two settings (the handshake);
  - `shared/layout/LoginLayout.jsx` reads `import.meta.env.BASE_URL`, Vite's own base path rather
    than app configuration;
  - `features/reporting/services/reporting.service.js` calls `fetch` itself for an export: a
    binary download with the caller's token, whose URL uses the reports' own filter helpers;
  - the two characterization suites that span several features stay in `src/features/`
    (`frontend/README.md`).

**Needs your decision.** Each item was left as it was, because changing it would change more than
the refactor's rules allow, or it is the team's call:
1. **The login handshake reads its own settings.** `shared/auth/sisLogin.js` reads
   `VITE_SIS_LOGIN_URL` and, when it is called, `VITE_AUTH_CALLBACK_URL`. Moving those reads into
   `src/config/env.js` changes the handshake's code, not only its import lines.
2. **The root run scripts hold dev URLs.** `start.sh`, `stop.sh` and `scripts/run-*.cmd` sit
   outside `marsad/`, also start the SIS, and contain the dev ports and health URLs. They are
   untouched.
3. **Core modules that keep their queries:** `reference/services/sync.py` (one transaction,
   D-SYNC-2), `identity/services/{principal,access}.py` and `notifications/outbox.py` (tests patch
   its attributes). Splitting them changes call styles that tests depend on.
4. **Frontend writes stay in the components' own `useMutation`** (FRONTEND.md, 2026-10-10).
   Wrapping them in hooks would keep the DOM identical, but reopens that decision.
5. **The ML golden check is stale.** `_cleanup_trash/golden/` imports `mrsad_ml` modules that no
   longer exist. The ML was out of scope, so it was not rebuilt; the ML folder was compared by hash
   instead (unchanged).
   *(Added 2026-11-01: the ML refactor built a new one, `_cleanup_trash/golden/golden_ml.py`, which
   runs the package through its public surface and through the backend's real call paths;
   ML_ARCHITECTURE.md §9.)*
6. **`enrollment_status` in `features/enrollment/repositories/face_embedding_repository.py` has no
   caller.** It was kept: removing it is a cleanup beyond the move.
7. **The reports' export download calls `fetch` itself** (see above). Moving it to `shared/api/`
   means splitting the function, because its URL uses the reports' filter helpers.
8. **`tests/test_ws_and_ticker.py`'s dynamic import** names a module path in a string. Like a
   patch target, the string changed with the move, and the formatter wrapped it onto a second
   line. The test's logic is unchanged.

---

## 8. Frontend

```
src/
  main.jsx              mounts the providers; imports the global stylesheet
  App.jsx               the route map: imports pages through each feature's index.js
  app/queryClient.js    the app-wide query client
  config/env.js         the one place that reads import.meta.env (API and WebSocket base URL)
  shared/
    api/                http.js, ws.js, sections.js, branding.js, query-keys.js: the only code that
                        calls fetch or opens a WebSocket
    auth/               the login handshake and the auth context (unchanged; see §7)
    data/               static, non-API data: navigation.js (the five nav items)
    layout/             Shell, Header, Footer, LoginLayout, UserMenu, ThemeToggle, NotFound
    ui/                 Pieces (SectionLabel, Card, StatusPill, ErrorMessage), BrandLogo
    hooks/              hooks used by two or more features (useCamera, useCameraStream, useTheme)
    utils/              pure helpers used by two or more features
    styles/             global.css, tokens.css
  features/<feature>/   index.js, pages/ components/ hooks/ services/ ui/ data/ utils/ styles/
  test/                 setup.js, utils.jsx
```

**Rules:**
- **Flow:** pages and components → hooks → services → `shared/api`.
  - Reads are TanStack Query hooks in the feature's service file.
  - Writes are plain service functions called inside the component's own `useMutation`, which
    keeps the order of what happens around a write (FRONTEND.md, 2026-10-10).
- **Boundaries:** a feature never imports another feature, and `shared` never imports a feature.
  Code two features need moves to `shared` first.
- **`index.js`** exists only where something outside the feature imports it (the route map). It
  only re-exports, creates no cycle, and keeps the page import order of `App.jsx`.
- **CSS:** rules are never edited.
  - The single CSS bundle's bytes and its selector order are compared after every batch. Order
    decides which rule wins, and it follows the import graph: `main.jsx` imports `App` (whose
    graph reaches `clips.css` and then `reports.css`) before the global stylesheet.
  - Moves keep every import statement in its place.
- **Fixed by the spec:** the five header items, the logo from `/api/branding`, the footer on every
  page and the design language are untouched.
- **Tests sit beside their module and move with it.** The id comparison maps old paths to new
  through each batch's `moves.json`.

---

## 9. How every batch is proved

Before the first change, everything below was captured as the baseline
(`C:\Users\zoro\mrsad_snapshots\arch\baseline\`, 2026-10-26).

| Check | Tool | Must be |
|---|---|---|
| Backend tests | pytest with ids and outcomes (`pytest_ids.py`) | 710 ids, same outcomes (705 passed; 5 `tests/live` skipped with the dev SIS down) |
| SQL and transactions | `sqltrace_plugin.py` + `sqltrace_compare.py`: every statement, parameter shape, COMMIT and ROLLBACK, per test | identical, outside the 5 tests that vary between two runs of unchanged code |
| HTTP | `http_run.sh` (fresh stack, fixed clock): 209 requests including 422/401/403/404 and CORS preflights | status, headers and bodies identical (two baseline runs were identical) |
| Contract | `static_snapshot.py`: OpenAPI, routes in order with their dependency trees, DDL | identical |
| Schema | `alembic heads`, `alembic check` | `2349f6f9f422`, no differences |
| Frozen code | `frozen_fingerprint.py` | identical code objects |
| Config | `_cleanup_trash/baseline/config_snapshot.py` | every setting the same (secrets compared by hash) |
| Lint and types | ruff, ruff format, mypy `--strict`, eslint | clean |
| Frontend | vitest ids, build manifest, CSS bytes and selector order, unminified bundle | 235 ids (mapped), CSS byte-identical, same statements |
| Browser | both Playwright suites (19 + 6), crawl of every route as every role (screenshots, DOM, network, sockets, console) | same ids; same DOM and calls |

**Structure** is checked by two scripts in the repo, which read the source only:
- `backend/scripts/check_structure.py`: layer folders, the dependency direction, no query in a
  route, no FastAPI in a service, no I/O in a validator, no commit in a repository;
- `frontend/scripts/check-structure.mjs`: layer folders, no cross-feature import, `index.js` only
  re-exports, one place reading `import.meta.env`, the network only in `shared/api/`.

Both print every breach and exit 1 if there is one. The exemptions are the ones in §7.

---

## 10. File map

The target of every file. Batches may refine a name. The final version of this table is the one
in force.

### 10.1 Backend: composition root and core

| Now | Becomes |
|---|---|
| `app/main.py`, `router.py`, `models.py`, `ticker.py`, `cli.py`, `__init__.py` | stay |
| `app/ws.py` | `app/features/realtime/routes/websocket_routes.py` (moved whole) |
| `core/config.py` | `core/config/`: `settings.py` (Settings), the group modules (§5), `constants.py` |
| `core/database.py` | `core/database/session.py` |
| `core/orm.py` | `core/database/base.py` |
| `core/migrations.py` | `core/database/migrations.py` |
| `core/errors.py` | `core/errors/api_error.py` (APIError, error_body) + `core/middleware/exception_handlers.py` (handlers; logger stays `app.core.errors`) |
| `core/security_headers.py` | `core/middleware/security_headers.py` |
| CORS block of `main.py` | `core/middleware/cors.py` |
| `QUIET_LOGGERS` of `main.py` | `core/logging/quiet_loggers.py` (still importable from `app.main`) |
| `core/auth.py` | `core/auth/tokens.py` (FROZEN) |
| `core/passwords.py` | `core/auth/passwords.py` |
| `core/rate_limit.py` | `core/auth/rate_limit.py` |
| `core/sis_client.py` | `core/sis_client/client.py` |
| `core/sis_ports.py` | `core/sis_client/ports.py` |
| `core/deps.py` | `core/dependencies/providers.py` (settings, clock, SIS client, sync service, session) + `core/dependencies/guards.py` (the auth guards) |
| `core/schemas.py` | `core/dto/common_dto.py` + `core/dto/sync_dto.py` (with `raise_for_failed_sync`) |
| `core/enums.py` | `core/enums/` by area: `identity.py`, `academic.py`, `sync.py`, `attendance.py`, `proctoring.py`, `automation.py`, `notifications.py` |
| `core/inference.py` | `core/inference/pool.py` |
| `core/identity/{principal,access}.py`, `platform_admin.py` | `core/identity/services/{principal,access}.py`, `core/identity/models/platform_admin.py` |
| `core/reference/{academic,people,tenant}.py`, `sync.py`, `periodic_sync.py` | `core/reference/models/…`, `core/reference/services/{sync,periodic_sync}.py` (loggers pinned) |
| `core/audit/models.py` | `core/audit/models/{notification_log,manual_override_log}.py` |
| `core/notifications/*`, `core/realtime/*` | stay (one concern each, no models) |

### 10.2 Backend: features

| Feature | Now | Becomes |
|---|---|---|
| scheduling | `models.py` | `models/adhoc_session.py` |
| | `schemas.py` | `dto/dashboard_dto.py`, `dto/adhoc_session_dto.py`; the time rules into `validators/time_validators.py` |
| | `service.py` | `services/schedule_service.py`; its queries into `repositories/schedule_repository.py` |
| | `routes.py` | `routes/scheduling_routes.py`; its queries into `repositories/` |
| identity | `routes.py` | `routes/identity_routes.py`; the sections query into `repositories/section_repository.py` |
| | `schemas.py` | `dto/me_dto.py`, `dto/branding_dto.py`, `dto/section_dto.py` |
| | `branding.py` | `services/branding_service.py` (logger pinned) |
| | `deps.py` | `dependencies/branding_dependencies.py` |
| admin | `routes.py` | `routes/admin_routes.py`; queries into `repositories/{platform_admin,university}_repository.py`. The login order (limiter, then bcrypt in the thread pool, then reset) stays in the route |
| | `schemas.py` | `dto/admin_auth_dto.py`, `dto/university_dto.py`; the timezone rule into `validators/timezone_validators.py` |
| | `tenants.py` | `services/onboarding_service.py` (the pure timezone check into `validators/`) |
| | `deps.py` | `dependencies/admin_dependencies.py` |
| notifications | `routes.py` | `routes/notification_routes.py`; the log query into `repositories/notification_log_repository.py` |
| | `schemas.py` | `dto/notification_dto.py` |
| health | `routes.py` | `routes/health_routes.py`; its DTOs into `dto/health_dto.py`; the database probe into `repositories/` |
| sync | `routes.py` | `routes/sync_routes.py` |
| absence_automation | `models.py` | `models/{automation_config,automation_state,drop_decision_prompt}.py` |
| | `schemas.py` | `dto/automation_config_dto.py`, `dto/drop_prompt_dto.py`; the threshold rule into `validators/` |
| | `state_machine.py` | `services/state_machine.py` (FROZEN, whole) |
| | `decisions.py` | `services/drop_decision_service.py` (`decide_yes` FROZEN); the other functions' queries into `repositories/drop_prompt_repository.py` |
| | `routes.py` | `routes/absence_automation_routes.py`; queries into `repositories/` |
| enrollment | `models.py` | `models/{face_embedding,face_photo_hash,confirmed_distinct_pair}.py` |
| | `schemas.py` | `dto/` by resource |
| | `service.py`, `duplicates.py`, `recognition.py`, `search.py` | `services/{enrollment,duplicate,recognition}_service.py`; queries into `repositories/{face_embedding,student_search}_repository.py` |
| | `routes.py` (322) | `routes/`, split by use case (the student list, face enrollment) |
| attendance | `models.py` | `models/{attendance_session,attendance}.py` |
| | `schemas.py` | `dto/` by use case |
| | `service.py` | `services/attendance_service.py`; queries into `repositories/` |
| | `live.py`, `live_state.py` | `services/live_attendance_service.py`, `services/live_session_registry.py` |
| | `camera.py` | `routes/camera_stream.py` (the WebSocket stream handler) |
| | `jobs.py` | `jobs/attendance_jobs.py` |
| | `routes.py` (416) | `routes/`, split by use case (sessions, records) |
| proctoring | `models.py` | `models/{exam_session,exam_pre_attendance,proctoring_event,camera_token}.py` |
| | `schemas.py` | `dto/` by use case |
| | `service.py` | `services/camera_code_service.py` (its patch-target string follows) |
| | `lifecycle.py`, `live.py`, `live_state.py`, `events.py`, `absences.py` | `services/` (`exam_lifecycle_service`, `live_proctoring_service`, `live_exam_registry`, `event_review_service`, `exam_absence_service`); queries into `repositories/` |
| | `camera.py` | `routes/camera_stream.py` |
| | `jobs.py` | `jobs/exam_jobs.py` |
| | `routes.py` (428) | `routes/`, split by use case (exams, events, camera codes) |
| proctoring/clips | `models.py`, `schemas.py` | `models/`, `dto/` |
| | `service.py`, `flags.py`, `hooks.py`, `recorder.py`, `buffer.py`, `encoder.py`, `window.py`, `ports.py` | `services/` (same names, `_service` where it is a use case); queries into `repositories/` |
| | `storage.py` | `repositories/clip_file_storage.py` (a store of clip files behind the `ClipStorage` port) |
| | `streaming.py` | `validators/range_header.py` (parses and checks the Range header) |
| | `runtime.py` | `dependencies/clip_runtime.py` (the factory) |
| | `worker.py` | `jobs/clip_worker.py` |
| | `routes.py` | `routes/clip_routes.py` |
| reporting | `routes.py`, `schemas.py` | `routes/report_routes.py`, `dto/` |
| | `daily_digest.py`, `exam_report.py`, `history.py`, `semester_summary.py`, `student_records.py`, `service.py` | `services/…_service.py`; their queries and `scope.py` into `repositories/` |
| reporting/workspace | `queries.py` | `repositories/workspace_repository.py` (split by entity if large) |
| | `service.py` (761) | `services/`, split by view (students table, matrix, student detail, exams, sessions) |
| | `rows.py`, `tables.py`, `filters.py`, `export.py` | `services/` (read models, paging, the filter scope, export rendering); the filters' queries into `repositories/` |
| | `routes.py` (380), `schemas.py` | `routes/` (tables, exports), `dto/` |

### 10.3 Frontend

| Now | Becomes |
|---|---|
| `src/App.css`, `src/tokens.css` | `src/shared/styles/global.css`, `src/shared/styles/tokens.css` |
| `src/shared/api/config.js` | `src/config/env.js` |
| `src/shared/navigation/app-navigation.js` | `src/shared/data/navigation.js` |
| `src/shared/components/{Shell,Header,Footer,LoginLayout,UserMenu,ThemeToggle,NotFound}.jsx` (+ `Header.test.jsx`) | `src/shared/layout/` |
| `src/shared/components/{Pieces,BrandLogo}.jsx` | `src/shared/ui/` |
| `Header.jsx`'s inline branding query | `src/shared/api/branding.js` (`useBranding`) |
| `TODAY_KEY` (dashboard) and `NOTIFICATIONS_KEY` (automation) | `src/shared/api/query-keys.js` (two features each use them) |
| `features/automation/components/DropPrompts.jsx` + its service functions | `features/dashboard/` (only the dashboard renders it) |
| `features/reporting/reports.css` | `features/reporting/styles/reports.css` |
| the clip viewer used by proctoring and reporting (`ReportClip`, `ClipPanel`, `useClipVideo`, `clip-state.js`, the clip API functions, `clips.css`) | `shared/` (`api/`, `hooks/`, `utils/`, `styles/`, and the components into `ui/` or `layout/`, decided in its batch) |
| every feature | `index.js` re-exporting its pages for `App.jsx` |
| `features/auth/{Home,AuthCallback}.jsx`, `shared/auth/*` | stay (handshake) |

### 10.4 As built: where a batch refined the plan

The rows above were the plan. These are the paths the batches built; where they differ, these win.

**Backend**
| Plan | As built |
|---|---|
| `proctoring/clips` services "same names" | `services/{ports,clip_window,frame_buffer,clip_recorder,ffmpeg_encoder,clip_service,flag_service,clip_hooks}.py`; `services/__init__.py` re-exports lazily (§3, "Learned") |
| `proctoring/services/camera_code_service.py` | the camera-code pairing stayed in `services/exam_service.py`, the facade callers already used; the tests' patch string is `app.features.proctoring.services.exam_service.verify_password` |
| reporting: queries and `scope.py` into `repositories/` | `repositories/{scope,daily_digest,exam_report,history,semester_summary,student_records}_repository.py`; the two 404 rules of `scope.py` into `services/scope_service.py`; `services/report_service.py` is the facade the routes call |
| reporting/workspace: `repositories/workspace_repository.py` | split by what each reads: `repositories/{section,roster,attendance,exam,automation,audit}_repository.py` |
| reporting/workspace: `service.py` split by view | `services/{students,overview,matrix,student_detail,exam_view,session_view}_service.py`, the shared row builders in `services/row_builders.py`, and `services/workspace_service.py` as the facade the routes call |
| reporting/workspace: `rows.py`, `tables.py`, `filters.py`, `export.py` | `services/report_rows.py`, `services/table_paging.py`, `services/report_filters.py` (its two statements in `repositories/section_repository.py`), `services/export_service.py` |
| reporting/workspace: `routes/` | `routes/view_routes.py` (the tabs) and `routes/export_routes.py`, mounted in that order; the shared query parameters in `dependencies/workspace_dependencies.py`; `schemas.py` → `dto/workspace_dto.py` |
| `app/ws.py` | `features/realtime/routes/websocket_routes.py`, byte for byte; `features/realtime/__init__.py` exports the router |
| `core/identity`, `core/reference`, `core/audit` | `identity/models/platform_admin.py`, `identity/services/{principal,access}.py`; `reference/models/{academic,people,tenant}.py`, `reference/services/{sync,periodic_sync}.py` (loggers pinned); `audit/models/{notification_log,manual_override_log}.py`, still imported as `app.core.audit.models` |

**Frontend**
| Plan | As built |
|---|---|
| the clip viewer into `shared/` | `shared/ui/{ClipPanel,Decision}.jsx`, `shared/hooks/useClipVideo.js`, `shared/utils/clip-state.js`, `shared/styles/clips.css`, and `shared/api/clips.js` (`fetchClipBlob`). `ReportClip`, `useClip` and `useReviewFlag` are used by the reports only, so they went to `features/reporting/` (`components/ReportClip.jsx`, `services/clips.service.js`). Proctoring's `services/clips.service.js` keeps `useClipPolicy` and `useFlagIncident`. |
| every feature: `index.js` | every feature but `auth` (the handshake), including `reporting` and `help` |

**The whole tree as built** (generated from the files on disk; `__pycache__` left out).

`marsad/backend/app/`:
```
__init__.py  cli.py  main.py  models.py  router.py  ticker.py
core/
  __init__.py  surface.py
  audit/
    __init__.py
    models/
      __init__.py  manual_override_log.py  notification_log.py
  auth/
    __init__.py  passwords.py  rate_limit.py  tokens.py
  config/
    __init__.py  auth.py  clips.py  constants.py  cors.py  database.py  notifications.py  proctoring.py  recognition.py  runtime.py  settings.py  sis.py
  database/
    __init__.py  base.py  migrations.py  session.py
  dependencies/
    __init__.py  guards.py  providers.py
  dto/
    __init__.py  common_dto.py  sync_dto.py
  enums/
    __init__.py  academic.py  attendance.py  automation.py  identity.py  notifications.py  proctoring.py  sync.py
  errors/
    __init__.py  api_error.py
  identity/
    __init__.py
    models/
      __init__.py  platform_admin.py
    services/
      __init__.py  access.py  principal.py
  inference/
    __init__.py  pool.py
  logging/
    __init__.py  quiet_loggers.py
  middleware/
    __init__.py  cors.py  exception_handlers.py  security_headers.py
  notifications/
    __init__.py  channels.py  outbox.py  templates.py
  realtime/
    __init__.py  hub.py  protocol.py
  reference/
    __init__.py
    models/
      __init__.py  academic.py  people.py  tenant.py
    services/
      __init__.py  periodic_sync.py  sync.py
  sis_client/
    __init__.py  client.py  ports.py
features/
  __init__.py
  absence_automation/
    __init__.py
    dto/
      __init__.py  automation_config_dto.py  drop_prompt_dto.py
    models/
      __init__.py  automation_config.py  automation_state.py  drop_decision_prompt.py
    repositories/
      __init__.py  automation_config_repository.py  drop_prompt_repository.py  reference_repository.py
    routes/
      __init__.py  absence_automation_routes.py
    services/
      __init__.py  automation_config_service.py  drop_decision_service.py  drop_prompt_service.py  state_machine.py
    validators/
      __init__.py  threshold_validators.py
  admin/
    __init__.py
    dependencies/
      __init__.py  admin_dependencies.py
    dto/
      __init__.py  admin_auth_dto.py  university_dto.py
    repositories/
      __init__.py  platform_admin_repository.py  university_repository.py
    routes/
      __init__.py  admin_routes.py
    services/
      __init__.py  onboarding_service.py  university_service.py
    validators/
      __init__.py  university_validators.py
  attendance/
    __init__.py
    dependencies/
      __init__.py  attendance_dependencies.py
    dto/
      __init__.py  live_dto.py  record_dto.py  session_dto.py
    jobs/
      __init__.py  attendance_jobs.py
    models/
      __init__.py  attendance.py  attendance_session.py
    repositories/
      __init__.py  attendance_repository.py  roster_repository.py  section_repository.py  session_repository.py
    routes/
      __init__.py  camera_stream.py  record_routes.py  session_routes.py  session_views.py
    services/
      __init__.py  attendance_service.py  live_attendance_service.py  live_session_registry.py
  enrollment/
    __init__.py
    dto/
      __init__.py  face_enrollment_dto.py  student_list_dto.py
    models/
      __init__.py  confirmed_distinct_pair.py  face_embedding.py  face_photo_hash.py
    repositories/
      __init__.py  confirmed_pair_repository.py  duplicate_repository.py  embedding_repository.py  face_embedding_repository.py  student_repository.py  student_search_repository.py
    routes/
      __init__.py  face_enrollment_routes.py  student_routes.py
    services/
      __init__.py  duplicate_service.py  enrollment_service.py  recognition_service.py  verification_service.py
    validators/
      __init__.py  photo_validators.py
  health/
    __init__.py
    dto/
      __init__.py  health_dto.py
    repositories/
      __init__.py  database_probe.py
    routes/
      __init__.py  health_routes.py
  identity/
    __init__.py
    dependencies/
      __init__.py  branding_dependencies.py
    dto/
      __init__.py  branding_dto.py  me_dto.py  section_dto.py
    repositories/
      __init__.py  section_repository.py
    routes/
      __init__.py  identity_routes.py
    services/
      __init__.py  branding_service.py
  notifications/
    __init__.py
    dto/
      __init__.py  notification_dto.py
    repositories/
      __init__.py  notification_log_repository.py
    routes/
      __init__.py  notification_routes.py
  proctoring/
    __init__.py
    clips/
      __init__.py
      dependencies/
        __init__.py  clip_runtime.py
      dto/
        __init__.py  clip_dto.py  flag_dto.py
      jobs/
        __init__.py  clip_worker.py
      models/
        __init__.py  clip_access.py  proctoring_clip.py
      repositories/
        __init__.py  clip_file_storage.py  clip_repository.py
      routes/
        __init__.py  clip_routes.py
      services/
        __init__.py  clip_hooks.py  clip_recorder.py  clip_service.py  clip_window.py  ffmpeg_encoder.py  flag_service.py  frame_buffer.py  ports.py
      validators/
        __init__.py  range_header.py
    dependencies/
      __init__.py  proctoring_dependencies.py
    dto/
      __init__.py  camera_dto.py  event_dto.py  exam_dto.py
    jobs/
      __init__.py  exam_jobs.py
    models/
      __init__.py  camera_token.py  exam_pre_attendance.py  exam_session.py  proctoring_event.py
    repositories/
      __init__.py  camera_token_repository.py  event_repository.py  exam_repository.py  pre_attendance_repository.py  reference_repository.py
    routes/
      __init__.py  camera_code_routes.py  camera_stream.py  event_routes.py  exam_routes.py  exam_views.py
    services/
      __init__.py  event_review_service.py  exam_absence_service.py  exam_lifecycle_service.py  exam_service.py  live_exam_registry.py  live_proctoring_service.py
  realtime/
    __init__.py
    routes/
      __init__.py  websocket_routes.py
  reporting/
    __init__.py
    dto/
      __init__.py  report_dto.py
    repositories/
      __init__.py  daily_digest_repository.py  exam_report_repository.py  history_repository.py  scope_repository.py  semester_summary_repository.py  student_records_repository.py
    routes/
      __init__.py  report_routes.py
    services/
      __init__.py  daily_digest_service.py  exam_report_service.py  history_service.py  report_service.py  scope_service.py  semester_summary_service.py  student_records_service.py
    workspace/
      __init__.py
      dependencies/
        __init__.py  workspace_dependencies.py
      dto/
        __init__.py  workspace_dto.py
      repositories/
        __init__.py  attendance_repository.py  audit_repository.py  automation_repository.py  exam_repository.py  roster_repository.py  section_repository.py
      routes/
        __init__.py  export_routes.py  view_routes.py
      services/
        __init__.py  exam_view_service.py  export_service.py  matrix_service.py  overview_service.py  report_filters.py  report_rows.py  row_builders.py  session_view_service.py  student_detail_service.py  students_service.py  table_paging.py  workspace_service.py
  scheduling/
    __init__.py
    dto/
      __init__.py  adhoc_session_dto.py  dashboard_dto.py
    models/
      __init__.py  adhoc_session.py
    repositories/
      __init__.py  adhoc_session_repository.py  schedule_repository.py
    routes/
      __init__.py  scheduling_routes.py
    services/
      __init__.py  adhoc_session_service.py  schedule_service.py
    validators/
      __init__.py  time_validators.py
  sync/
    __init__.py
    routes/
      __init__.py  sync_routes.py
```

`marsad/frontend/src/`:
```
App.jsx  App.test.jsx  main.jsx
app/
  queryClient.js
config/
  env.js
features/
  api.characterization.test.jsx  cameraStream.characterization.test.jsx
  admin/
    index.js
    pages/
      AdminConsolePage.jsx  AdminLoginPage.jsx
    services/
      admin.service.js
  attendance/
    index.js
    components/
      ExtraSessions.jsx  LiveAttendance.jsx  LiveAttendance.test.jsx  PendingFinalization.jsx  TwinSuggestion.test.jsx
    pages/
      AttendancePage.jsx  AttendancePage.test.jsx
    services/
      attendance.service.js
  auth/
    AuthCallback.jsx  Home.jsx
  automation/
    index.js
    components/
      CourseAutomationForm.jsx
    pages/
      Automation.test.jsx  CourseSettingsPage.jsx  NotificationsPage.jsx
    services/
      automation.service.js
  dashboard/
    index.js
    components/
      DropPrompts.jsx  SessionCard.jsx
    pages/
      DashboardPage.jsx
    services/
      dashboard.service.js
  enrollment/
    index.js
    components/
      DuplicateNotice.jsx  SearchResults.jsx  SectionOptions.jsx  StudentEnrollment.jsx  StudentSearch.jsx  StudentSelect.jsx  VerificationResult.jsx
    hooks/
      useDebouncedValue.js
    pages/
      EnrollmentPage.jsx  EnrollmentPage.test.jsx  EnrollmentSearch.test.jsx
    services/
      enrollment.service.js
  help/
    index.js
    components/
      Topic.jsx
    pages/
      HelpPage.jsx  HelpPage.test.jsx
  proctoring/
    index.js
    components/
      ClipCell.jsx  FlagRow.jsx  LiveExam.jsx  PairedCameras.jsx  RecordingNotice.jsx  StartExam.jsx  Streaming.jsx
    pages/
      CameraStationPage.jsx  ProctoringClips.test.jsx  ProctoringPage.jsx  ProctoringPage.test.jsx
    services/
      clips.service.js  proctoring.service.js
    utils/
      proctoring-format.js
  reporting/
    index.js
    components/
      DataTable.jsx  EventTable.jsx  ExamReport.jsx  ExamsTab.jsx  FilterBar.jsx  MatrixTab.jsx  MyRecord.jsx  OverviewTab.jsx  ReportClip.jsx  ReportClip.test.jsx  ReportsWorkspace.jsx  ReportsWorkspace.test.jsx  SessionsTab.jsx  StatusFilter.jsx  StudentDetail.jsx  StudentsTab.jsx  Tabs.jsx
    pages/
      ReportsPage.jsx  ReportsPage.test.jsx
    services/
      clips.service.js  reporting.service.js
    styles/
      reports.css
    utils/
      filters.js  filters.test.js  present.js  present.test.js  table.js  table.test.js
shared/
  api/
    branding.js  clips.js  clips.test.js  http.js  query-keys.js  sections.js  ws.js
  auth/
    AuthContext.jsx  context.js  session.js  sisLogin.js  sisLogin.test.js
  data/
    navigation.js
  hooks/
    useCamera.js  useCameraStream.js  useClipVideo.js  useTheme.js
  layout/
    Footer.jsx  Header.jsx  Header.test.jsx  LoginLayout.jsx  NotFound.jsx  Shell.jsx  ThemeToggle.jsx  UserMenu.jsx
  styles/
    clips.css  global.css  tokens.css
  ui/
    BrandLogo.jsx  ClipPanel.jsx  Decision.jsx  Pieces.jsx
  utils/
    clip-state.js  clip-state.test.js
test/
  setup.js  utils.jsx
```
