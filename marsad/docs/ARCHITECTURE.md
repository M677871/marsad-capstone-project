# Mrsad + Mock SIS — Architecture (as built)

*This document describes **only what has actually been implemented and verified**. The target
design and the reasons behind it are in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md). When a
phase lands, move its section here from "Not built" to a real description, and note anything
that ended up different from the plan.*

**Last updated:** 2026-10-10: the code layout after the architecture refactor and the cleanup (§0). Every phase in the plan is built.

## Build status

| Area | Status | Where |
|---|---|---|
| Local infrastructure (two separate DB containers) | ✅ Built | §1 |
| Mock SIS API: auth, read API, the drop write, director CRUD | ✅ Built | §2 |
| Mock SIS admin UI (director console) and hosted "Login with SIS" page | ✅ Built | §2.6 |
| Mrsad backend foundation: schema, `sis_client`, auth/RBAC, Platform Admin, onboarding, sync, `/me`, `/branding`, `/sections`, `/health` | ✅ Built | §3 |
| Mrsad scheduling: today's dashboard, current-session detection, ad-hoc sessions | ✅ Built | §3.7 |
| Mrsad frontend shell: home, SIS login callback, header/footer, dashboard, attendance, admin console | ✅ Built | §4 |
| Face recognition: `mrsad_ml` package, inference pool, biometric enrollment and verification | ✅ Built | §5 |
| Live attendance: camera stream, K-of-T confirmation, review, Finalize | ✅ Built | §6 |
| Absence automation (§4.6) and notifications | ✅ Built | §7 |
| Exam proctoring: start, seat zones, grace window, events, review, camera pairing | ✅ Built | §8 |
| Evidence clips for proctoring flags, and the instructor's own "Flag incident" (2026-10-07) | ✅ Built; **retention defaults await the university's sign-off** | §8.10 |
| Reporting: post-exam, daily digest, semester summary, history, student self-view | ✅ Built | §9 |
| Real-time communication (WebSockets: `/ws/camera`, `/ws/events`) | ✅ Built | §6.2, §8.3 |
| Notification flow (SMTP + Twilio WhatsApp) | ✅ Built; **inert until credentials are set**, and says so | §7.3 |
| In-platform Help, written per role | ✅ Built | §4.3 |
| Security posture: origins, abuse limits, headers, logs | ✅ Reviewed and hardened (Phase 10) | §10 |
| Production static hosting for both UIs (nginx configs) | ✅ Built and verified in a container; TLS is the deployer's | §10.4 |
| Cross-system end-to-end suite (Playwright, real services, real model) | ✅ Built; 18 + 6 tests | §10.6 |
| Feature-based code layout (backend `core/` + `features/`, frontend `shared/` + `features/`) | ✅ Refactored 2026-10, behaviour unchanged | §0 |

## 0. Code layout (after the 2026-10 refactor)

The refactor ([ARCHITECTURE_REFACTOR.md](ARCHITECTURE_REFACTOR.md)) changed where code lives,
never what it does: every step kept the same tests passing with the same ids, the same OpenAPI
document and route table, the same schema, and the same end-to-end results. Since then the code
is organized **by feature**, with shared code in one place that never imports a feature.

**Backend** (`marsad/backend/app`):
- `core/` — shared by every feature:
  - `auth.py` (token verification), `sis_client.py` (the only SIS I/O), `sis_ports.py` (the
    narrow interfaces features use of it);
  - `config`, `database`, `orm`, `enums`, `errors`, `deps` (the guards), `passwords`,
    `rate_limit`, `security_headers`;
  - `inference.py` (the model process pool);
  - `identity/`: `Principal`, `visible_sections`, the Platform Admin model;
  - `reference/`: the SIS-mirrored academic data, and its sync;
  - `notifications/`: the channels, the outbox (`queue`, `deliver`, `commit_and_deliver`), and
    the templates;
  - `realtime/`: the event hub and the WebSocket protocol;
  - `audit/`: the notification and manual-override logs.
- `features/<feature>/` — each feature's routes, service code, schemas, models and background
  jobs:
  - `admin`, `identity`, `sync`, `scheduling`;
  - `attendance`, `enrollment`, `absence_automation`, `notifications`;
  - `proctoring` (with `clips/`), `reporting` (with `workspace/`);
  - `health`.
- `main.py`, the composition root. Four modules sit beside it. They import features, so they
  cannot be in `core/`, and they belong to no single feature:
  - `router.py` mounts every feature's router;
  - `ws.py` holds the two WebSocket endpoints, and each feature handles its own camera
    stream (`attendance/camera.py`, `proctoring/camera.py`);
  - `ticker.py` runs attendance's and proctoring's jobs;
  - `models.py` imports every model, so Alembic sees the whole schema. Its import path is still
    `app.models`.
- No folder of the old layout is left (2026-10-13): `api/`, `models/`, `schemas/`, `services/`,
  `workers/` and `ws/` are gone. The four modules above were `api/router.py`, `ws/routes.py`,
  `workers/ticker.py` and `models/__init__.py`, and each moved whole, byte for byte.

**Frontend** (`marsad/frontend/src`):
- `app/` holds the entry point and the routes: `main.jsx` (the providers) and `App.jsx`.
- `shared/` holds the API client and the two sockets, the session and the SIS login handshake,
  the hooks (`useCamera`, `useCameraStream`, `useTheme`), the layout and the UI pieces, and the
  two stylesheets (`styles/tokens.css`, `styles/global.css`).
- `features/<area>/` holds each area's pages beside its `api.js`.
  - **Reads** are TanStack Query hooks there.
  - **Writes** are plain functions there, which the page calls inside its own `useMutation`, so
    what happens around a write (state, cache refreshes, stopping the camera) stays in the page.
  - A query key is exported only where something outside its hook invalidates it.
- `pages/`, `components/`, `auth/` and `App.test.jsx` are test files only. They stay where they
  were written, so every test id stays the same.

**ML** (`marsad/ML`): the `mrsad_ml` package, which is inference only; it was feature-shaped
already and did not move.

No compatibility alias remains. The last two, `app/models/enums.py` and
`app/services/exam_service.py`, went on 2026-10-13: `core/auth.py` imports `app.core.enums`, and
the two tests that patched through the second alias name `app.features.proctoring.service` (see
CLEANUP_REPORT.md, "The 2026-10-13 pass"). The four-gate verification of every move is recorded
in ARCHITECTURE_REFACTOR.md §8.

**The layered layout (2026-10-26).** Inside every feature, and inside `core/`, each layer is now
a folder: `models/`, `dto/`, `validators/`, `repositories/`, `services/`, `controllers/`, `routes/`,
`dependencies/` and `jobs/` on the backend; `pages/`, `components/`, `hooks/`, `services/`,
`utils/` and `styles/` (with an `index.js`) on the frontend. Behaviour did not change, and that
was proved batch by batch: the same tests with the same ids, the same SQL in the same order,
the same HTTP responses, the same OpenAPI document and schema, identical frozen code, the same
CSS bytes and the same pages in a browser. The rules, the proofs and every file's old and new
path are in [ARCHITECTURE_STANDARD.md](ARCHITECTURE_STANDARD.md). **File paths named in the
sections below predate it**; §10 there maps each to where it lives now. In particular:
- `core/config.py` is the package `core/config/` (one typed group per concern;
  [CONFIGURATION.md](CONFIGURATION.md)), and CORS, the security headers and the exception
  handlers are in `core/middleware/` ([MIDDLEWARE.md](MIDDLEWARE.md));
- `core/auth.py` is `core/auth/tokens.py`, `core/sis_client.py` is `core/sis_client/client.py`
  (still the only SIS I/O), and `core/deps.py` is `core/dependencies/`;
- `app/ws.py` is `features/realtime/controllers/websocket_controller.py` (its route table in `routes/websocket_routes.py`);
- each feature's `routes.py`, `service.py`, `schemas.py` and `models.py` are its `controllers/` + `routes/`,
  `services/` (queries in `repositories/`), `dto/` and `models/` folders.

---

## 1. Local infrastructure

```mermaid
flowchart LR
  subgraph SISC["SIS/docker-compose.yml (project: mock-sis)"]
    SISDB[("mock-sis-db<br/>postgres:17<br/>host :5433<br/>DBs: sis, sis_test")]
  end
  subgraph MC["marsad/docker-compose.yml (project: mrsad)"]
    MDB[("mrsad-db<br/>pgvector/pgvector:pg17<br/>host :5434<br/>DBs: mrsad, mrsad_test<br/>vector 0.8.6 available")]
  end
```

- There are **two separate Postgres containers**, each with its own named volume. No database
  is shared.
- Database credentials come from `SIS/.env` and `marsad/.env`, which are gitignored. Compose
  refuses to start if a password is missing.
- On the first start of an empty volume, an init script (`docker/postgres-init/`) creates the
  `<db>_test` database.
- `.gitattributes` keeps `*.sh` files with LF line endings for the containers.
- The Mrsad database schema is managed by Alembic (§3.3), and the migration enables the
  `vector` extension.

## 2. Mock SIS API (`SIS/backend_sis`)

### 2.1 Components
```mermaid
flowchart TB
  server["src/server.js<br/>load config → load RS256 keys → Prisma → listen :4000"]
  app["src/app.js createApp({config, prisma, keys})<br/>helmet · cors(allowlist) · json(100kb) · /static · /health"]
  authn["middleware/authenticate.js<br/>records req.auth = {service, user, problem}"]
  routes["routes/*.routes.js<br/>auth · universities · semesters · students ·<br/>instructors · courses · sections · enrollments"]
  access["utils/access.js<br/>requireUser · requireAnyCredential ·<br/>assertCanRead · assertDirectorOf"]
  err["middleware/errorHandler.js<br/>HttpError / Prisma P2002·P2003·P2025 / bad JSON → {error:{code,message}}"]
  db[("Prisma 7 + @prisma/adapter-pg<br/>→ Postgres :5433")]
  server --> app --> authn --> routes
  routes --> access
  routes --> db
  routes -.-> err
```

- **Configuration:** `src/config.js` validates the environment with zod and fails at startup
  with a list of the problems.
- **Keys:** `src/utils/jwt.js` loads `keys/private.pem` and `keys/public.pem`. If either is
  missing, it fails with a hint to run `npm run keys:generate`.
- **Schema:** `src/prisma/schema.prisma` is the database source of truth (spec §3.3 plus
  `users.phone`, `section_enrollments.dropped_at`, and unique constraints). The initial
  migration is `src/prisma/migrations/20260917104447_init`.

### 2.2 Data model (SIS)
```mermaid
erDiagram
  universities ||--o{ semesters : has
  universities ||--o{ users : has
  universities ||--o{ courses : offers
  users ||--o| students : "profile (role=student)"
  users ||--o| instructors : "profile (role=instructor)"
  users ||--o| directors : "profile (role=director)"
  courses ||--o{ course_sections : has
  semesters ||--o{ course_sections : scopes
  instructors |o--o{ course_sections : "assigned to"
  course_sections ||--o{ section_schedule : "meets (day, HH:MM–HH:MM)"
  course_sections ||--o{ section_enrollments : roster
  students ||--o{ section_enrollments : "enrolled|dropped"
```

### 2.3 Authentication and authorization as implemented
**Login (`POST /auth/login`):**
1. If `redirect_uri` is present, it is checked against the allowlist before credentials.
2. The user is looked up by email, which is lowercased.
3. `bcrypt.compare` runs even for an unknown email, against a dummy hash, so response timing
   doesn't reveal which accounts exist.
4. An inactive student is refused.
5. The token is signed **RS256** with `sub`/`user_id`, `role`, `university_id`,
   `iss=mrsad-mock-sis`, `aud=[mock-sis, mrsad]`, and `exp` 8 hours later.

**Every request:** `authenticate` checks two things, and never rejects a request by itself:
- an `X-Service-Key` header, compared in constant time against the SHA-256 digest of the key;
- a Bearer token, verified with `algorithms:['RS256']`, the issuer, and `audience:'mock-sis'`.

Each route then chooses its rule:

| Rule | Used by |
|---|---|
| Service key, **or** a director of the resource's university | Every §3.5 roster/data read |
| Service key, or **any** user of that university | `GET /universities/:id`, `GET /semesters` |
| Service key, a director, or the instructor themself | `GET /instructors/:id/assigned-sections` |
| Director of that university; **the service key never grants it** | All create, update, and delete endpoints |
| User JWT required. Allowed: a director of the university, or the **assigned instructor together with the service key**. Idempotent | `DELETE /sections/:id/roster/:studentId`, the only write Mrsad calls |

### 2.4 Contract details Mrsad will consume
The exact endpoint list and payload shapes are in [SIS/CLAUDE.md](../../SIS/CLAUDE.md), under
"The contract Mrsad depends on". In brief:
- Every JSON field is snake_case.
- The roster is an array of enrolled `student_id`s. Every enrollment record, including drops,
  is at `/sections/:id/enrollments`.
- Schedules use `day_of_week` values `Monday`…`Sunday` and local `HH:MM` times.
- Seeded logos are served from `/static/logos/…` with `Cross-Origin-Resource-Policy:
  cross-origin`, so the Mrsad UI can display them.

### 2.5 Dev fixture and bootstrap
- **`npm run db:seed`** creates "Demo University":
  - one semester, Fall 2026;
  - one director, two instructors, eight students;
  - CSIS222 sections A and B, which meet at the same time with the same instructor, for
    combined-session scenarios; CS401-A; CSIS290-A.
  - Emails use the reserved `.example` domain, there are no phone numbers, and every account's
    password comes from `SEED_PASSWORD`.
  - It skips if the university already exists.
- **`npm run university:create`** bootstraps a real university and its first director. The
  password comes from the `DIRECTOR_PASSWORD` environment variable.

### 2.6 SIS frontend (`SIS/frontend_sis`)
React 19 + Vite 8 + `react-router` 7, served on :5173. It calls the SIS API directly over
CORS (`VITE_SIS_API_URL`, default `http://localhost:4000`). There is no backend of its own,
and no API routes were added for it.

```mermaid
flowchart LR
  subgraph UI["SIS UI :5173"]
    LOGIN["/login — pages/Login.jsx"]
    GUARD["RequireDirector → Layout"]
    PAGES["/universities (+ semesters) · /students · /instructors<br/>/courses · /sections (schedule + roster)"]
    AUTH["auth/AuthContext (console session in sessionStorage)<br/>auth/hostedLogin.js · auth/navigation.js"]
    CLIENT["api/client.js (fetch, ApiError)"]
  end
  API["SIS API :4000"]
  RP["Relying party callback<br/>(Mrsad UI :5174, Phase 4)"]
  LOGIN --> AUTH --> CLIENT --> API
  GUARD --> PAGES --> CLIENT
  LOGIN -- "location.replace(redirect_uri#token&state)" --> RP
```

**Director console** (`/login`, then the guarded pages):
- **Sign-in:**
  - `POST /auth/login` without `redirect_uri`. A non-director is refused and no session is
    stored.
  - The token is kept in `sessionStorage`. On each load, `GET /auth/me` must return
    `role=director`, otherwise the session is cleared.
  - Any 401 from the API signs the user out.
- **Pages** (all use the Phase 1 director CRUD API):
  - **University:** name and logo URL; list, create, and edit semesters.
  - **Students:** list, create, edit (including status and password reset).
  - **Instructors:** list, create, edit, assigned sections.
  - **Courses:** list, create, edit, delete. The API's 409 is shown when sections exist.
  - **Sections:** chosen by course and semester. Create, edit (semester, name, instructor,
    room) and delete. A selected section shows its **weekly schedule** (add and remove slots)
    and its **roster** (enroll active students, drop with confirmation, re-enroll). The
    selection is kept in the URL.

**Hosted "Login with SIS"** (`/login?redirect_uri=…&state=…`), as built:
```mermaid
sequenceDiagram
  participant B as Browser
  participant UI as SIS UI /login
  participant API as SIS API
  participant RP as Relying party (redirect_uri)
  B->>UI: GET /login?redirect_uri=R&state=S
  UI->>UI: parseLoginParams: R http(s), no fragment/credentials; S present, ≤512 chars<br/>(invalid → error, no form)
  B->>UI: email + password (always asked)
  UI->>API: POST /auth/login {email, password, redirect_uri: R (verbatim)}
  API->>API: R in ALLOWED_REDIRECT_URIS? (before credentials) → 400 invalid_redirect_uri
  API-->>UI: 200 {token, user}
  UI->>B: location.replace(R + "#token=…&state=S")  (no SIS session stored)
  B->>RP: GET R   (fragment never sent to any server)
```
- **Headers** (dev and preview): `X-Frame-Options: DENY`,
  `Content-Security-Policy: frame-ancestors 'none'`, `Referrer-Policy: no-referrer`.
  Production hosting must send the same.
- **Verified against the real APIs:**
  - the token lands only in the fragment of the allowlisted URI, and the callback request
    carries no token;
  - `state` comes back unchanged;
  - the token verifies RS256 with `/auth/public-key` (`aud` includes `mrsad`);
  - the real Mrsad API accepted it on `/api/me`;
  - a non-allowlisted redirect is refused with no navigation;
  - the back button does not return to the filled-in login page.

## 3. Mrsad backend (`marsad/backend`)

### 3.1 Components and SIS integration
```mermaid
flowchart LR
  subgraph Clients
    SISUSER["University user<br/>(SIS RS256 token)"]
    ADMIN["Platform Admin<br/>(Mrsad HS256 token)"]
  end
  subgraph API["FastAPI app (single uvicorn worker, :8000)"]
    DEPS["core/deps.py guards<br/>UniversityUser · DirectorUser · PlatformAdminUser"]
    ROUTES["/api/me · /api/branding · /api/sections · /api/sync<br/>/api/admin/auth/login · /api/admin/universities[/:id][/sync]<br/>/api/health"]
    AUTH["core/auth.py<br/>verify_sis_token · verify_admin_token"]
    ID["core/identity/principal<br/>token → Principal (tenant + profile, lazy sync)"]
    ACCESS["core/identity/access.visible_sections<br/>(RBAC scoping)"]
    SYNC["core/reference/sync<br/>snapshot → one locked transaction"]
    BRAND["features/identity/branding<br/>(TTL cache, stale on outage)"]
    TENANT["features/admin/tenants<br/>(onboarding)"]
    PERIODIC["core/reference/periodic_sync<br/>(lifespan task)"]
    SISC["core/sis_client.py<br/>THE ONLY SIS I/O"]
  end
  DB[("mrsad-db :5434<br/>pgvector")]
  SISAPI["Mock SIS API :4000"]

  SISUSER --> DEPS
  ADMIN --> DEPS
  DEPS --> AUTH --> SISC
  DEPS --> ID --> SYNC
  ROUTES --> ACCESS --> DB
  ROUTES --> BRAND --> SISC
  ROUTES --> TENANT --> SYNC
  PERIODIC --> SYNC
  SYNC --> SISC
  SYNC --> DB
  ID --> DB
  SISC -- "X-Service-Key; §3.5 reads, /auth/public-key, /auth/me<br/>(+ drop_enrollment: implemented, first used in Phase 7)" --> SISAPI
```

- **`create_app(settings, sis_transport=?, run_background_tasks=?)`** builds everything and
  stores it on `app.state`:
  - the database engine and sessionmaker, `SISClient`, `SyncService`, `BrandingService`;
  - the admin login rate limiter, and a dummy bcrypt hash used to equalize login timing.
- **Lifespan:**
  - starts `run_periodic_sync`, which syncs every active tenant immediately and then every
    `SIS_SYNC_INTERVAL_MINUTES`; `0` disables it;
  - closes the SIS client and the database pool on shutdown.
- **`uvicorn app.main:app`** works through a lazy module `__getattr__`, so importing
  `app.main` (for example in tests) needs no environment.

### 3.2 Authentication as implemented
| Caller | Token | Verified by | Accepted on |
|---|---|---|---|
| Director / instructor / student | SIS JWT, **RS256**, `iss=mrsad-mock-sis`, `aud` must contain `mrsad`; requires `exp`, `iat`, `sub`, and `sub == user_id`; role must be one of the three | `verify_sis_token` with the SIS public key. The key is cached for its TTL, refetched **once** on a signature failure (rate-limited), and the cached key is kept during an outage | `/api/me`, `/api/branding`, `/api/sections`, `/api/sync` |
| Platform Admin | Mrsad JWT, **HS256** (`ADMIN_JWT_SECRET`), `iss=mrsad`, `aud=mrsad-platform-admin`, `scope=platform_admin` | `verify_admin_token`, plus a check that the admin still exists | `/api/admin/*` only |

- **Wrong token type:** either guard answers **401** for the other token type, for a missing
  token, and for alg-confusion or forged tokens. All of these are tested, including against the
  real SIS.
- **Resolving a SIS user:**
  1. The university must be onboarded and active; otherwise **403
     `university_not_onboarded`**.
  2. Directors need nothing more.
  3. Students and instructors are looked up by `sis_user_id`. If none is found, **one lazy
     sync** runs and the lookup is retried; still missing gives **403 `profile_not_found`**.
  4. An inactive student gets **403 `account_inactive`**.
- **Scoping (`visible_sections`):**
  - director: every section in the university;
  - instructor: `instructor_assignments`;
  - student: enrolled sections only.
- **Platform Admin login (`POST /api/admin/auth/login`):**
  - bcrypt runs in a threadpool, and always runs (against the dummy hash for unknown emails);
  - there is a sliding-window limit per client IP + email (default 5 failures in 300 s → 429
    with `Retry-After`);
  - the first admin is created with `python -m app.cli create-platform-admin`, and there are no
    default credentials.

### 3.2a The one-page login (added 2026-11-07, the team's decision)
Spec §4.1.2 asked for two buttons and for Mrsad never to see a university password: the redirect to
the SIS's hosted page (§4.1). On the team's explicit decision, everybody now signs in on Mrsad's own
page, and Mrsad's backend signs university users in at the SIS in the background.

**The sequence** (`POST /api/auth/login`, `features/identity`):
1. The browser sends `{identifier, password}`. The password is typed into
   `features/auth/components/LoginForm.jsx` and cleared from the component the moment it is sent.
2. Two limiters count the attempt as it arrives, per identifier and per client address. Over either:
   **429** `too_many_attempts` with `Retry-After`.
3. The identifier is trimmed and lower-cased. Anything that cannot be an email address is refused:
   both account stores use email, and no usernames exist.
4. **A local Platform Admin** with that email: bcrypt against the stored hash; success gives the
   existing HS256 admin token. **The SIS is never called; the admin password never leaves Mrsad.**
5. **Anyone else:** one bcrypt check against the dummy hash (the same local work), then
   `SISLoginClient.login` (`core/sis_client/login_client.py`) calls the SIS's documented
   `POST /auth/login` (spec §3.4) server to server, with the SIS timeout. The SIS returns the same
   RS256 token its hosted page returns.
6. The token is checked with the unchanged `verify_sis_token` and returned as
   `{kind: "sis", access_token, token_type, expires_in}`. The browser keeps the session exactly as
   before (`sessionStorage`, `mrsad.session`), and `/api/me` resolves the tenant and profile as before.
7. **Every refusal** (wrong password, unknown account, a student the SIS marks inactive, input no
   account can have) is the same **401** `invalid_credentials`, after the same local work and no
   sooner than `LOGIN_FAILURE_MIN_SECONDS`. The SIS unreachable: **503** `sis_unavailable`; a malformed
   SIS answer: **502**. Neither counts against the limits.

**Settings:** `LOGIN_MAX_FAILURES_PER_IDENTIFIER` (5), `LOGIN_MAX_FAILURES_PER_CLIENT` (30),
`LOGIN_WINDOW_SECONDS` (900), `LOGIN_FAILURE_MIN_SECONDS` (1.0). The limiters are in-process (single
worker, like the others). A success resets the identifier's count and gives only its own attempt back
to the address, because a classroom can share one address behind the university's NAT.

**Proved on a throwaway stack (2026-11-07).** Each role signed in through the old redirect (before)
and through the new form (after), and the token each browser kept was decoded. Names and non-secret
values only; the signature was never printed:

| Role | Claims | `iss` | `aud` | `role` / `scope` | lifetime | storage |
|---|---|---|---|---|---|---|
| director, instructor, student (before = after) | `aud exp iat iss role sub university_id user_id`, `sub == user_id` | `mrsad-mock-sis` | `["mock-sis", "mrsad"]` | their role | 28,800 s | `sessionStorage` key `mrsad.session` only |
| Platform Admin (before = after) | `aud exp iat iss scope sub` | `mrsad` | `mrsad-platform-admin` | `platform_admin` | 28,800 s | the same |

Neither password appeared in any service log or in a dump of the Mrsad database, before or after.


**Security notes for the supervisor**
- **What changed.** The password of a director, instructor or student is now typed on Mrsad's page
  and passes through Mrsad's backend once, on its way to the SIS.
- **What Mrsad does with it.** It uses it for that single request and drops it. It is a `SecretStr`
  from the request model to the one place it is unwrapped, and it is never written to the database,
  a file, a log line, an error body, an exception or the browser's storage; request bodies are never
  logged. Tests check every one of these, and a search of every log and of a dump of the database after
  the real run found no copy.
- **What Mrsad does not do.** Store, hash, cache or forward the password anywhere else; send a
  Platform Admin's password to the SIS; change how tokens are verified (`core/auth/tokens.py` is
  byte-for-byte as before).
- **The protections.** One generic 401 with equal work and a minimum time, so nobody can learn who
  exists, who is a local admin or who is a SIS user. Limits per identifier and per address, counted
  as attempts arrive, because the SIS has none of its own. HTTPS in production, as for every request.
  The form clears the password the moment it is sent.
- **Why the redirect was the more secure design.** With the redirect, a university password was
  typed only on the SIS's own page and Mrsad never saw it: a compromised Mrsad (its server, its logs,
  a malicious deployment) could not capture passwords, and the SIS kept full control of the login
  (lockout, and later MFA). With the one page, Mrsad's backend is in the password's path. A
  compromised Mrsad could capture passwords as people sign in, users learn to type their university
  password into a page that is not the SIS, and any future SIS-side protection (MFA, CAPTCHA) needs
  Mrsad's help. The team accepted this trade for a single sign-in page.

### 3.3 Database (migration `ac018e9d954b`, 23 tables + `alembic_version`)
```mermaid
erDiagram
  platform_admins ||--o{ universities : onboards
  universities ||--o{ semesters : ""
  universities ||--o{ students : ""
  universities ||--o{ instructors : ""
  universities ||--o{ courses : ""
  universities ||--o{ course_sections : ""
  courses ||--o{ course_sections : ""
  semesters ||--o{ course_sections : ""
  instructors |o--o{ course_sections : "primary instructor"
  course_sections ||--o{ section_schedule : "weekly slots"
  instructors ||--o{ instructor_assignments : ""
  course_sections ||--o{ instructor_assignments : ""
  course_sections ||--o{ section_enrollments : "roster"
  students ||--o{ section_enrollments : "enrolled|dropped"
  students ||--o{ face_embeddings : "Vector(512) + model_version"
  course_sections ||--o{ adhoc_attendance_sessions : ""
  courses ||--o{ attendance_sessions : "section_ids[]"
  attendance_sessions ||--o{ attendance : ""
  universities ||--o{ exam_sessions : "course_section_ids[]"
  exam_sessions ||--o{ exam_pre_attendance : ""
  exam_sessions ||--o{ proctoring_events : ""
  exam_sessions ||--o{ camera_tokens : ""
  courses ||--o| absence_automation_config : ""
  students ||--o{ absence_automation_state : "per course+semester"
  students ||--o{ drop_decision_prompts : ""
  courses ||--o{ notifications_log : ""
```

- **Synced from the SIS:**
  - `universities` (name cache, timezone, sync status and error)
  - `semesters`, `students`, `instructors`, `courses`, `course_sections`
  - `section_schedule`, `instructor_assignments`, `section_enrollments`
- **Owned by Mrsad; tables exist, services come in later phases:**
  - `platform_admins` (used in Phase 3)
  - `face_embeddings`, with an HNSW `vector_cosine_ops` index
  - `adhoc_attendance_sessions`, `attendance_sessions`, `attendance`
  - `exam_sessions`, `exam_pre_attendance`, `proctoring_events`, `camera_tokens`
  - `absence_automation_config`, `absence_automation_state`, `drop_decision_prompts`
  - `notifications_log`, `manual_override_log`
- **Invariants enforced by the database:**
  - `ck_attendance_ai_mark_has_confidence`: `marked_by <> 'ai' OR confidence IS NOT NULL`.
  - `ck_proctoring_events_reviewer_recorded`: an event is reviewed if and only if `reviewed_by`
    is set.
  - `uq_drop_decision_prompts_open`: a partial unique index allowing one open (`pending` or
    `sis_failed`) prompt per student + course + semester.
  - `ck_absence_automation_config_drop_after_warning`, plus positive thresholds.
  - End-after-start checks on schedules and sessions; `unique(dedupe_key)` on
    `notifications_log`.
  - Enums are VARCHAR + CHECK. `sis_*_id` values are opaque strings, unique per university.

**Startup refuses a database behind the code** (`app/core/migrations.py`, 2026-10-07). Before
anything touches the database, the lifespan compares the database's Alembic revision with the
newest migration in `alembic/versions`, through Alembic's own API. If the database is behind (or
never migrated), the API logs one line naming the command to run and exits. If it is at a
revision this code does not know, it only warns. Tests skip the check: `run_background_tasks` is
off there, and conftest migrates `mrsad_test` first.

### 3.4 Sync as implemented
1. **Fetch:** `fetch_snapshot` reads, through `sis_client`:
   - university, semesters, students, instructors, courses;
   - then concurrently (bounded): the sections of each course, the schedule and roster of each
     section, and the assigned sections of each instructor.
   - The first SIS failure cancels the remaining calls.
2. **Apply:** `apply_snapshot` runs in one transaction with
   `SELECT … FOR UPDATE` on the university row. Each group is flushed before the next, so
   parents are always inserted before children:
   1. upsert semesters, then students and instructors, then courses, then sections;
   2. mirror schedules and assignments exactly;
   3. update enrollments: roster present → `enrolled` (re-enrolling a dropped student); missing
      → `dropped` with `dropped_at` set, never deleted;
   4. set `last_synced_at` and `status=ok`.
3. **On failure:** rollback. The university row gets `status=failed`, the error text, and
   `last_sync_attempt_at`; the previous successful data and `last_synced_at` are kept. The API
   answers **502** (`sis_unavailable`, `sis_error`, or `sis_contract_error`) with the result in
   `details`.
4. **Triggers:**
   - onboarding (`POST /api/admin/universities`, which works even if the SIS is down);
   - admin `POST /api/admin/universities/:id/sync`;
   - director `POST /api/sync`;
   - the lifespan periodic task;
   - a lazy sync for unknown users (at most once per `SIS_LAZY_SYNC_MIN_INTERVAL_SECONDS`).
   - Concurrent syncs of one university are serialized by a per-tenant lock.

### 3.5 Other endpoints
- **`GET /api/branding`** returns `{university_id, name, logo_url}`, fetched live from the SIS
  with a TTL cache (`BRANDING_CACHE_SECONDS`). During an outage the last SIS value is served;
  with no cached value it returns 503.
- **`GET /api/health`** returns `{status: ok|degraded|error, checks: {database, sis,
  face_recognition, email, whatsapp}}`: 200 unless the database is down (then 503). `email` and
  `whatsapp` are `configured` or `not_configured` — readiness only, never the setting names —
  and they never degrade `status`, because the platform works without them (the letters are
  recorded as failed).
- **Errors** everywhere use `{"error": {"code", "message", "details"?}}`. Request validation
  errors return 422 with a `path` for each field.

### 3.6 Verified behavior (Phase 3)
See PROGRESS.md "Checks performed (Phase 3)". Highlights: a real SIS token works on `/api/me`
for all three roles; onboarding synced exactly the SIS seed; each token type is refused on the
other route type; SIS outage behavior is as described in §3.4 and §3.5; and migrations apply,
roll back, and re-apply on a fresh database.

### 3.7 Scheduling (`features/scheduling/`: `service.py`, `routes.py`)

Spec §4.11: the instructor never picks a course. Mrsad works out what is happening from the
synced timetable plus ad-hoc sessions.

- **Time.** `section_schedule` holds local wall-clock times. They are read in the tenant
  university's IANA timezone and converted to UTC instants, so "today" is the university's
  calendar day, not the server's. Every service function takes `now` as an argument; only the
  route handlers read the clock, which is what makes the frozen-clock tests possible (D-UI-2).
- **Visibility** comes from `core/identity/access.visible_sections`: a director sees the whole
  university, an instructor their assigned sections, a student the sections they are enrolled in.
- **Semester bounds.** Only a semester whose date range contains the day contributes sessions, so
  a schedule row does not leak into the semester break.
- **Combined sessions.** Sections of the same course meeting at the same time with the same
  instructor become **one** session carrying several sections (spec §4.4); `_CombinedSlot` does
  the grouping. Attendance will still be recorded per section in Phase 6.
- **Endpoints** (all under the SIS-token guard):
  - `GET /api/dashboard/today` — today's sessions that have **not finished**. A session leaves
    the list the moment it ends; a day with nothing scheduled returns an empty list.
  - `GET /api/attendance/current` — the single session covering `now`, plus a count of any
    others that overlap, or `null`. Instructors and directors only.
  - `GET/POST/DELETE /api/adhoc-sessions` — extra sessions outside the SIS timetable
    (spec §4.11 B). They live only in Mrsad and are never written back to the SIS. Creating one
    needs a section the caller can see, a date that is not in the past
    (`date_in_past`), an end after the start, and an instructor on the section
    (`section_has_no_instructor`).
    Removing one in which attendance has already been taken is refused with 409
    `attendance_taken` (added 2026-11-05): its attendance session, and any absence it
    finalized, are kept. Until then this crashed with a 500 that the page showed as "Cannot
    reach the Mrsad API".

## 4. Mrsad frontend (`marsad/frontend`)

React 19 · Vite 8 · `react-router` 7 · TanStack Query 5, on :5174, talking to the Mrsad API
over CORS (`VITE_MRSAD_API_URL`). No UI framework: plain CSS with design tokens.

```mermaid
flowchart LR
  HOME["/ Home — two buttons"]
  SIS["SIS hosted login :5173"]
  CB["/auth/callback<br/>check state · strip fragment"]
  SHELL["Shell = Header (live logo · 5 nav) + Footer"]
  PAGES["/dashboard · /attendance<br/>/proctoring · /reports · /help"]
  ADMIN["/admin — Platform Admin console<br/>(separate surface)"]
  API["Mrsad API :8000"]
  HOME -- "redirect_uri + state" --> SIS
  SIS -- "#token & state" --> CB --> SHELL --> PAGES --> API
  HOME --> ADMIN --> API
```

### 4.1 "Login with SIS" — Mrsad's half of §6.2
`shared/auth/sisLogin.js` generates a `state` nonce (`crypto.randomUUID`), stores it in
`sessionStorage`, and sends the browser to `SIS_LOGIN_URL?redirect_uri=<origin>/auth/callback&state=…`.
On the way back it checks the returned state against the stored one, **consumes the nonce**,
and hands back the token; `/auth/callback` then strips the fragment with
`history.replaceState` before anything else happens, so the token never stays in the address
bar or in `document.referrer`. A callback with a missing token, a missing state, or a state
that does not match is refused with a plain message and no session is stored (D-UI-1). The
verdict is memoised per hash so React's double-invocation cannot consume the nonce twice.

The token only *appears* valid at this point; `GET /api/me` is what actually verifies it. A 401
from any API call clears the session and returns the user to the home page.

**Since 2026-11-07 this redirect is no longer used:** the one-page login (§3.2a) replaced it.
`sisLogin.js`, `AuthCallback.jsx` and the separate admin page are in `marsad/_cleanup_trash/`;
`/auth/callback` and `/admin/login` lead to the sign-in form, so old bookmarks still work.

### 4.2 Shell
- **Header** (spec §7), modelled on the dashboard reference: the university logo from
  `GET /api/branding` — fetched live through the Mrsad API from the SIS, **never hardcoded**,
  with the university's name as the fallback — then exactly five nav items (Dashboard,
  Attendance, Proctoring, Reports, Help), then a light/dark icon, the signed-in person, and a
  plain-text Sign out. It sits on the same ground as the page, separated by one rule; the current
  page is marked by a rule in the accent colour that sits on that line, and nav weight never changes, so nothing
  shifts sideways between pages.
- **The header shares the page's column.** Its contents use the same `--content-max` and
  `--gutter` tokens as `main.content`, so the logo lines up with the page title and Sign out
  with the content's right edge — measured at 0px off, with all items on one vertical centre. Only
  the bar's ground and rule run edge to edge.
- **The user menu** (`shared/components/UserMenu.jsx`) is the signed-in person's initials avatar and
  name. For a director it opens onto Face enrollment, Absence automation and Notifications; for an
  instructor, Notifications; a **student gets a plain identity, not a menu that opens onto
  nothing**. That is where spec §7 and D-UI-7 always put these tools, and it is what keeps the
  header calm: three always-visible links per role had crowded out the things everybody uses. It
  closes on Escape (returning focus to its button), on an outside click, on tabbing away, and on
  choosing a page. The initials avatar is used because the SIS stores no photo.
- **Footer on every page**, including the admin console, centred (`Mrsad v0.1.0 · Help`).
- The same five items show for every role; each page scopes its own content.
- **Narrow screens.** Five nav items plus the account controls need about 900px on one row
  (measured: the single row overflowed the page between roughly 760 and 900px), so at 900px and
  below the logo and account controls share the top row and the nav gets a row of its own. All five
  items fit down to 360px; at 320px that row scrolls sideways.

### 4.3 Pages
- **Sign-in** (`/` and `/admin/login`, `shared/components/LoginLayout.jsx`): the Mrsad logo, a title,
  one line saying what to do, and the two entry points spec §4.1.2 requires. "Login with SIS" is
  the page's single call to action, in the accent colour (a white button on the dark theme,
  black on the light). "Login as Admin" is a plain underlined link
  below it, because it serves a handful of platform administrators rather than everybody who
  opens the page; it is still a real `<button>` element, since the spec names it as one of the
  two buttons. A light/dark switch sits in the corner (`shared/components/ThemeToggle.jsx`), since a signed-out
  visitor has no header to find it in. The admin sign-in shares the frame but keeps the `.admin`
  palette, so the two surfaces stay visibly different.
- **Dashboard**: a large greeting ("Good morning, {full name}.") and today's unfinished sessions
  as cards — course, time, sections, rooms, instructor, and an "In progress" pill. **A day with
  nothing scheduled renders nothing at all**: no "Today" heading, no placeholder card, no "you
  have no sessions" line. Where the reference image implies a placeholder, the spec wins
  (D-UI-3).
- **Attendance**: the auto-detected current session, or "There is no session scheduled right
  now." **There is no course picker anywhere on the page.** The live camera, review and Finalize
  screen is described in §6. Instructors and directors can add and remove extra sessions for
  sections they teach; students are told attendance is automatic.
- **Face enrollment** (director only), reached from the user menu rather than the nav; see §5.6.
- **Proctoring** (§8) and **Reports** (§9) are built. Proctoring also lists **ended exams whose
  flags are not all reviewed** (§8.6), so a flag is never left without a page to review it on.
- **Help** (`features/help/pages/HelpPage.jsx`, spec §4.12) is written per role and shows each person only their
  own topics. Instructors get signing in, the dashboard, taking attendance, extra sessions,
  exams, extra room cameras, warnings and drop decisions, notifications, reports, privacy and
  troubleshooting; directors get all of that plus face enrollment and the thresholds; students
  get signing in, what happens to their attendance, the messages they may receive, their own
  record, privacy and troubleshooting. Every statement describes built behaviour, and the
  durations and defaults it quotes are the configured ones. The tests pin the parts the
  invariants depend on: Finalize is what creates an absence, a drop goes to the SIS first, a
  drop decision is never emailed, a flag is not a conclusion, and none of "cheat", "violation"
  or "caught" appears anywhere (D-UI-8).
- **Platform Admin console** (`/admin`): its own surface — dark header, no university nav, no
  university logo — because it is a different role with a different scope. It lists universities
  and onboards one by SIS id and timezone, syncs on demand, and activates or deactivates.
  Signing out lands on the home page (D-UI-5). A SIS session cannot reach it and an admin
  session cannot reach the university app.

### 4.4 Styling and headers
`src/tokens.css` holds the design tokens taken from
[dashboard_design_reference.png](../frontend/docs/dashboard_design_reference.png): off-white
ground, white cards with a thin warm-grey border and a 16 px radius, small uppercase labels,
an accent that is black on the light theme and white on the dark one (the team's choice over the
reference's teal), pale green status pills, and the self-hosted Jost font — with a full dark
palette behind `[data-theme="dark"]`. The `.admin` class overrides the header for the admin
console.

**The university logo** arrives from the SIS as an arbitrary file, and the dev one
(`uob.webp`) is a 543×543 *opaque* WebP: a circular emblem on a white square, with no alpha
channel. On a dark header that white square showed as a tile. `BrandLogo` reads the image's shape
once it has loaded and applies the right fix in CSS, never altering the file:

- **square** (an emblem or badge) → clipped to a circle, which removes the white corners cleanly in
  both themes. Compared on the real file against a white-to-transparent SVG filter, the clip was
  crisp; the filter left a ragged edge, so it was rejected;
- **anything else** (a wordmark) → unclipped, with a small light plate in dark mode so it reads as
  a deliberate badge rather than a mistake;
- on the light header, `mix-blend-mode: multiply` lets an opaque white ground vanish.

A transparent PNG or SVG from the SIS would be the sturdier fix at the source.

**The Mrsad logo** (`marsad/public/images/logo.png`) is opaque black ink on an opaque white
ground, so on its own it would show as a white tile on the dark theme. Rather than edit the asset,
`.login-logo` blends it into the page: `mix-blend-mode: multiply` drops the white on the light
theme, and on the dark theme the image is inverted first and then `screen`ed, which drops the
black. It follows the theme switch live and was verified pixel-exact in both themes. The logo is
Mrsad's own mark, used only before sign-in; once signed in the header shows the **university's**
logo, fetched from the SIS as before. Vite serves `marsad/public` (`publicDir: '../public'`)
because `frontend/public` does not exist, so the file has one home and no copy.

The theme is applied in a layout effect, before first paint, so a dark sign-in page does not flash
light. The Vite dev and preview servers send `X-Frame-Options: DENY`,
`Content-Security-Policy: frame-ancestors 'none'` and `Referrer-Policy: no-referrer`. A
production build is plain files, so `frontend/nginx.conf` sends the same headers (and a
few more) in production — see §10.4.

### 4.5 Verified behavior (Phase 4)
See PROGRESS.md "Checks performed (Phase 4)". *(Phase 10 folded this test into
`e2e/full-chain.spec.js`, §10.6; what follows is what it checked at the time.)* The Playwright
test `e2e/login-and-dashboard.spec.js` ran the whole chain against both real backends: onboard a
university as Platform Admin → sign in through the SIS's hosted login → land on the Mrsad
dashboard with the SIS-sourced logo → create an extra session → see it auto-detected on
Attendance and listed on the dashboard. It derives the university name, logo URL and instructor
name from the SIS at runtime rather than hardcoding them (D-TEST-2), and it only runs against a
disposable database (`E2E_ALLOW_MUTATIONS=1`).

### 4.6 Code layout (since 2026-10-26)
The frontend's folders follow the frontend of the team's reference repository
([FRONTEND_STRUCTURE_PLAN.md](FRONTEND_STRUCTURE_PLAN.md)); how to work in them is
[FRONTEND.md](FRONTEND.md). In short: `src/main.jsx` mounts the providers, `src/App.jsx` is the
route map, `src/App.css` and `src/tokens.css` are the global styles, and `src/app/queryClient.js` is
the app-wide store. `src/shared/` holds `api/` (`config.js`, `http.js`, `ws.js`, `sections.js`),
`auth/`, `components/` (the shell, header, footer, menus, small UI pieces), `hooks/` and
`navigation/` (the five header items), and imports no feature. Each `src/features/<area>/` has
`pages/` (`<Name>Page.jsx`, one component each), `components/`, `hooks/`,
`services/<area>.service.js` (its API calls) and `utils/`, as it needs them, with each test beside
the module it tests. The move changed no behaviour: the same 235 unit tests and both end-to-end
suites pass, and the built CSS is byte-identical (PROGRESS.md, 2026-10-26).

## 5. Face recognition (`marsad/ML`, `app/core/inference.py`, `app/features/enrollment/`)

Inference only. Nothing in the running system trains anything.

```mermaid
flowchart LR
  UI["Enrollment page<br/>(director, camera)"]
  API["POST /students/:id/face-enrollment<br/>photos held in memory"]
  POOL["InferencePool<br/>spawn ProcessPoolExecutor"]
  W["worker process<br/>MTCNN + embedder loaded once"]
  DB[("face_embeddings<br/>VECTOR(512) + model_version")]
  UI -- "multipart JPEG" --> API --> POOL --> W
  W -- "512-d vectors" --> API --> DB
  API -. "bytes dropped" .-> X["nothing written"]
```

### 5.1 The `mrsad_ml` package (`ML/mrsad_ml/`)
Installed into the backend's virtualenv with `pip install -e ../ML`. It knows nothing about
HTTP or the database, so it is testable on its own.

- **`recognition/embedder.py`** builds `InceptionResnetV1(pretrained=None, classify=False)`,
  loads the checkpoint with `weights_only=True`, drops **only** the two `logits.*` keys, and
  calls `load_state_dict(strict=True)` (D-ML-1). Any other missing, extra or mis-shaped key
  raises `ModelUnavailableError`. It runs under `torch.inference_mode()`, normalises inputs as
  `(x/255 − 0.5) / 0.5` to match training exactly, and returns L2-normalised 512-d vectors, so
  a dot product is a cosine similarity. `model_version` is the checkpoint file's SHA-256
  (D-ML-6). The same class loads **stock VGGFace2**, which is the model actually in use
  (D-ML-7); its weights come from torch's cache and it refuses to run if that cache file cannot
  be hashed, because a placeholder `model_version` would break the guarantee below.
- **`recognition/face_detector.py`** wraps facenet-pytorch's MTCNN (weights ship inside the
  package, so it works offline). `post_process=False` is deliberate: facenet's own
  standardisation divides by 128 where training divided by 127.5, so the detector returns raw
  0–255 crops and the embedder does the one normalisation that exists in this codebase.
  Detections below `MTCNN_MIN_PROBABILITY` or `MTCNN_MIN_FACE_SIZE` are discarded.
- **`recognition/matcher.py`** is the accept / review / reject rule and nothing else — no
  database, no model (D-ML-5). `>= MATCH_ACCEPT` **and** clear of the runner-up by
  `MATCH_MARGIN` is an automatic mark; `>= MATCH_REVIEW` is a suggestion a human confirms;
  below that is nothing. Two students scoring nearly the same go to review even when both clear
  accept, because a score that is high for two people is not evidence for either.

### 5.2 Serving (`app/core/inference.py`)
A `ProcessPoolExecutor` with the **spawn** start method (D-ML-3), whose initialiser loads the
detector and embedder **once per worker process**. Workers are stateless: bytes in, vectors out.
Every decision — identity, consistency, what gets written — stays in the API process.

- The pool is started in the lifespan when `INFERENCE_WARMUP` is set, so a missing or mismatched
  checkpoint is discovered at startup rather than during somebody's first enrollment. A failure
  is logged and leaves ML answering **503 with the reason**; the rest of the platform runs.
- `GET /api/health` reports `face_recognition` as `ready`, `not_started` (not loaded yet),
  `not_configured` (a fine-tuned checkpoint was asked for with no path — the state of a fresh
  clone) or `unavailable` (loading failed).
- Once the models are up, startup also counts embeddings made by a **different** model version
  and warns, naming how many students must be enrolled again (§5.7).
- The pool is shut down in the lifespan; no worker processes are left behind.

### 5.3 Biometric enrollment (spec §4.3)
`POST /api/students/:id/face-enrollment`, **director only**, multipart, 3–5 photos.

1. Non-images, empty files and oversized files are refused **before** any inference runs.
2. Each photo must contain **exactly one** face. Zero or several is refused, naming the photo by
   **index** — never by content.
3. Every **pair** of photos must agree by at least `ENROLL_CONSISTENCY`; the weakest pair
   decides, not the average, so one photo of a different person cannot hide behind good ones
   (D-ML-8). A batch that fails is refused **entirely** — a partial save would attach somebody
   else's face to a student permanently.
4. The vectors are stored with the `model_version` that produced them. **The image bytes are
   dropped.** `face_embeddings` has five columns — `id`, `created_at`, `student_id`,
   `embedding`, `model_version` — and there is nowhere for an image to go.

Re-enrolling replaces the previous vectors; `DELETE` removes a student's biometric data, and
deleting a student cascades to it.

`POST /students/:id/face-enrollment/verify` takes one fresh capture and matches it against the
**whole university**, not just the student being checked (D-ML-9), so a capture that looks more
like somebody else is reported rather than quietly confirmed.

### 5.4 Identity search (`app/features/enrollment/recognition.py`)
One ORM query using `Vector.cosine_distance()`, grouped so each student contributes their
**best** photo, always filtered by university, by active status, and by `model_version` —
embeddings from different checkpoints are never compared, because a cosine similarity between
two different embedding spaces is a meaningless number that still looks confident. An optional
`student_ids` filter narrows the search to a section roster, which is how Phase 6 will use it.
The `GROUP BY` means the HNSW index cannot serve this query; that is deliberate at roster size,
where exact search is fast and always right.

### 5.5 Changing the model invalidates every embedding (D-ML-12)

`model_version` is what keeps two models' vectors apart, and `best_per_student` filters on it.
So after a checkpoint change the old embeddings do not produce **wrong** matches — they produce
**no** matches, which is the quieter and more dangerous failure: a student looks enrolled and is
simply never recognised. Three things make it loud instead:

- the API logs a warning at startup naming how many students hold stale embeddings;
- `GET /api/students` returns `stale_students` alongside each student's `matches_current_model`;
- the enrollment page shows a banner telling the director to re-enroll them.

Verified live: a student left on the previous checkpoint came back `reject` with the only
candidate at −0.063, the startup warning fired, and the count appeared in the API and the UI.

### 5.6 Models and measurements
- **`ML/senior.ipynb`** is the team's Colab training record: `InceptionResnetV1` (VGGFace2) plus
  an ArcFace head, fine-tuned on 250 CASIA-WebFace identities. It is not modified by app work.
- **`ML/finetuned_facenet_arcface_final.pth`** is a bare backbone `state_dict` (716 tensors,
  including VGGFace2's `logits.*` head). Gitignored, so it is absent from a fresh clone.
- **`ML/evaluation/evaluate_lfw_aligned.py`** re-ran the standard LFW 10-fold protocol through
  this exact pipeline, with real MTCNN alignment. Results in
  [ML_EVALUATION.md](ML_EVALUATION.md): fine-tuned **92.18% ± 0.86%**, stock VGGFace2
  **96.93% ± 0.62%**. **The team chose stock (D-ML-7)**, so
  `FACE_CHECKPOINT_SOURCE=vggface2` with its own thresholds (0.47 / 0.39). The fine-tuned
  checkpoint stays supported and documented, so the decision is reversible.
- **Training happens only on Colab.** This machine has no usable GPU, so no session trains,
  fine-tunes or re-runs the notebook here (D-ML-13); a model change means handing the team a
  Colab notebook and waiting for the weights.
- **Original design diagram:** [architecture/system-architecture.png](architecture/system-architecture.png).
  One refinement from the Phase 0 decisions: frames come from browser camera pages over a
  WebSocket.

### 5.7 The enrollment UI (`frontend/src/features/enrollment/pages/EnrollmentPage.jsx`)
Reached from the director's user menu, not the navigation bar, which the spec fixes at five
items for every role (D-UI-7). It captures stills from `getUserMedia` (`shared/hooks/useCamera.js`),
shows them as thumbnails, and posts them as multipart; a file picker covers machines with no
camera. The page states plainly that the signature is stored and the image is not. A camera
that cannot start says why — permission, or the HTTPS/localhost requirement — instead of showing
a dead rectangle. Switching student remounts the panel, so captures of one person can never be
submitted for another.

### 5.8 The `mrsad_ml` layers, and what was measured (added 2026-10-14)
*The full record, with every experiment kept or rejected and its numbers, is
[ML_PIPELINE.md](ML_PIPELINE.md). The file names in §5.1 predate this layout.*

```
ML/mrsad_ml/
  __init__.py     the one public surface; model-backed names load lazily (no torch in the API)
  config/         every threshold, duration and model name as typed settings
  protocols.py    FaceDetector, Embedder, Matcher, ObjectDetector
  detection/      faces.py (MtcnnFaceDetector, with landmarks), objects.py (YoloObjectDetector)
  embedding/      facenet.py (FaceEmbedder), versions.py (derived_version), tta.py (an option)
  alignment/      five-point alignment (an option, measured worse on LFW)
  quality/        enrollment photo quality: measurements, verdict, reasons
  matching/       decision.py (accept/review/reject), confirmation.py (K-of-T), scoring.py
  proctoring/     events, geometry, seats, tracker, rules, checks (the per-seat checks), watcher
  pipelines/      recognition.py, proctoring.py (composition only, typed results)
  loader.py       ModelLoader: each model built once per worker, lazily, logged
  evaluation/     metrics for ML/evaluation/ (never imported by the API)
```

- **The backend imports only `from mrsad_ml import ...`.** `app/core/inference.py` builds a
  `ModelLoader` from the settings; since 2026-10-14 `main.py` also hands it the `YOLO_*`
  settings, which until then never reached the worker (it used the same values as defaults).
- **The per-seat checks** are `mrsad_ml.seat_observations` (`proctoring/checks.py`), called by
  `features/proctoring/live.py` and by the evaluation harness, so what is scored is what runs.
- **Scoring a student** (§5.4): `best_per_student` takes `combine`, the `MATCH_COMBINE` setting —
  `max` (the best photo; the default), `mean` or `centroid` — and a test pins the pgvector query
  to `mrsad_ml.student_score`.
- **Enrollment quality gate** (`ENROLL_QUALITY_GATE`, off): the worker measures the one face in
  each photo (sharpness, brightness, contrast, size, turn, tilt, detector confidence) against
  `QualityConfig`, and enrollment refuses a poor photo by index with what to do
  (`poor_quality`), as it refuses a photo with no face.
- **Measured, worth knowing:** `MATCH_ACCEPT` 0.47 is a false-accept rate of 0.48% per
  comparison on 12.4 million LFW impostor pairs, not 0.1%. Against a 30-student roster, 16% of
  unknown faces are auto-accepted as somebody, and 30 of 100 outsiders got a student marked
  within 60 s. `MATCH_COMBINE=mean` halves both at a small genuine cost (ML_PIPELINE.md §5.1).
- **How to measure:** `ML/evaluation/recognition_benchmark.py`, `quality_benchmark.py`,
  `proctoring_benchmark.py` (labelled clips) and `derive_alignment_template.py`; caches live in
  `~/.cache/mrsad_eval`, outside the repository.

### 5.9 One face, one identity; finding a student (added 2026-10-14)
**The bug it fixes.** Enrollment only checked a batch against itself, so the very photos already
enrolled for one student could be enrolled again for another (a different name and ID). Now
`enroll_student` (`features/enrollment/service.py`, the only code that writes a face — no bulk
upload, SIS photo sync or admin edit exists) runs a duplicate check (`duplicates.py`) after the
batch's own checks and before anything is saved, in the same transaction as the save:

1. it takes the university's enrollment lock — `pg_advisory_xact_lock(namespace, university)`,
   through the ORM — so two directors enrolling one face at once queue, and the second sees the
   first one's rows (a test proves it; with the lock removed, both are accepted);
2. it compares every new photo with every **other** student of the **same university** enrolled
   under the **same model version** (inactive students included: a re-admitted person under a new
   record is still one face), using the recognition search itself (`best_per_student`, each
   student's best photo);
3. it sorts the matches into tiers (`mrsad_ml.duplicate_tier`):

| Tier | When | Setting | What happens |
|---|---|---|---|
| 1 same photo | the identical file (its SHA-256), or similarity ≥ 0.97 | `DUPLICATE_SAME_IMAGE_SIMILARITY` | 409 `duplicate_face`; only "use a different photo" |
| 2 likely the same person | ≥ `DUPLICATE_LIKELY_SIMILARITY` (unset: `MATCH_ACCEPT`) | | 409 `duplicate_face`; a director may confirm they are different people (twins) with a written reason |
| 3 possible match | ≥ `DUPLICATE_POSSIBLE_SIMILARITY` (unset: `MATCH_REVIEW`) | | 409 `possible_duplicate_face` until the director confirms "a different person" |
| — | below | | enrolled |

Re-enrolling yourself is never compared with yourself; another university and another model
version are never compared at all. The 409 names the matched student (name, number, similarity)
only when the director may already see them (`core/identity/access.py`, `can_view_student`),
otherwise a generic message; it never carries a vector or an image.

**Stored.** `face_photo_hashes`: the SHA-256 of each enrollment photo's **file** — never the photo
(§5.3 still holds) — unique per university, which is also the last safety net behind the lock;
replaced with the enrollment and deleted with it. Enrollments from before 2026-10-14 have none.
`confirmed_distinct_pairs`: a director's confirmation that two close faces are different people
(who, why, how close), once per pair, in a canonical order. `manual_override_log` gets
`face_enrollment_blocked`, `face_enrollment_possible_match_confirmed` and
`face_enrollment_distinct_confirmed`, with the students and similarity — never a vector.

**Twins.** The stock VGGFace2 model cannot reliably tell identical twins apart: no twin data
exists here to measure it, and nothing in this system claims it can. That is why a twin
enrollment needs a human's written confirmation, and why attendance has a rule for confirmed
pairs: when a face's best two candidates are a confirmed pair and it leads by less than
`TWIN_REVIEW_MARGIN` (0.10, unvalidated for want of twin data), nobody is marked — the instructor
gets a suggestion naming both (`guard_confirmed_twins`, `mrsad_ml.review_confirmed_twins`). A
confirmed pair is not asked about again at enrollment, but tier 1 still applies to it. Exam
arrivals are left as they were: they have no review state, so the rule there would make both
twins absent at grace close (a team decision).

**Measured on the LFW evaluation set** (`docs/ML_PIPELINE.md` has the harness):

- different photos of one person: median 0.79, 99.9th percentile 0.968, 0.07% at or above 0.97;
  different people (12.4 million pairs): at most 0.897, none at 0.97;
- the same photograph re-saved, resized, cropped or brightened: 93–97% at or above 0.97; heavy
  JPEG compression 32%, mirrored 59% — those land in tier 2 (blocked unless overridden);
- **tiers 2 and 3 at MATCH_ACCEPT / MATCH_REVIEW flag many different people once a university is
  large**, because the check compares against everyone, not a 30-student roster: at 0.47, 37% of
  enrollments in a 30-student university and 98% in a 530-student one are stopped by a stranger.
  At 0.75 / 0.65, 2% are stopped and one person re-enrolled from new photos is still caught 98% of
  the time. The defaults follow the specification; the values are the team's to set.

**Finding a student.** `GET /students` takes `q`, `enrollment` (`enrolled`, `not_enrolled`,
`needs_review` = enrolled with an older model), `section_id`, `limit` (≤ 200) and `offset`, and
returns `total`. Every word must match (case-insensitive substring) the name, student number,
SIS id, email, phone, or a course code or section name the student is enrolled in; `%`, `_` and
`\` are plain text; Mrsad's own tables only, never the SIS; the director's university only. With
no parameters it is the same list as before, in the same order. No index: a `%word%` search
cannot use a B-tree, and the trigram index that could is an extension. At 20,000 students a
search costs 76 ms in the database and 145–211 ms end to end; the whole list is 0.64 s (it was
32 s before, one count query per student). The screen debounces typing (300 ms), aborts a search
the next one overtakes, and keeps the chosen student while the search changes.

**Auditing what is already there:** `backend/scripts/audit_duplicate_faces.py` lists existing
pairs of students in tiers 1–3 in one read-only transaction; it never changes a row.

### 5.10 The `mrsad_ml` package by feature and layer (added 2026-11-01)
The package was restructured with no change in behaviour. [ML_ARCHITECTURE.md](ML_ARCHITECTURE.md)
has each decision and its reason, every old definition's new place, and the proofs; §5.1 and §5.8
above describe the earlier layout.
- **Features:** `recognition/` (who is this face), `proctoring/` (what is happening in each seat),
  `evaluation/` (the harness's metrics, never imported by the API), plus `core/` (the error types)
  and `runtime/` (`ModelLoader`, the composition root that builds each model once, lazily).
- **Layers inside a feature:** `config/`, `domain/`, `contracts/`, `preprocessing/`, `rules/`,
  `tracking/`, `versioning/`, `pipelines/`, and `infrastructure/` (`loading/`, `inference/`,
  `imaging/`), the only code that imports torch, facenet-pytorch, Ultralytics or PIL.
- **The surface:** the backend still imports only `from mrsad_ml import ...`: 93 names (one added,
  `DECISION_CANDIDATES`), 19 of them loaded on first use, so the API process never imports torch.
- **Backend call sites:** `app/core/inference/matching_thresholds.py` builds the `Thresholds` from
  `MATCH_*` for live attendance, exam arrivals and the enrollment check; the three face searches
  ask for `DECISION_CANDIDATES` (2) candidates; `WorkerConfig`'s YOLO defaults read
  `ObjectDetectorConfig`. Same values, same SQL, same responses.
- **Checked by** `ML/scripts/check_structure.py` (layout, layers, import direction, one
  responsibility per file, callers on the surface) and `backend/tests/test_ml_characterization.py`
  (79 tests at the decision boundaries, the timelines and the adapters).

### 5.11 Measured improvements (added 2026-11-02)
The measurements are in [ML_PIPELINE.md](ML_PIPELINE.md) Part 2; the new code is listed in
ML_ARCHITECTURE.md §12.
- **Two-photo agreement** (`MATCH_TWO_PHOTO_AGREEMENT`, on):
  - **The rule:** after `decide`, and in live attendance after the twin rule, the mean of the
    decided student's two most similar photos must clear the same thresholds. Below
    `MATCH_REVIEW` the face is nobody; below `MATCH_ACCEPT` an accept becomes a suggestion.
  - **Where:** live attendance, exam arrivals and the enrollment check, with one extra indexed
    query per accepted or suggested face.
  - **Measured on the held-out TEST set:** unknown faces auto-accepted fell from 15.9% to 10.5% in
    a class of 30, and no genuine accept was lost.
- **Multi-face channels-last** (`INFERENCE_MULTI_FACE_CHANNELS_LAST`, on): the worker hands a batch
  of two faces or more to the network channels-last, which takes 0.73 of the time for nine faces.
  One face, and so every stored vector, is computed exactly as before. The setting and
  `WorkerConfig` default to true; the package's own `BatchLayoutConfig` stays false.
- **Unchanged:** stored embeddings and `model_version` (no re-enrollment), the API contract, the
  schema, and the frozen pieces.

### 5.12 False accepts: the auto-mark level (added 2026-11-05)
The investigation and its numbers are in [ML_PIPELINE.md](ML_PIPELINE.md) Part 3; the new code is
listed in ML_ARCHITECTURE.md §13.
- **Auto-mark level** (`MATCH_AUTO_MARK_LEVEL`; off unless set, recommended 0.75):
  - **Since a later update on 2026-11-05 the default is 0.70** (empty turns it off).
  - **The rule:** after `decide`, the twin rule and the two-photo agreement, an accept whose score
    is below the level becomes a review. It is shown under "Needs your decision" and never marked
    by the camera. An exam arrival needs the level too.
  - **Why:** `MATCH_ACCEPT` is a per-comparison threshold. A class camera compares every face with
    every roster student's photos, and a still picture repeats one decision on every frame, so
    K-of-T confirms it.
  - **Measured on TEST** (class of 40, level 0.75): wrong marks per session 0.567 → 0.003; present
    students marked by the camera within 60 s 99.99% → 94.3% (the rest wait as suggestions).
- **Sticky Dismiss** (`SUGGESTION_DISMISS_FOR_SESSION`, on): a dismissed suggestion stays dismissed
  for the rest of the session (`LiveSession.dismissed`).
- **Read-only diagnostic:** `backend/scripts/diagnose_false_accept.py` and `.sql`.
- **Unchanged:** stored embeddings and `model_version`, the API contract, the schema, the frozen
  pieces.

## 6. Live attendance (`features/attendance/`: `service.py`, `live.py`, `camera.py`; `app/ws.py`)

Spec §4.4 and §4.11, decision D3. The rule the whole feature is shaped around:

> **What the camera produced is a draft. An absence does not exist until the instructor clicks
> Finalize.**

```mermaid
flowchart LR
  CAM["Attendance page<br/>getUserMedia"]
  WS["/ws/camera<br/>one frame in flight"]
  POOL["InferencePool<br/>MTCNN + embedder"]
  PIPE["live_attendance.process_frame<br/>pgvector → accept/review/reject → K-of-T"]
  DB[("attendance<br/>marked_by=ai, unreviewed")]
  HUB["EventHub → /ws/events"]
  UI["Instructor: confirm · override · Finalize"]
  CAM -- "JPEG" --> WS --> POOL --> PIPE --> DB
  PIPE --> HUB --> UI --> DB
```

### 6.1 A session's life
`active → ended → finalized`, and nothing skips a step.

- **Start** (`POST /api/attendance/sessions`) takes the **key of the session the system already
  detected** — never a course id, because spec §4.11 says the instructor does not pick a course.
  It is idempotent: a page reload returns the same session rather than splitting a class in two.
- **End** stops the cameras. It decides nothing. The **ticker** (§6.4) does the same
  automatically once the scheduled end time passes, so a forgotten session stops recording
  people walking past.
- **Finalize** is where absences start to exist: everyone on the roster without a present mark
  becomes `absent`, attributed to the **instructor** who finalized, with no confidence — the
  model never observed an absence, it only failed to observe a presence.
- An ended-but-unfinalized session leaves the dashboard (spec §4.11 D) and is listed on the
  Attendance page instead, so it cannot be silently forgotten.

### 6.2 The camera path
`/ws/camera` (plan §7.3): **authentication is the first message, never the URL** (D-ATT-3),
then a `bind` naming the session. Each frame is raw JPEG bytes; the server replies with an
`ack`, and the page sends the next frame only then (D-ATT-2). At most one frame is in flight,
so a slow CPU lowers the frame rate instead of accumulating stale frames.

Per frame: MTCNN finds the faces, the embedder turns them into vectors, and for each vector a
pgvector search runs **over this session's roster only** — a stranger, or a student from another
class, is not a candidate at all. Frames are analysed and discarded; nothing stores an image.

`/ws/events` carries `attendance.marked`, `attendance.suggestion` and
`attendance.session_state` to instructors and directors, scoped to the sections they can see.
Students never subscribe: attendance events are about other people.

### 6.3 When a face becomes a mark
`mrsad_ml/attendance_logic.py`, pure logic with an injected clock:

- **`>= MATCH_ACCEPT` and clear of the runner-up** counts as one confirmation. A student is
  marked present only after **`CONFIRM_K` confirmations within `CONFIRM_WINDOW_SECONDS`**, so
  one good frame from a model that is right ~93% of the time is never enough on its own.
- **`>= MATCH_REVIEW`** becomes a **suggestion** for the instructor. It never counts toward K
  and never marks anyone.
- Two students scoring almost the same go to review even when both clear accept — a score that
  is high for two people is not evidence for either.
- The stored confidence is the **best** sighting in the window, because that is the number an
  instructor reviews.
- A student a human has already marked stops being counted; one whose mark a human removed is
  counted again **from zero**, so an override sticks instead of being undone by the next frame.

The per-session state (counts, suggestions, roster map) lives in memory and is deliberately
never persisted (D-ATT-1).

### 6.4 The ticker (`app/ticker.py`, running `features/attendance/jobs.py`)
An asyncio loop in the lifespan, every `TICKER_INTERVAL_SECONDS`. It ends sessions whose end
time has passed, reading its state from the database and guarding the transition with
`SELECT … FOR UPDATE SKIP LOCKED`, so it is safe across restarts and cannot apply a transition
twice. **It never finalizes** (D-ATT-4).

### 6.5 Review, and the audit trail
The instructor sees who was seen (with the model's confidence and whether they have reviewed
it), who has **not been seen yet** — labelled as exactly that, not as absent — and any
suggestions awaiting a decision. They can confirm an AI mark (which stays `marked_by="ai"`,
because a human agreeing is not a human observation), override any record, or mark someone the
camera missed. Every override writes `manual_override_log` with what it replaced, and clears
the model's confidence so the AI's certainty is never attached to a human's decision (D-ATT-5).

### 6.6 Verified behavior (Phase 6)
See PROGRESS.md "Checks performed (Phase 6)". The exit criterion ran the real model on a
synthetic sensor: Chromium's webcam replaced by a Y4M built from real LFW photographs, with
enrollment using **different** photographs than the video (D-TEST-3). The enrolled student was
recognised after **2.0 s** of camera, confirmed, and Finalize wrote **1 present and 4 absent**.
Measured throughput on CPU: **7.1 frames/s** (141 ms/frame) at 4 torch threads on 640×480.

## 7. Absence automation and notifications (spec §4.6)

The whole feature hangs off one event: **an absence becoming final**, which after Phase 6 means
an instructor clicked Finalize. Nothing here runs on a draft.

```mermaid
flowchart TB
  FIN["Finalize a session<br/>(the only thing that creates an absence)"]
  RUN["absence_automation.run_for_session<br/>same transaction, state row locked"]
  COUNT["count = final absences<br/>(derived, never stored)"]
  WARN["≥ warning_threshold, once ever<br/>→ student + instructor, email + WhatsApp"]
  PROMPT["≥ drop_threshold, or re_ask after a No<br/>→ in-platform prompt, never emailed"]
  YES["Yes → SIS first, then Mrsad"]
  NO["No → reminder to the student, ask again later"]
  FIN --> RUN --> COUNT
  COUNT --> WARN
  COUNT --> PROMPT --> YES
  PROMPT --> NO
```

### 7.1 The state machine (`features/absence_automation/state_machine.py`)
- **The count is computed every time** from `attendance` rows in **finalized** sessions, scoped
  to student + course + semester (D-AUTO-3). It is never stored: an instructor correcting a
  record has to change it, and a stored tally would drift on the first correction.
- It runs **inside the finalizing transaction**, with the `absence_automation_state` row locked
  (D-AUTO-4), so an absence and the decision it triggers cannot disagree, and two sessions
  finalized at the same instant cannot both send the same warning.
- **Warning letter**: at or above `warning_threshold`, **once ever** per student + course
  (`warning_sent_at` is what enforces that). It goes to the student *and* their section's
  instructor, over email *and* WhatsApp, in the spec's wording.
- **Drop prompt**: at `drop_threshold`, and again once `re_ask_interval` further absences have
  passed since a "No" (`count_at_last_no`). At most one prompt is open at a time, enforced by a
  partial unique index. A dropped student is not prompted or warned again.
- `should_warn` and `should_prompt` are plain predicates, so the rules can be read and tested
  without a database.

### 7.2 The drop decision (`features/absence_automation/decisions.py`)
The only place Mrsad writes to the SIS, in a fixed order:

1. `sis_client.drop_enrollment(...)` — carrying Mrsad's service key **and** the acting
   instructor's own SIS token, so the SIS authorizes the drop itself;
2. only on success, Mrsad marks the enrollment dropped and stops tracking the student;
3. both are written to `manual_override_log`.

**If step 1 fails, nothing local changes** (D-SIS-7). The prompt becomes `sis_failed` with the
reason, the API answers 502 saying nothing was changed, and the instructor can retry — the SIS
endpoint is idempotent. The reverse order would be worse in a quiet way: the local write would
almost always succeed, leaving a Mrsad record that disagrees with the registrar until somebody
noticed a student being marked absent from a course they had left.

**No** keeps the student, records `count_at_last_no`, queues a reminder **to the student only**,
and logs the decision.

### 7.3 Notifications (`core/notifications/`)
Real integrations: `aiosmtplib` for email, the Twilio REST SDK for WhatsApp (run in a thread,
since it is synchronous). Nothing is simulated.

The contract is one sentence: **nothing is ever recorded as sent when it was not.**

- `Channel.send()` either returns or raises `DeliveryError` — there is no third outcome
  (D-NOTIF-3). A missing credential raises `NotConfiguredError` naming the exact settings, and
  is logged as **failed**, never skipped (D-NOTIF-2).
- The log row is written **first**, in the caller's transaction, with `status=pending` and a
  `dedupe_key`; the unique constraint on that key is what makes "exactly once" true. Delivery
  happens **after the commit** (D-AUTO-5), and updates the row to `sent` or `failed` with the
  reason. A crash between the two leaves a visible `pending` row rather than a silent send.
- Every place that decides something people are told about (Finalize, a drop decision,
  "Settle the register now", "End exam", and the ticker settling an exam) ends with one call,
  `commit_and_deliver`. It commits, then delivers what the transaction queued, never before the
  commit and not at all if the commit fails. A request hands delivery to its background tasks,
  so it runs after the response; the ticker waits for it before publishing (refactor Step 4c).
- Both channels are attempted independently: one failing does not stop the other.
- Unconfigured channels are warned about at **startup**, reported by
  `GET /api/notifications/channels`, and shown as a banner on the notifications page — so an
  absent warning letter is never how somebody finds out.

`.env.example` documents exactly what to supply: `SMTP_*` (with Mailpit as the local option) and
`TWILIO_*` (the WhatsApp sandbox is enough for a demo).

### 7.4 What the user sees
- **Absence automation** (director only, from the user menu): the three thresholds per course,
  each shown with the consequence in words, because "6" alone does not say that it is the point
  at which somebody is asked to remove a student from a course.
- **Drop prompts** appear on the dashboard and stay until answered — an in-platform decision,
  never an email (spec §4.6). A failed SIS drop shows the error and stays answerable. Since
  Phase 10 they are **grouped under their course**, because a whole section can cross the
  threshold on one day. The decision stays **per student**: each button names the student, and
  there is no "drop all", since each Yes removes a person from a course at the registrar
  (D-UI-9).
- **Notifications**: every attempt with its result, failures included, and a banner naming any
  channel that cannot send.

### 7.5 Verified behavior (Phase 7)
See PROGRESS.md "Checks performed (Phase 7)". The end-to-end run drove the real API, the real
SIS and a real SMTP server (Mailpit): the warning fired at the threshold with **10 emails
actually delivered**, WhatsApp failed loudly naming the missing Twilio settings, the prompt
appeared with the spec's question, "No" sent a reminder and the question returned at the next
absence, a "Yes" **with the SIS stopped** left both systems untouched (the enrollment still
`enrolled`, no audit row) and returned 502, and the retry after restarting the SIS dropped the
student in the SIS (roster 5 → 4, recorded as `dropped`) and then in Mrsad.


---

## 8. Exam proctoring (spec §4.5, decision D1)

Built on Phases 6 and 7 rather than beside them: the camera path, the inference pool, the event
hub, the ticker, the notification service and the §4.6 state machine are all the same code. What
is new here is the **seat zone** — the thing that makes a shared room camera able to say
*which student* an event is about.

### 8.1 A shared hall, not a webcam each (decision D1)
The team's Phase-0 decision was one camera watching a room, not one per student. That choice is
what the whole design turns on:

- **Recognition anchors a seat.** When pre-attendance recognises a face, the person box
  containing that face becomes the student's `SeatZone` — re-confirmed and gently nudged by
  later sightings, so a student shifting in a chair keeps their seat while a student who moves
  across the room gets a new one rather than an average of the two.
- **The three checks run per zone**, never per room. "Two people in this seat" is a different
  claim from "two people in the hall", and only the first is worth an instructor's time.
- **Zones are per camera.** Two cameras see the same student in two different places and both
  are right, so `SeatMap` is keyed by camera and never merged.
- **A detection that fits no zone is still recorded**, with `student_id = null` and the camera
  that saw it. Guessing the nearest student would be worse than saying "something happened here
  and I don't know whose it is".

### 8.2 Starting an exam (`features/proctoring/lifecycle.py`)
One section, several sections of a course, or several courses sharing a hall. Each student keeps
**their own** course, section and instructor, resolved per student — so a combined hall does not
send one course's absence notice to another course's instructor.

A student enrolled in **two of the exam's sections** is refused, by name, with HTTP 422
`student_in_two_sections`, and nothing is created. Nobody sits two papers at once; silently
keeping one section would attribute their absence to the wrong course and tell the wrong
instructor. The fix belongs in the SIS or in how the exam is split, and the error says so.

An exam moves `pre_attendance → monitoring → ended`. Everyone on the roster starts `pending`.

### 8.3 The grace window, and where an absence comes from
**Pre-attendance** runs while the window is open: frames are detected, faces embedded, and
matches recorded as **arrivals** — `first_detected_at` with a confidence. An arrival is not a
verdict; the register is still `pending`.

**Closing the window is what creates absences** (Phase-0 decision 3, and spec §4.5). Three paths
reach it and all three call `close_grace_window`:

1. the **ticker** (`app/ticker.py`, running `features/proctoring/jobs.py`), when the window runs out;
2. an instructor pressing **Close early**;
3. **ending the exam while it is still open** — otherwise a student who never arrived would sit
   in `pending` for ever and never be told.

Once closed, embedding stops: **monitoring does not embed** (§8.5). Re-closing is refused, and
the notice dedupe key (`exam_id:student_id`) means even a retry cannot send twice.

### 8.4 What an exam absence sets off (`features/proctoring/absences.py`)
Two things, both through **Phase 7's** code and neither reimplemented here:

1. **The §4.5 notice**, to the student **and that student's own instructor**, on email and
   WhatsApp — the same queue-then-commit-then-deliver path, the same dedupe key, the same
   "never claim an unsent message was sent".
2. **The §4.6 state machine** (D-AUTO-2), because spec §4.6 fires on *every* absence and missing
   an exam is one. `final_absence_count` sums finalized lecture absences **and** exam absences,
   so the count stays **derived** — there is still no stored counter anywhere.

Everything the automation queues (the warning letter) and everything it raises (a drop prompt)
is handed back to the caller in the same `AbsenceFallout`, delivered after the commit and
published to the instructor. Keeping those in a separate field is exactly the bug Phase 8's live
run found: the letters were written as `pending` and never sent. One collection, three callers,
no second path.

### 8.5 Monitoring (`features/proctoring/live.py`, `mrsad_ml/proctoring/`)
Per frame: MTCNN for faces, **stock YOLO11n** for people and phones (COCO person=0, cell
phone=67 — nothing trained, D-ML-4), an IoU tracker for continuity, then the three checks per
seat:

| Check | Fires when | Default |
|---|---|---|
| `face_not_visible` | a person is in the seat but no face is found in it | 25 s |
| `multiple_persons` | two or more person boxes fall inside the seat | 6 s |
| `phone_detected` | a phone box overlaps the seat | 3 s |

**The thresholds are seconds, not frames**, which is what makes the design survive the
throughput measured in §8.7: at 0.9 fps a frame-count rule would mean something completely
different from what it means at 7 fps. A condition that lapses restarts the clock rather than
accumulating, a dropped frame does not break a run, and each `(student, type)` has its own
cooldown so one student fidgeting does not produce a stream of events.

**Embedding is skipped during monitoring.** The register is settled, so the checks need to know
a face is *there*, not whose it is — and embedding every face in every frame of a full hall is
the expensive half of the pipeline. That single decision is worth about 2× (§8.7).

*Added 2026-10-14:* the checks are `mrsad_ml.seat_observations` (`proctoring/checks.py`), shared
with the evaluation harness. The gap tolerance that keeps a dropped frame from breaking a run
also treats a student who looks up for less than 5 s as a dropped frame, so steady writing with
short glances up can still reach the 25 s face-not-visible flag. `WatcherConfig.clear_after`
(off) ends a condition once its seat has been checked and found clear. It and the other options
(exclusive seats, track confirmation, minimum box sizes) are unit-tested and wait for labelled
footage: [ML_PIPELINE.md](ML_PIPELINE.md) §5.4.

### 8.6 Events are flags, not verdicts
Every event carries a confidence, a timestamp, the camera, the seat's student (or null), and
`review_status = unreviewed`. **Only an instructor may change it** — confirm or dismiss — and
the reviewer and time are recorded. A student asking is refused. Since 2026-10-07 a flagged
moment also keeps a short **evidence clip** (§8.10); nothing else from a camera is ever stored.
An instructor can raise a flag too ("Flag incident", `instructor_flag`): it has no confidence,
because a person's judgement is not a model score, and it names who raised it.

The UI (`features/proctoring/pages/ProctoringPage.jsx`) presents events as things to look at, with the instructor's two
buttons next to them; a test asserts the page never uses the words "cheat", "violation" or
"caught", because the platform is not entitled to that conclusion.

**An ended exam stays reachable until its flags are reviewed** (D-EXAM-8, Phase 10). An exam
leaves the running list the moment it ends, and before Phase 10 nothing listed it again. A flag
left unreviewed at the end therefore had no page it could be reviewed on, even though the review
API accepts it. `GET /api/exams/awaiting-review` returns the caller's ended exams that still hold
unreviewed events, with the count, and the Proctoring page lists them under "Ended — flags still
to review" until every one is confirmed or dismissed.

### 8.7 Throughput, measured (Phase 8 exit criterion)
`ML/evaluation/measure_proctoring_throughput.py` builds 1280×720 hall frames from real LFW
photographs and times both halves. On this CPU:

| Seats | Pre-attendance | Monitoring |
|---|---|---|
| 1 | 4.64 fps | 6.29 fps |
| 4 | 2.43 fps | 3.80 fps |
| 9 | 1.48 fps | 2.50 fps |
| 16 | **0.90 fps** | **1.81 fps** |

Phase 6's 7.1 fps was one face on one camera. A sixteen-seat frame costs roughly eight times
that, and the gap between the two columns is the embedding skip earning its keep. **One CPU
watches one room camera.** See PROGRESS.md "Known issues" before planning a deployment.

### 8.8 Extra room cameras (`POST /api/exams/pair`, `features/proctoring/pages/CameraStationPage.jsx`)
A tablet at the back of a hall has no SIS account and should not have one. It pairs with a
short code that is **hashed, shown exactly once, and expires** (`CAMERA_CODE_MINUTES`, default
180), and that code buys exactly one thing: the right to stream frames into one exam.

`/ws/camera` therefore accepts two different first messages, and they are not equivalent:
`{"type": "auth", "token": …}` for a signed-in instructor, or `{"type": "camera_code", "code": …}`
for a paired device. The paired device is told the exam id, its own label, the status and the
end time — **no roster, no names, no events**. The `/camera` route lives outside the signed-in
shell for the same reason: whoever walks past the tablet learns nothing about the room.
Ending the exam invalidates every code it issued. Wrong codes are capped per client — ten in
ten minutes, on both `POST /api/exams/pair` and the socket's `camera_code` message — and each
candidate code is checked off the event loop (D-SEC-2, §10.3).

### 8.9 Verified behavior (Phase 8)
See PROGRESS.md "Checks performed (Phase 8)". The end-to-end run drove the real SIS, the real
API against a freshly migrated database, a real SMTP server, and **the real MTCNN, VGGFace2 and
YOLO models**: a student enrolled from three photographs was recognised from a fourth, the
ticker closed the window, 6 exam-absence emails really arrived with the spec's wording while
WhatsApp failed naming the missing Twilio settings, the **§4.6 warning letters were delivered**,
a real `multiple_persons` event was confirmed by the instructor and refused to a student, and a
paired camera streamed with nothing but its code.

### 8.10 Evidence clips (2026-10-07)
When a proctoring event fires, Mrsad keeps a short video of that moment so the instructor can
watch it before confirming or dismissing the flag. **The model still decides nothing**: the clip
is evidence for a person, shown beside the person's two buttons.

**Where it lives.** `app/features/proctoring/clips/`, inside the proctoring feature. The rest of
proctoring calls it through four guarded hooks:
- `camera.py`: each exam frame, and a camera leaving;
- `live.py`: an event opened, and a condition cleared;
- `routes.py`: events carry their clip, and a review moves the retention date. Business logic depends only on three small interfaces (`ports.py`):

| Port | Implementation (injected in `runtime.py`) | Swap for |
|---|---|---|
| `FrameBuffer` | `RingFrameBuffer`: per camera, in memory, bounded by age and bytes | — |
| `ClipEncoder` | `FfmpegClipEncoder`: the ffmpeg binary the pinned `imageio-ffmpeg` wheel ships | another encoder |
| `ClipStorage` | `LocalClipStorage`: `CLIP_STORAGE_DIR` (git-ignored), random 128-bit keys | S3 / MinIO: `save` = upload, `size` = HEAD, `read` = ranged GET |

**The flow.**
```
/ws/camera frame ──► RingFrameBuffer (the last pre-roll + longest threshold + margin seconds)
                          │
watcher confirms ──► event committed ──► proctoring.event published   (the live alert, unchanged)
                          │
                          └──► recorder.event_opened ──► clip row `processing` ──► proctoring.clip
frames keep arriving ──► the open recording collects them
condition clears + post-roll (or the cap, or the camera leaves) ──► ClipJob ──► worker queue
worker (one at a time, in a thread) ──► ffmpeg ──► ClipStorage.save ──► rows `ready` ──► proctoring.clip
```

**The window** (`window.py`, pure and frozen-clock tested). Start = the moment the condition
*began* (the event's own timestamp, the first frame where it held — not the moment the threshold
confirmed it) minus `CLIP_PRE_ROLL_SECONDS` (5). End = the moment it cleared plus
`CLIP_POST_ROLL_SECONDS` (5). Hard cap `CLIP_MAX_SECONDS` (45). An instructor's flag is an instant:
pre-roll before the press, post-roll after. Overlapping events of the same student on the same
camera **share one recording**: a newcomer joins if its own window starts before the recording
stops needing frames *and* every moment, the newest included, keeps its post-roll under the cap;
otherwise it gets its own clip. A newcomer that began earlier (face-not-visible needs 25 s) pulls
the shared start back, and the buffer still holds those frames by construction.

**The buffer reaches back** pre-roll + the longest persistence threshold + `CLIP_BUFFER_MARGIN_SECONDS`
(5 + 25 + 3 = 33 s by default), and never holds more than `CLIP_BUFFER_MAX_MEGABYTES` (64) per
camera, whatever the frames weigh. Frames outside a flagged window are never written anywhere;
lecture cameras never enter a buffer at all.

**Encoding.** H.264 (libx264), `yuv420p` limited range (JPEG frames are full range; without the
conversion the file comes out `yuvj420p`), `+faststart`, no audio. **Constant frame rate from
the real timestamps**: output frame *k* shows the latest frame received at or before
`start + k / CLIP_FPS` (sample and hold), so a gap in the feed is a held picture, not a jump in
time; a camera that stopped early ends the clip one frame after its last picture. ffmpeg runs
with one decode and one encode thread at below-normal priority. If ffmpeg is missing or cannot
write libx264, startup logs it as an error and every clip fails with that reason.

**Spatial scope.** `CLIP_SCOPE=zone` (default) crops to the student's seat zone plus
`CLIP_ZONE_MARGIN` (half the zone's size) on each side, in even pixels, so the neighbours are not
recorded needlessly; `full` keeps the whole frame. A flag with no student (an unattributed
detection, a whole-camera flag) is always full frame.

**Data** (migration `f4888564ca02`; ORM only):
- `proctoring_clips`, **one row per event**: `event_id` (unique), `exam_session_id`,
  `recording_id` (shared by overlapping events), `camera_id`, `scope`, `status` (processing /
  ready / failed / expired), `storage_key` (only while the file exists), `started_at`,
  `ended_at`, `duration_seconds`, `marker_seconds` (where *this* event's moment sits),
  `size_bytes`, `failure_reason`, `note` (e.g. "ends early"), `purge_after`, `purged_at`. CHECKs:
  a file only when ready, a reason when failed, a purge time exactly when expired, a ready clip
  fully described.
- `proctoring_clip_access_log`: every request that served a clip's bytes — who (SIS user id and
  role), when, and which byte range.
- `proctoring_events`: the `instructor_flag` type, `flagged_by`, and a nullable `confidence` that
  CHECK constraints keep mandatory for model events.

**API** (all behind `TeachingUser`; students are refused before anything runs):

| Endpoint | What |
|---|---|
| `GET /api/proctoring/clip-policy` | What is recorded and for how long, from settings (the exam start screen shows it) |
| `GET /api/exams/{id}/events/{event}/clip` | The clip's state, length, marker, retention date |
| `GET /api/exams/{id}/events/{event}/clip/stream` | The video: 200 whole, 206 for `Range: bytes=…`, 416 past the end, 410 once purged; `Cache-Control: no-store` |
| `POST /api/exams/{id}/flags` | "Flag incident" on a seat (`student_id`) or a camera (`camera_id`) |

Events in `GET /api/exams/{id}` and `…/events` carry a `clip` summary with `can_watch`, and the live
state lists `camera_feeds` and `seated_student_ids` for the flag buttons.

**Who may watch** (`service.load_watchable`, the same rule for metadata and stream): directors of
the exam's university; instructors assigned to the flagged student's **own section** in that exam
(in a shared hall another section's instructor sees that a flag exists but not the video); for a
flag with no student, any instructor of the exam. Never a student. Another university's exam is
404, as everywhere.

**No public or long-lived URL.** The UI fetches the clip with the bearer token in the
`Authorization` header — never in the URL, the same rule as the WebSockets — in byte ranges
(`Range` is now an allowed CORS request header and `Content-Range` an exposed response header),
and plays it from a `blob:` URL that dies with the page. Every request that serves bytes is
logged.

**Retention** (`window.purge_after`, applied on every review in the review's own transaction):
unreviewed — `CLIP_RETENTION_KEPT_DAYS` after the event; confirmed — the same after the
confirmation; dismissed — `CLIP_RETENTION_DISMISSED_DAYS` after the dismissal. **Defaults 90 and
7 days, proposed by the team and awaiting the university's sign-off.** The scheduled purge
(`CLIP_PURGE_INTERVAL_SECONDS`, on the injected clock) deletes the file first and marks the row
`expired` second, so a row never claims a deletion that did not happen; a file shared by several
events goes only when none of them still needs it, and a file that cannot be deleted (open
elsewhere) is retried on the next run. At startup, rows left `processing` by a previous run are
marked failed, honestly: recordings live in memory until encoded.

**Never pushed.** Nothing in `core/notifications` references a clip, and a test asserts that a
clip's whole life — recording, encoding, watching, review, purge — queues no notification.

**The UI.** The live review table gains a Clip column: *Clip processing*, the failure reason, *deleted
on …*, *only this student's own instructor and the directors*, or **Watch clip (0:15)**, which
opens the video in a row of its own with a marker on the timeline at the flagged moment, *Jump to
the flagged moment (0:05)*, how long it is kept, and Confirm and Dismiss **beside the video** (one
pair per flag, moved there while the clip is open). The exam report's event rows and the
student drawer get the same player, fetched only when opened. The exam start screen states that
the exam is recorded for integrity review, with the configured window and retention, and claims
no legal compliance. "Flag incident" buttons appear for each streaming camera and each seated
student.

**Cost, measured** (PROGRESS.md "Checks performed (Evidence clips)", `docs/clip_encode_contention.json`):
a 17 s clip costs about 1 s of CPU to encode as a seat crop and 2.2–2.6 s as a full frame;
at the 45 s cap and 5 fps, 0.95 s and 2.75 s of wall time on an idle machine. A real ~16 s seat
clip is about 26 KB; a 45 s full-frame clip about 136 KB. Steady state is unchanged — the frame path gains a deque
append — and in the live A/B run (real models, clips on and off) frame round trips and the live
alert were the same within noise. While an encode runs beside a deliberately pessimistic,
back-to-back encode load, the monitoring step slowed by 7–17% (idle-to-idle noise in the same run
was 4–11%); a real exam encodes about one second per flag.

---

## 9. Reporting (spec §4.7)

Four views, and not one of them is stored.

### 9.1 Why there is no reports table
Spec §4.7 ends by saying the reports are queries over `attendance`, `exam_pre_attendance` and
`proctoring_events`, with "no separate reports table duplicating this data". So
The reporting feature (`features/reporting/`) writes nothing, caches nothing and materialises no total.

That is not only obedience to the spec — it is what makes a report trustworthy a year later. An
instructor who corrects a record in March changes what the February report says, because the
report was never a document; it was always a view. A stored copy would have preserved a number
that the platform itself no longer believes.

### 9.2 Why nothing here is pushed
§4.7 exists to draw a line against §4.5 and §4.6. Those push: a warning letter, a drop reminder
and an exam-absence notice all go out by email and WhatsApp the moment the thing happens.
Everything in §4.7 is the opposite — the instructor pulls it when they choose to.

Every endpoint in `features/reporting/routes.py` is therefore a **GET that changes nothing**: no send, no
queue, no row. A test asserts that reading all five leaves `notifications_log` untouched, and
the live run confirmed the same against a real SMTP server.

### 9.3 The post-exam report (§4.7 A)
`GET /api/reports/exams/{id}` — the spec's three lists:

| List | What it is |
|---|---|
| **Present** | Everyone confirmed during pre-attendance, each with `first_detected_at` and the model's confidence |
| **Absent** | Everyone the camera never saw — the same people §4.5 already notified. This is where the instructor sees them consolidated, **not** a second notification |
| **Flagged for review** | Every student with ≥1 proctoring event, each event showing type, timestamp, confidence and current `review_status` |

Two departures from a naive reading, both deliberate:

- **A fourth group, "not tied to a seat."** Phase 8 stores a detection that fits no seat zone
  with `student_id = null` rather than guessing. A report that only listed the three spec groups
  would silently discard those — the camera really saw something, and the report is the one
  place anybody would ever find out. They appear in their own group, naming no student
  (D-REP-5).
- **`provisional`.** The report is readable while the exam is still running, because it is a
  query. But the register is not settled until the grace window closes, so the payload says so
  and the UI shows a banner instead of implying the lists are final.

Students still `pending` appear in neither list: neither statement is true of them yet.

Access reuses `exam_service.load_for`, so an exam an instructor cannot open on the proctoring
page is not readable through reporting either — and in a combined hall, another section's
students and their events are filtered out.

### 9.4 The daily absence digest (§4.7 B)
`GET /api/reports/daily?course_id&date` — who was absent in that course on that day, from
**finalized** sessions only (D3: an absence does not exist until Finalize).

It also returns `sessions_awaiting_finalization`, which is not in the spec and earns its place:
absences do not exist until Finalize, so without that number an empty digest cannot be told
apart from *"you have not finished taking attendance"* (D-REP-4). The UI shows the warning
rather than the reassuring empty list.

That filter is load-bearing rather than defensive. An instructor can mark somebody absent while
a session is still open and then change their mind, so a draft session genuinely can hold an
`absent` row — and it must not be reported as an absence until they commit to it.

### 9.5 The end-of-semester summary (§4.7 C)
`GET /api/reports/semester?course_id&semester_id` — every student with at least one absence,
with their total and their attendance rate. Students with a clean record are deliberately
absent from the list, as the spec asks.

**The total is `absence_automation.final_absence_count`** — literally the function §4.6 calls to
decide whether to send a warning letter (D-REP-2). This is the single most important line in the
module. A second count here would eventually produce a report disagreeing with a letter a
student had already received, with no way to tell which was wrong. The live run proved the
equivalence the hard way: with the threshold at 1, the report listed **exactly** the students
who really received letters.

**The rate's denominator is the student's own settled records** — their finalized attendance
rows plus their settled exam rows — not the number of sessions the course held (D-REP-3). A
student who enrolled in week five has no record for weeks one to four and is not shown as having
missed them. An exam still inside its grace window counts for nothing, because it has decided
nothing about anybody. The numerator and denominator come from the same rows, so they cannot
disagree, and the UI always shows the total beside the percentage.

Which students appear is scoped to the sections the caller can see; each student's *count* is
the course-wide total, because that is the number §4.6 measured against the threshold and the
number an instructor needs when they ask why a letter went out (D-REP-6).

### 9.6 The historical dashboard (§4.7 D)
Two steps, matching the spec's Semester → Course drill-down:

- `GET /api/reports/history` — the semesters and courses this caller can open at all;
- `GET /api/reports/history/course?course_id&semester_id` — that course's past exams and past
  sessions, each with its counts, each openable in full.

Scoping runs through `access.visible_sections`, the same query the attendance and exam pages
use, so what shows up in a report can never drift from what the same person already sees
elsewhere. A director's scope is their whole university; an instructor's is what they teach.
`course_section_ids` and `section_ids` are array columns, so the overlap is decided in Python,
the same way `exam_service.list_active` already does it.

### 9.7 A student's own record
`GET /api/me/records` — their courses with absence totals and rates, their finalized sessions,
and their settled exams.

**There is no student id in the path.** The only record the endpoint can return is the one
belonging to the token that asked for it, so "students see only their own records" is a property
of the endpoint's shape rather than a check somebody could forget. The payload names no student
at all, not even their own id.

Only final records appear. A student seeing a provisional "absent" that later became present
would have been told something untrue about themselves.

Students are refused the three course-wide reports outright: those list other people by name.

### 9.8 Verified behavior (Phase 9)
See PROGRESS.md "Checks performed (Phase 9)". Every report in the live run was pulled over
records a real attendance session and a real exam had just written — including a real
`multiple_persons` event raised by the real pipeline on a camera held open across the grace
window closing, which reached the flagged list and then changed when the instructor confirmed
it.

### 9.9 The report workspace (2026-10-06)
For instructors and directors, the Reports page is a data workspace built over the same records
and rules. The navigation is Semester → Course → Section, plus a date range. The tabs are:
- **Overview:** tiles, then §4.7 C's semester summary and §4.7 B's single-day digest;
- **Attendance Matrix;**
- **Students**, opening each student's full record;
- **Exams:** §4.7 A's post-exam report, as one table;
- **Sessions:** any past session, in full. §4.7 D asks for this.

Students still get only `/api/me/records` (§9.7).

**Where the code lives** is `features/reporting/workspace/`, in the target layout of
ARCHITECTURE_REFACTOR.md:

| Module | Job |
|---|---|
| `filters.py` | `ReportFilters` → `ReportScope`, deciding access: the course via `_course_in_scope`, the sections via `visible_sections`. A section filter can only narrow it, and another instructor's section is 404 |
| `queries.py` | Every ORM read, each one grouped or joined over a whole roster or set of sessions. A page costs the same number of queries for 2 students as for 40 (a test counts them) |
| `rows.py` | The dataclasses, plus the pure rules: who marked a record (`ai` or `instructor:<id>`), whether it was overridden (`review_status = overridden`, D-REP-11), and threshold status (`>=`, as §4.6) |
| `tables.py` | Server-side search, sort and paging over one scope (D-REP-14). Blank values sort last; a page past the end is clamped |
| `service.py` | The eight use cases: overview, matrix, students, one student, exams, one exam, sessions, one session |
| `export.py` | CSV and Excel (XlsxWriter) for each view, with the visible columns only and no formulas (D-REP-12) |
| `schemas.py`, `routes.py` | HTTP. Every route is a GET behind `TeachingUser`; route bodies only map parameters and results |

**Endpoints** (all under `/api/reports`; course views take `semester_id`, `course_id`, and
optionally `section_id`, `from` and `to`):

| Endpoint | Returns |
|---|---|
| `GET sections` | The caller's sections of the course this semester (the third filter) |
| `GET overview` | Students and dropped, sessions finalized and not, exams, attendance over settled records, students at or above each threshold, pending and failed drop decisions, unreviewed exam flags, the thresholds |
| `GET matrix` | Session columns in date order (drafts flagged); a page of students, each with one cell per column and the official trailing totals |
| `GET students`, `GET students/{id}` | The student table; one student's timeline, prompts, notices, exams with events, and manual changes |
| `GET exams`, `GET exams/{id}/students` | The exams with their counts; one exam's register, grouped `all`/`present`/`absent`/`flagged`, plus the events no seat could claim |
| `GET sessions`, `GET sessions/{id}/students` | The sessions with their counts; one session's register |
| `GET export/{students,matrix,sessions,exams}`, `GET exams/{id}/export`, `GET sessions/{id}/export` | The same view as a file: `format=csv` or `xlsx`, `columns=` for the visible ones |

Every table takes `page`, `page_size` (at most 200), `sort`, `dir` and `q`.

**The rules carried over from §9.1–§9.7:**
- **The official count.** A student's absences come from
  `absence_automation.final_absence_counts`, the one definition of the count, batched for a
  roster (D-REP-9). The denominator is `_settled_occasions_by_student` (D-REP-3).
- **Course-wide totals.** Both are counted across the whole course (D-REP-6) and for the whole
  semester. A date range narrows which sessions and exams are listed, never these totals.
- **Drafts.** Draft sessions appear as hatched, badged columns and contribute to no total.
- **Flags.** A proctoring event is always "flagged for review", with its review status.
- **Seat zones.** They are never stored, so the exam table shows the camera instead and says
  "not recorded".
- **Reading changes nothing.** Reading anything, exports included, writes nothing and sends
  nothing (tested).
- **Exports and CORS.** `Content-Disposition` is exposed through CORS, so the UI can name the
  downloaded file.

**Frontend** (`src/features/reporting/`, the frontend's target layout):
- **`ReportsWorkspace`** keeps the filters, the tab and whatever is open in the URL.
- **`DataTable`** is the one server-side table used by every tab: sortable headers with
  `aria-sort`, debounced search, a column menu, export, paging, and loading, empty and error
  states. It can pin the name column and expand rows.
- **The matrix** marks every cell with a symbol as well as a colour. A single fixed-position
  tooltip shows each cell's details on hover or keyboard focus.
- **Pure modules** hold the decisions, and Vitest covers them: `filters.js` (URL state),
  `table.js` (sorting, paging, columns, export query) and `present.js` (cell states and wording).
- **Data access** is in `api.js`: TanStack Query hooks, and the export download fetched with the
  caller's token.

---

## 10. Security posture and verification (Phase 10)

The review covered every place where a request, a browser or a log line crosses a boundary.
Each claim below is backed by a test that fails if the posture regresses:
`marsad/backend/tests/test_security.py` (37 tests), `SIS/backend_sis/tests/security.test.js`
(11), and, against the running stack, `marsad/frontend/e2e/security.spec.js` (8). Each Phase 10
guard was also checked by breaking it and watching its test fail (PROGRESS.md "Checks performed
(Phase 10)").

### 10.1 What is trusted, by whom
Phase 10 did not change any of this. It is restated here because every item below depends on it.
- **SIS users** carry an RS256 token that only the SIS can sign. Mrsad verifies it with the SIS
  public key and never sees a password. A token with `alg: none`, or one signed by anyone else,
  is refused.
- **The Platform Admin** is Mrsad's only local account (HS256, `scope=platform_admin`). Its token
  opens the admin console and nothing else, and a SIS token never opens the console.
- **Mrsad → SIS** calls carry `X-Service-Key`. The one write also carries the instructor's own
  token, which the SIS checks independently.
- **Public routes** are exactly `GET /api/health`, `POST /api/admin/auth/login` and
  `POST /api/exams/pair`. A test calls every route in the schema with no token and fails if any
  other route answers.

### 10.2 Browser origins
- **CORS allowlists must be exact origins** on both APIs (`CORS_ORIGINS`). An entry of `*`, one
  with a trailing slash or a path, or one with a scheme other than http(s) is refused **at
  start-up** with a message naming the variable (D-SEC-3). There are two reasons: Starlette's
  middleware fails open on `*`, and an entry that can never match a browser's `Origin` would
  otherwise surface as a baffling CORS failure in somebody's browser. Mrsad's API answers only
  the Mrsad UI, and the SIS API answers only the SIS UI. Mrsad's browser code never calls the SIS
  API, because the logo is loaded as an `<img>`.
- **WebSockets are not covered by CORS.** `/ws/events` and `/ws/camera` therefore check the
  `Origin` header against the same list **before accepting**, and close a foreign page's socket
  with 1008 (the browser sees the handshake refused). A client that sends no `Origin`, i.e. not
  a browser, still has to authenticate in its first message.

### 10.3 Abuse limits
- **`FailureRateLimiter`** (`core/rate_limit.py`) is a sliding window per key. Checking a key
  never creates it, and a key whose failures have aged out is deleted, so a stream of distinct
  keys cannot grow memory. **An attempt is counted when it arrives** (`admit`), not when its
  outcome is known (D-SEC-1). A success clears the count.
  - Phase 10 found why this matters. The admin login checked the limit when a request arrived
    but only counted the failure after bcrypt had answered, so a burst of concurrent guesses all
    passed the check: **20 guesses got through a limit of 5**. It is now exactly 5.
- **Admin login** allows 5 failures per client and email in 5 minutes (`ADMIN_LOGIN_*`), then
  answers 429 with `Retry-After`. bcrypt runs in a thread, against a dummy hash for unknown
  emails.
- **Camera pairing** is the one unauthenticated endpoint that does expensive work: every live
  code in the university costs a bcrypt comparison. Since Phase 10 (D-SEC-2):
  - wrong codes are capped at 10 per client in 10 minutes (`CAMERA_PAIR_*`), on both the HTTP
    path and the socket path;
  - the comparisons run in a thread. Measured before and after: while four wrong codes were being
    checked on the event loop, an unrelated 7 ms request waited **1,377 ms**; it now takes
    **30 ms**.
- **The SIS's own login has no rate limit.** The SIS here is a mock of a university system, and a
  real SIS brings its own. This is recorded as R20 rather than built.

### 10.4 Headers
- **Mrsad API** (`core/security_headers.py`, the outermost middleware). Every HTTP response
  carries these headers, including refusals, 404s and CORS preflights:
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Content-Security-Policy: frame-ancestors 'none'`
  - `Referrer-Policy: no-referrer`
  - `Cache-Control: no-store`, because the responses are personal data

  The middleware never overrides a header a route set itself. With `ENVIRONMENT=production`, the
  OpenAPI schema and the interactive docs are not served.
- **SIS API:** `helmet`, with `X-Powered-By` removed.
- **Both UIs in production:** `marsad/frontend/nginx.conf` and
  `SIS/frontend_sis/deploy/nginx.conf` (D-SEC-6).
  - **Headers:** the three that Vite sends in development, plus `nosniff`, `object-src 'none'`,
    `base-uri 'self'`, and a `Permissions-Policy` (camera for Mrsad's own pages only, none for
    the SIS).
  - **Routing:** every client-side route (`/auth/callback`, `/camera`, `/admin`, `/login`, …) is
    served from `index.html`, and a missing asset gets a real 404.
  - **Caching:** `index.html` is revalidated on every load, and the hashed `/assets/` files are
    cached for a year.
  - **Verified** with `nginx -t` and curl in `nginx:1.29-alpine`. The whole end-to-end suite
    also ran against the production builds behind these configs.
  - **TLS is the deployer's job.** The camera needs a secure context, and the token travels
    through the site. HSTS is included but commented out; enable it once the site is https-only.

### 10.5 What reaches the logs
The rule is that a log line may say **what kind of thing happened and where**, but never **whose
data it was**. The record of who was told what lives in `notifications_log` and
`manual_override_log`, behind the API's access control.
- **httpx and httpcore log at WARNING** (D-SEC-4). At INFO they wrote one line per Mrsad → SIS
  request, including a student's id on a roster drop. This resolves the open question from
  Phase 3.
- **Database and validation errors** are logged by kind, SQLSTATE, constraint, table and field,
  with the stack frames, and **never with the message** (D-SEC-5). The engine's
  `hide_parameters` keeps bound values out of SQLAlchemy's text, but Postgres's own `DETAIL` line
  still quotes the row (`Key (email)=(…) already exists`). A test plants a canary value and
  checks it never appears. Programming errors keep their message, because that is what fixes
  them.
- **The SIS** logs an unhandled Prisma or Postgres error the same way: kind, code, model, field
  names and frames only. A Prisma validation error prints the whole invocation, email and
  password hash included, so its message is never logged.
- **Notification failures** are logged by the log row's id and the channel. The full reason,
  which may include an address, stays on the row. A missing credential is still logged by name,
  because it names settings, not people.
- **A WebSocket client that leaves early is an ordinary close, not a crash** (D-RT-2). The Phase
  10 log audit found two cases that logged "Exception in ASGI application" with a full
  traceback: a socket closed before its first message, and one closed mid-frame, which every
  "End session" click does. Four tests now drive those disconnects through the ASGI app the way
  uvicorn does.
- **Verified by grepping every log of a full end-to-end run.** The logs searched were both APIs
  and both nginx access logs, covering 206 API requests including 3 camera sockets and 2 drop
  decisions. They were searched for JWTs, `token=`, the seed, admin and database passwords, the
  service key, the admin JWT secret, bcrypt hashes, and the seeded names, emails and student
  numbers. Result: **zero hits, zero tracebacks, zero ERROR lines.** The token never reaches a
  server log at all, because it travels in the URL fragment.

### 10.6 The end-to-end suite
`marsad/frontend/e2e/` replaces the one-off specs from Phases 4 and 6 with one chain (D-TEST-4).
- **`full-chain.spec.js`** has ten serial steps, each passing what it learns to the next:
  1. The Platform Admin onboards the SIS university.
  2. The director sets a course's thresholds (1 / 2 / 1).
  3. The director **enrolls a student with the camera** and checks that it recognises them.
  4. The instructor signs in through the SIS's hosted page, sees the live logo and the five nav
     items, adds an extra session, takes attendance with the camera, confirms the model's mark,
     ends the session and finalizes it.
  5. The warning letters arrive in Mailpit for each absent student and their instructor, while
     WhatsApp is recorded as failed.
  6. An exam: arrivals, **a paired tablet streaming with only its code**, the register settled
     by hand, and the exam-absence notices.
  7. The drop decisions appear grouped under the course, and a No sends a reminder.
  8. A **Yes removes the student from the SIS roster first**.
  9. The reports show the chain, and nothing but the three pushed notice types was emailed.
  10. A student sees their own record and nobody else's.
- **Two videos, one identity.** `make_y4m.py --limit 3` (the first photographs) feeds the
  enrollment camera, and `--skip 3` (the rest) feeds the classroom and exam cameras. The model
  therefore never matches a face against the picture it was enrolled with. Chromium reads the
  videos as its webcam; everything after the sensor is real.
- **`security.spec.js`** is read-only. It checks:
  - the headers on both UIs, and that a browser really refuses to frame the SIS login;
  - that a forged callback leaves no session;
  - that an unsigned token is refused and the two token kinds are kept apart;
  - CORS in both directions on both APIs, and that a foreign page is refused the event socket;
  - the API headers and the admin login cap.
- **Guards:** nothing that writes runs unless `E2E_ALLOW_MUTATIONS=1`, and the SIS drop also
  needs `E2E_ALLOW_SIS_MUTATIONS=1`. Expectations are read from the SIS at run time (D-TEST-2).
- The SIS's own specs (`SIS/frontend_sis/e2e/`: hosted login and director console) run against
  the same stack. The root `README.md` explains how to stand one up.

### 10.7 Deployment requirements
1. **TLS** for both UIs and both APIs: the camera needs a secure context, and tokens and
   passwords are in transit.
2. Serve each `dist/` with its nginx config (`marsad/frontend/nginx.conf`, `SIS/frontend_sis/deploy/nginx.conf`), or with equivalent headers and SPA fallback.
3. `CORS_ORIGINS` on each API is exactly its own UI's origin. `ALLOWED_REDIRECT_URIS` on the SIS
   is exactly Mrsad's `/auth/callback`.
4. `ENVIRONMENT=production` on Mrsad, so the API docs are not served.
5. **One** uvicorn worker (§6, R10), with `INFERENCE_WORKERS` sized to the number of room cameras
   (§8.7).
6. Secrets come from a secret store: the SIS private key, `SERVICE_KEY` / `SIS_SERVICE_KEY`,
   `ADMIN_JWT_SECRET`, and the SMTP and Twilio credentials.
7. **Behind a reverse proxy, uvicorn must see each client's real address.** Both limiters (§10.3)
   key on it. uvicorn trusts `X-Forwarded-For` only from 127.0.0.1 by default, so a proxy on
   another host needs `--forwarded-allow-ips=<proxy address>`. Without that, every client shares
   the proxy's address: one person's wrong pairing codes would lock out every tablet in the hall,
   and wrong passwords would lock out everyone trying that admin email.

### 10.8 Deliberately not built: a full-stack compose file
This was offered as optional and declined (D-SEC-7), for two reasons:
- The Mrsad API image would carry torch, facenet-pytorch installed `--no-deps`, ultralytics, and
  weights that are not in git: several GB.
- The stack needs an ordered first run (keypair, migrations, seed, an admin, a shared service
  key, Mailpit), which a compose file would hide rather than explain.

The per-system compose files start the databases, and the root README gives the verified start
order.
