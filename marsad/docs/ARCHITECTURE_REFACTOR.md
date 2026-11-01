# Architecture refactor — audit and plan

*Status: **the refactor steps are done for Mrsad** (2026-10-10). Steps 0–3 and the pure-move
parts of 4a (the WebSocket split), 4b (the ticker's jobs) and 5 (the Mrsad UI into `shared/` and
`features/`) were done first. Then the Mrsad-only pass finished the rest: the inference pool's
move into core, proctoring's R2 split, the shared camera-stream hook, per-feature `api.js`, and
4c's one commit-then-deliver step (§8, "The Mrsad-only pass, phase 1"). Still parked: 4a's
CameraBinder registry and loop rework, and 4b's TickJob registry. Step 6 (the SIS) is
cancelled: the mock SIS is deliberately not refactored. Steps 7 and 8 were done by the cleanup
that followed ([CLEANUP_REPORT.md](CLEANUP_REPORT.md)): the docs describe the final layout,
and the aliases are gone, except two kept for the team's review. The plan was corrected three
times along the way (§8). Four characterization tests were added, each written and passing
before the change it guards. Existing tests changed only when the aliases went: import lines,
one patch-target string and one dynamic-import string, each proved to bind the same objects.*

*Update, 2026-10-13: the last two aliases and the four old-layer folders that still held an entry
module are gone too. The final structure is in §8, "The last moves".*

**Written:** 2026-09-26, after Phase 10. Every behaviour across the ten phases is built and
verified (see [PROGRESS.md](PROGRESS.md)).

**The ground rule for everything below:**
- This is a **refactor, not a rewrite**. Every existing test, and every verified end-to-end flow,
  must keep passing **unchanged**.
- **A test is never modified to make a refactor pass.** If a move breaks a real test, the move is
  wrong.

**The two standards audited against:**
1. **Feature-based architecture.** Each domain feature holds its own routes, models, service logic
   and schemas together. The features are attendance, proctoring, absence automation, enrollment,
   reporting, scheduling and auth, plus the SIS equivalents. Only genuinely shared code lives in
   core: the database session, the SIS client, config and auth. Features import core; core never
   imports a feature.
2. **SOLID**, with Dependency Inversion expected to be the most violated. Liskov and Interface
   Segregation findings are recorded only where they are real. No hierarchy is invented to satisfy
   the letter of a principle.

**Method.** The audit read every module directly. It built each package's internal import graph
from its `import` statements, and inventoried everything the tests couple to (§3). Every finding
cites a file and, where it matters, a line. Line numbers are as of this date.

---

## 1. The current structure, as it actually is

### 1.1 Mrsad backend: layered by technical type
```
marsad/backend/app/                                   11,607 lines
  main.py (236)  cli.py (97)
  core/      auth 159 · config 199 · database 41 · errors 119 · passwords 22 · rate_limit 69 ·
             security_headers 43 · sis_client 339
  api/       admin 139 · attendance 404 · automation 270 · deps 129 · enrollment 268 · exams 438 ·
             health 67 · identity 90 · reports 152 · router 26 · scheduling 174 · sync 15
  services/  absence_automation 383 · access 43 · attendance_service 455 · branding_service 48 ·
             drop_decisions 261 · enrollment_service 192 · exam_absences 167 · exam_service 522 ·
             identity_service 87 · live_attendance 184 · live_proctoring 342 · recognition_service 102 ·
             reporting_service 720 · scheduling_service 217 · sync_service 542 · tenant_service 84
             notifications/  channels 198 · service 179 · templates 81
  schemas/   admin 70 · attendance 139 · automation 92 · common 57 · enrollment 69 · exam 127 ·
             identity 79 · reports 170 · scheduling 115
  models/    academic 119 · attendance 122 · automation 85 · base 56 · embedding 33 · enums 109 ·
             exam 130 · logs 62 · people 51 · platform_admin 20 · tenant 31
  ws/        exam_sessions 112 · hub 101 · routes 549 · sessions 126
  workers/   inference 367 · periodic_sync 41 · ticker 221
marsad/backend/tests/                                 8,605 lines, 22 test modules + conftest,
                                                      fake_sis, fake_inference
```

No folder corresponds to a feature. Each feature is spread across the layers:

| Feature | Where its code lives today |
|---|---|
| Scheduling | `api/scheduling.py`, `services/scheduling_service.py`, `schemas/scheduling.py`, `models/attendance.py` (`AdhocAttendanceSession`) |
| Attendance | `api/attendance.py`, `services/attendance_service.py`, `services/live_attendance.py`, `schemas/attendance.py`, `models/attendance.py`, `ws/sessions.py`, `ws/routes.py` (`_bind` attendance branch, `_open_live`, `_stream`), `workers/ticker.py` (`end_overdue_sessions`) |
| Proctoring | `api/exams.py`, `services/exam_service.py`, `services/exam_absences.py`, `services/live_proctoring.py`, `schemas/exam.py`, `models/exam.py`, `ws/exam_sessions.py`, `ws/routes.py` (`_open_live_exam`, `_stream_exam`, the `camera_code` path), `workers/ticker.py` (two jobs). That is **8 files in 6 folders.** |
| Absence automation | `api/automation.py`, `services/absence_automation.py`, `services/drop_decisions.py`, `schemas/automation.py`, `models/automation.py`, `models/logs.py` (`ManualOverrideLog`) |
| Notifications | `services/notifications/*`, `models/logs.py` (`NotificationLog`), `api/automation.py` (the `/notifications` read API), `api/health.py` (channel flags) |
| Enrollment | `api/enrollment.py`, `services/enrollment_service.py`, `services/recognition_service.py`, `schemas/enrollment.py`, `models/embedding.py` |
| Reporting | `api/reports.py`, `services/reporting_service.py`, `schemas/reports.py` |
| Identity / auth | `core/auth.py`, `api/deps.py`, `services/identity_service.py`, `services/access.py`, `api/identity.py`, `schemas/identity.py`, `services/branding_service.py`, and `api/scheduling.py` (`TeachingUser`) |
| Platform Admin / tenants | `api/admin.py`, `services/tenant_service.py`, `schemas/admin.py`, `models/tenant.py`, `models/platform_admin.py`, `cli.py` |
| SIS sync | `services/sync_service.py`, `api/sync.py`, `workers/periodic_sync.py`, `schemas/common.py` (`SyncResult`) |

### 1.2 ML package: already feature-shaped (leave it alone)
- `marsad/ML/mrsad_ml/` (1,121 lines) holds:
  - `recognition/`: `embedder`, `face_detector`, `matcher`;
  - `proctoring/`: `object_detector`, `tracking`;
  - `attendance_logic.py` and `proctoring_logic.py`.
- It is pure logic, with no HTTP and no database, and its tests import these paths.
- **No move is proposed.**

### 1.3 Mrsad frontend: layered by type
```
marsad/frontend/src/                                  5,426 lines (excluding tests)
  App.jsx main.jsx
  api/        client.js 59 · ws.js 123
  auth/       AuthContext.jsx · context.js · session.js · sisLogin.js
  components/ BrandLogo · DropPrompts 122 · Footer · Header · LoginLayout · Pieces · Shell ·
              ThemeToggle · UserMenu
  hooks/      useCamera.js · useTheme.js
  pages/      Attendance 265 · AuthCallback · CameraStation 156 · CourseSettings 175 · Dashboard ·
              Enrollment 335 · Help 506 · Home · LiveAttendance 334 · NotFound · Notifications 105 ·
              Proctoring 526 · Reports 548 · admin/{AdminConsole 164, AdminLogin 74}
  styles/     global.css 820 · tokens.css
```

### 1.4 Mock SIS backend: already grouped per resource
```
SIS/backend_sis/src/                                  1,659 lines (with scripts)
  app.js config.js db.js server.js
  middleware/ authenticate.js · errorHandler.js
  routes/     auth · universities · semesters · students · instructors · courses · sections ·
              enrollments   (one *.routes.js each)
  utils/      access · errors · jwt · lookups · serialize · validate
  prisma/     schema.prisma · migrations/ · seed.js
```

Each route handler does five things inline: validation, authorization, Prisma access, the
resource's rules and serialization. For a mock of this size that is largely appropriate.
§2.1 S9 names the one place where it is not.

### 1.5 Mock SIS frontend: layered by type
- `src/pages/`: Courses, Instructors, Login, Sections (543 lines), Students, Universities
- `src/components/`: ErrorMessage, Layout, RequireDirector, useLoad
- `src/auth/`: AuthContext, context, hostedLogin, navigation, session
- `src/api/client.js`

---

## 2. Violations found

### 2.1 Feature structure and dependency direction
| # | Finding | Where |
|---|---|---|
| S1 | The backend is layered by technical type; no folder is a feature (§1.1) | `app/api`, `app/services`, `app/schemas`, `app/models`, `app/ws`, `app/workers` |
| S2 | **Schemas import services**, the reverse of the intended direction. The imported names are plain data types or a validator that belong with the schema or the feature | `schemas/admin.py:9` → `tenant_service.is_valid_timezone`; `schemas/attendance.py:17` → `attendance_service.AttendanceRecord, RosterEntry`; `schemas/common.py:9` → `sync_service.SyncResult`; `schemas/scheduling.py:10` → `scheduling_service.ScheduledSession` |
| S3 | **Domain services import the WebSocket package.** `ws/hub.py` is really a shared in-process event bus, and the two registries are feature state | `services/drop_decisions.py:44`, `services/live_attendance.py:26-27` (`ws.hub`, `ws.sessions`), `services/live_proctoring.py:38-39` (`ws.exam_sessions`, `ws.hub`) |
| S4 | **A shared auth dependency is defined inside one feature**, and four features import it from there | `TeachingUser` at `api/scheduling.py:35`; imported by `api/attendance.py:18`, `api/automation.py:15`, `api/exams.py:15`, `api/reports.py:16` |
| S5 | **Shared identity and RBAC sit among the feature services** and are imported by nearly every feature | `services/identity_service.py` (`Principal`, `resolve_principal`), `services/access.py` (`visible_sections`) |
| S6 | **One module mixes shared WebSocket protocol with two features' camera logic** | `ws/routes.py` (549 lines): origin check, first-message auth and close (shared); `_bind`, `_open_live` and `_stream` (attendance); `_open_live_exam` and `_stream_exam` (proctoring); pairing-code redemption (proctoring) |
| S7 | **The ticker is a cross-feature orchestrator** that imports six services from three features | `workers/ticker.py:33-45` |
| S8 | **Two features share one route module**: absence automation and the notifications read API | `api/automation.py:232` and `:260` (`/notifications`, `/notifications/channels`) |
| S9 | **SIS: the drop rule, Mrsad's one write, lives inside a route handler.** That covers who may drop, the service-key requirement for instructors and the idempotency | `SIS/backend_sis/src/routes/enrollments.routes.js:91-122` |
| S10 | **Frontend is split by type.** A feature-only component sits in shared `components/` (`DropPrompts.jsx`, which belongs to automation), and one page file holds four components | `src/pages/`, `src/components/DropPrompts.jsx`, `src/pages/Proctoring.jsx` (`Proctoring`, `StartExam`, `LiveExam`, `PairedCameras`) |

### 2.2 Single Responsibility
| # | Finding | Where |
|---|---|---|
| R1 | **Use-case orchestration lives in HTTP handlers** (detail below the table) | `api/attendance.py:263-300`; the post-commit tail at `api/attendance.py:284`, `api/automation.py:203`, `api/exams.py:240`, `api/exams.py:285`, `workers/ticker.py:143` |
| R2 | **`exam_service.py` has three distinct jobs:** the exam lifecycle (start, record recognition, grace window, end); device credentials (issue, redeem and list camera codes, with bcrypt); and event review | `services/exam_service.py` (522 lines): `issue_camera_code`/`redeem_camera_code`/`camera_tokens_for` at 398–477, `events_for`/`review_event` at 478–522 |
| R3 | **The absence state machine mixes the decision with composing the notices.** The decision rules are already pure (`should_warn`, `should_prompt`), which is good. Around them, `run_for_absence` also builds recipients, composes messages, queues rows and creates the prompt. Mild, and in the most sensitive code in the project (§6) | `services/absence_automation.py:204-315` |
| R4 | **Transaction ownership is split in the SIS drop.** `decide_yes` commits the session itself on the failure path, but leaves the commit to the caller on success. This is **load-bearing**: without it, `sis_failed` would roll back with the error. Recorded, **not** to be "fixed" by a structural refactor | `services/drop_decisions.py:88-100` |
| R5 | **Each camera stream loop does five jobs:** framing, the database lookup, the inference call, the domain call and the ack format | `ws/routes.py` `_stream` (473–544), `_stream_exam` (336–417) |
| R6 | **`reporting_service.py` holds five reports in one module.** Cohesive, just large | `services/reporting_service.py` (720 lines) |
| R7 | **`apply_snapshot` is one long function** (~260 lines) with a single job. Long, but also sensitive (D-SYNC-2, one transaction) | `services/sync_service.py:192-454` |
| R8 | **Frontend pages mix data access with rendering,** and the camera-stream glue is copied between pages | Inline `request('/api/...')` calls: `Proctoring.jsx` 10, `Attendance.jsx` 7, `Reports.jsx` 6, `LiveAttendance.jsx` 6. Duplicated start/stop streaming in `LiveAttendance.jsx:60-87` and `Proctoring.jsx:250-275` |

**R1 in detail.** `api/attendance.py:263-300`, the Finalize handler, does seven things:
1. finalize the session;
2. run the automation;
3. commit;
4. schedule delivery of the notices;
5. publish drop prompts;
6. close the live session;
7. publish the new state.

The same "commit, then deliver and publish" tail is hand-wired in **five places**. D-EXAM-3 records
a real Phase 8 bug caused by this duplication: two of three callers delivered one set of notices
and dropped the other, so warning letters sat `pending` for ever.

### 2.3 Dependency Inversion
| # | Finding | Where |
|---|---|---|
| D1 | **Business logic depends on the concrete `SISClient` class.** It is injected, which is good, but typed as the concrete httpx-backed class. Tests can therefore substitute the SIS only at the HTTP transport (`tests/fake_sis.py` via respx). `core/sis_client.py` must remain the **only** implementation that talks to the SIS (root CLAUDE.md invariant 1); a port does not add a second integration point | `services/drop_decisions.py:30, 69, 82`; `services/sync_service.py:28` (`fetch_snapshot`, `SyncService`); `services/tenant_service.py:12`; `services/branding_service.py:12`; `core/auth.py:20`; `ws/routes.py:37`; `api/deps.py:16` |
| D2 | **Features depend on the concrete `InferencePool`** (a spawn process pool). As a result, the test double has to *inherit* the real pool, process machinery included (see L1) | `services/enrollment_service.py:28`, `api/enrollment.py:36`, `api/health.py:13`, `ws/routes.py:43` |
| D3 | **Notifications mostly already follow the principle.** No feature calls Twilio or SMTP: features only *queue* log rows, and the adapters sit behind the `Channel` ABC. The one gap is minor: `deliver()` and its callers type-hint the concrete `Channels` aggregate rather than a small protocol | `services/notifications/channels.py` (`Channel`, `EmailChannel`, `WhatsAppChannel`), `service.py:127-133` |
| D4 | **The clock is not always injected.** `main.py:162` states that nothing but `app.state.clock` reads the time, but seven places read the wall clock. Fixing them **changes behaviour under test** (camera frames and ticker passes would start following the frozen clock). They are listed, not fixed; see §7 | `api/admin.py:68`, `core/auth.py:124`, `services/notifications/service.py:177`, `services/sync_service.py:108`, `workers/ticker.py:206`, `ws/routes.py:370`, `ws/routes.py:506` |

### 2.4 Open/Closed
| # | Adding this variant… | …means editing working code in |
|---|---|---|
| O1 | a notification channel (say, SMS) | `channels.py:177-188` (`Channels.__init__`, `__iter__`, `by_name`), `service.py:96` (the channel loop in `queue()`), `service.py:49-50` (`Recipient.address_for`, an if/else on the channel), and `api/health.py` (fields named `email`/`whatsapp`). The enum value and the DB CHECK constraint must change as well; that part is legitimate, since the data model has to know the channel |
| O2 | a proctoring check | `mrsad_ml/proctoring_logic.py` (the `EventType` literal, `ALL_TYPES`, the `Durations` fields and `for_type`, and the if-chain in `observations_for_seat`), plus `services/live_proctoring.py:57`, `core/config.py`, the enum and CHECK constraint, and the UI label. `ProctoringWatcher` itself is already generic over event types |
| O3 | a new kind of camera session | `ws/routes.py` in two places: `_bind` (`if kind == "exam"`) and the dispatch in `camera_socket` |
| O4 | a new timed transition | `workers/ticker.py:206-212` (`run_ticker` hard-codes its three jobs) |

### 2.5 Liskov and Interface Segregation (the real ones only)
| # | Finding | Where |
|---|---|---|
| L1 | **The inference stub inherits the real pool only to satisfy a type hint.** It overrides `status` with a `type: ignore[override]` (it returns `str`, not the `PoolStatus` literal). Behaviourally it substitutes fine. The inheritance is a symptom of D2, not a design choice | `tests/fake_inference.py:133` (`StubInferencePool(InferencePool)`) |
| I1 | **`SISClient` is a fat interface, and each consumer uses a thin slice of it** (breakdown below the table) | `core/sis_client.py:158-339` |
| — | **Not a violation:** `Channel` → `EmailChannel` / `WhatsAppChannel` is a genuine, substitutable abstraction with two outcomes (return, or raise `DeliveryError`). It stays | `services/notifications/channels.py` |

**I1 in detail.** Each consumer of `SISClient` uses only this much of it:

| Consumer | Methods it uses |
|---|---|
| `drop_decisions` | `drop_enrollment` |
| `branding_service`, `tenant_service` | `get_university` |
| `core/auth` | `get_public_key` |
| `api/identity` | `get_userinfo` |
| `api/health` | `check_health` |
| `sync_service` | the nine §3.5 reads: `get_university`, the `list_*` calls, `get_schedule`, `get_roster` |

---

## 3. What the tests couple to

This inventory is what constrains every move. Tests reach into the code in five ways:

- **Module paths.** Backend tests import about 25 paths:
  - `app.models`, `app.models.enums`, `app.models.embedding`
  - `app.services.{absence_automation, attendance_service, exam_service, exam_absences,
    live_attendance, scheduling_service, recognition_service, identity_service}` and
    `app.services.notifications.{service, templates, channels}`
  - `app.core.{sis_client, errors, config, rate_limit, passwords, auth}`
  - `app.workers.{ticker, inference}`, `app.ws.{sessions, hub}`, `app.main`, `app.cli`
- **String monkeypatch targets** (in `tests/test_security.py`):
  - `"app.api.admin.verify_password"`
  - `"app.services.exam_service.verify_password"`
- **`app.state` names:**
  - `db`, `event_hub`, `live_sessions`, `live_exams`, `inference_pool`, `sync_service`
  - `sis_client`, `channels`, `clock`, `settings`, `branding_service`
- **Private members:** `sis_client._public_key_fetched_at`, `branding_service._ttl` and
  `core.errors._unhandled_error_handler`.
- **Function names:** the ticker jobs `end_overdue_sessions`, `close_due_grace_windows` and
  `end_overdue_exams`, imported from `app.workers.ticker`.
- **Constructors.** Tests build these classes directly, so each signature is frozen:
  - `create_app(...)`, whose keyword arguments are used by `tests/conftest.py`;
  - `SISClient(...)` (for example `public_key_ttl_seconds=`), `Settings(...)`;
  - `Channels(settings)`, `EmailChannel(settings)`, `WhatsAppChannel(settings)`;
  - `EventHub()`, `FailureRateLimiter(...)`, and `ProctoringWatcher(...)` from the ML package.
- **Attributes:** tests also read `channels.email` and `channels.whatsapp`. The O1 channel
  registry must keep both attributes alongside its new generic API.

The SIS and the frontends couple much less:
- **SIS backend tests** import only `src/app.js`, `src/config.js`, `src/db.js`,
  `src/utils/jwt.js` and `src/utils/serialize.js`. Every route is reached through `app.js`.
- **Both frontends' tests** render `<App/>` through `test/utils.jsx`, so moving a page never
  touches them. The exceptions import a module by relative path: `src/auth/sisLogin.test.js`
  (Mrsad), and the tests of `api/client.js`, `auth/hostedLogin.js` and `auth/navigation.js` (SIS).
- **The e2e suites** couple to HTTP routes, payloads, `aria-label`s and visible text, never to
  module paths.

### The consequence: compatibility aliases, not re-exports
Every moved backend module leaves behind a two-line module at its old path. That module makes the
old name **the very same module object** as the new one:

```python
# app/services/exam_service.py — compatibility alias (ARCHITECTURE_REFACTOR.md §3)
import sys
from typing import TYPE_CHECKING

from app.features.proctoring import lifecycle as _moved

if TYPE_CHECKING:  # the type checker cannot follow sys.modules; at runtime this IS the moved module
    from app.features.proctoring.lifecycle import *  # noqa: F403

sys.modules[__name__] = _moved
```

The `TYPE_CHECKING` block was added in Step 1a (Amendment 1). mypy cannot follow a runtime
`sys.modules` swap, so without it every not-yet-moved module that still imports an old path
fails `mypy --strict`. The block is never executed at runtime.

Because the old and new names are one object, all of these keep working:
- `import app.services.exam_service`;
- `from app.services import exam_service`, since the import system sets the package attribute
  from `sys.modules` after loading;
- `monkeypatch.setattr("app.services.exam_service.verify_password", …)`, which patches the
  module the code actually reads from;
- private-member access.

So **no test changes**.

A plain re-export (`from new import *`) would look equivalent and would silently break the two
string monkeypatches, because the patch would land on a copy the code never reads. Those two
tests are the canary for a wrongly written alias.

Rules for aliases:
- **Alias modules, never packages.** A package keeps a real `__init__.py`, and each submodule is
  aliased individually.
- **Production code imports only the new paths.** Aliases exist for tests alone. A gate checks
  that no module under `app/` imports an alias path.
- **Frontend moves leave a one-line ESM stub** (`export * from '…new path…'`) at any path a test
  imports directly. There is no monkeypatching by path in either frontend, so a re-export is
  enough there.

---

## 4. Target structure

### 4.1 Mrsad backend
```
app/
  main.py                 composition root only: builds the shared services, mounts each feature's router
  cli.py
  core/                   SHARED — imported by features, never imports one
    config.py database.py errors.py passwords.py rate_limit.py security_headers.py
    auth.py               JWT verification: not moved, not edited (§6)
    sis_client.py         the ONLY SIS I/O — path unchanged (root CLAUDE.md names it)
    sis_ports.py          NEW  Protocols: SISIdentity (get_public_key, get_userinfo),
                               SISDirectory (the §3.5 reads), SISRosterWriter (drop_enrollment)   [D1, I1]
    schemas.py            APIModel, the sync result, and the shared reference-data summaries
                          (Amendment 2)
    deps.py               DBSession, Now, AppSettings, SIS, Sync, UniversityUser, TeachingUser,
                          DirectorUser, PlatformAdminUser                                   [S4]
    orm.py                the declarative Base and mixins (from models/base.py)       [Amendment 1]
    enums.py              the shared enums (from models/enums.py)                     [Amendment 1]
    identity/             principal.py (Principal, resolve_principal), access.py (visible_sections),
                          platform_admin.py (the PlatformAdmin model)            [S5, Amendment 1]
    inference.py          InferencePool + NEW FaceInference Protocol                        [D2, L1]
    realtime/
      hub.py              EventHub, Event                                                   [S3]
      protocol.py         origin check before accept, first-message auth, RefusedError, close
      routes.py           /ws/events; /ws/camera dispatching to a registered CameraBinder    [S6, O3]
    notifications/
      channels.py         Channel ABC + EmailChannel/WhatsAppChannel (no registry: O1 is not planned, §5.3)
      outbox.py           queue() and deliver()
      templates.py
    effects.py            NEW  AfterCommit: the one place that delivers queued notices and
                               publishes events once the transaction has committed          [R1]
    ticker.py             runs the TickJobs that features register                          [O4, S7]
    audit/models.py       NotificationLog, ManualOverrideLog (written by several features)
    reference/            SIS-mirrored data every feature reads, and the sync that maintains it
                          (Amendment 1): tenant.py (University), people.py (Student, Instructor),
                          academic.py (Semester, Course, CourseSection, SectionSchedule,
                          InstructorAssignment, SectionEnrollment), sync.py (SyncService,
                          fetch_snapshot, apply_snapshot), periodic_sync.py
  models/                 the aggregator: imports every model so Alembic sees one metadata, and
                          keeps `from app.models import X` working. Features import their own
                          models, never the aggregator.
  features/
    admin/                routes.py (login, universities), tenants.py, schemas.py, models.py (PlatformAdmin)
    identity/             routes.py (/me, /branding, /sections), branding.py, schemas.py
    sync/                 routes.py (the director's "Sync now"), schemas.py — the sync itself is
                          core (Amendment 1)
    scheduling/           routes.py, service.py, schemas.py, models.py (AdhocAttendanceSession)
    attendance/           routes.py, service.py, live.py, live_state.py, camera.py (CameraBinder),
                          jobs.py (end_overdue_sessions), schemas.py, models.py
    enrollment/           routes.py, service.py, recognition.py, schemas.py, models.py (FaceEmbedding)
    proctoring/           routes.py, lifecycle.py, camera_pairing.py, events.py, absences.py,  [R2]
                          live.py, live_state.py, camera.py, jobs.py, schemas.py, models.py
    absence_automation/   routes.py, state_machine.py, decisions.py, schemas.py, models.py
    notifications/        routes.py (the notifications log and channel status)              [S8]
    reporting/            routes.py, exam_report.py, daily_digest.py, semester_summary.py,  [R6]
                          history.py, student_records.py, schemas.py
    health/               routes.py
```

Notes on the choices:
- **The old paths stay as aliases (§3).** That covers `app/api/*`, `app/services/*`,
  `app/schemas/*`, `app/ws/*` and `app/workers/*`, as well as `app/models/*.py` and
  `models/enums.py`.
- **Reference data is shared, not owned by sync.** Sync *writes* these tables, but every feature
  *reads* them and holds foreign keys into them. Almost every foreign key in the schema points at
  students, course sections, universities, courses, instructors or semesters, and features depend
  on them, never the reverse.
- **The two audit tables are shared.** `NotificationLog` is written by the outbox, and
  `ManualOverrideLog` by attendance overrides and drop decisions.
- **Moving a model class changes no schema.** `alembic check` must report no drift after every
  move (§5).
- **Enums split per feature later, if at all.** `app.models.enums` stays importable either way.

### 4.2 ML package
**No change.** It is already organized by feature and has no layering problem.

### 4.3 Mrsad frontend
```
src/
  app/        App.jsx, main.jsx                         (routes and providers only)
  shared/     api/{client.js, ws.js}
              auth/{AuthContext.jsx, context.js, session.js}
              layout/{Shell, Header, Footer, UserMenu, ThemeToggle, BrandLogo, LoginLayout}
              ui/Pieces.jsx
              hooks/{useCamera.js, useTheme.js, useCameraStream.js (NEW)}           [R8]
              styles/{tokens.css, global.css}
  features/   auth/{Home, AuthCallback, sisLogin.js}
              admin/{AdminLogin, AdminConsole}
              dashboard/Dashboard
              attendance/{Attendance, LiveAttendance, ExtraSessions, api.js}
              enrollment/{Enrollment, api.js}
              proctoring/{Proctoring, StartExam, LiveExam, PairedCameras, CameraStation, api.js}
              automation/{CourseSettings, DropPrompts, Notifications, api.js}         [S10]
              reporting/{Reports, api.js}
              help/Help
  test/       setup.js, utils.jsx                       (unchanged)
```
- **`api.js` in each feature** holds its TanStack Query hooks, so pages render and hooks fetch.
- **Test files stay where they are**, including `pages/*.test.jsx`. `auth/sisLogin.js` becomes a
  re-export stub, because `sisLogin.test.js` imports it directly.
- **`global.css` stays one file** (see §7).

### 4.4 Mock SIS backend
```
src/
  app.js config.js db.js server.js                      (paths unchanged — tests import them)
  middleware/ authenticate.js · errorHandler.js         (shared, unchanged)
  utils/      access · errors · jwt · lookups · serialize · validate   (shared, unchanged)
  features/   auth/auth.routes.js · universities/… · semesters/… · students/… · instructors/… ·
              courses/… · sections/… · enrollments/{enrollments.routes.js, enrollments.service.js}  [S9]
  prisma/     schema.prisma · migrations/ · seed.js     (unchanged: Prisma's own layout)
```
- **Only the drop rule gets a service module.** Wrapping every Prisma call in a repository would
  add ceremony to a 1,659-line mock without adding value.
- **`schema.prisma` stays one file**, because the migration tooling and `prisma.config.js` depend
  on it.

### 4.5 Mock SIS frontend
- `src/features/{auth (Login, hostedLogin, navigation), universities, students, instructors,
  courses, sections}` and `src/shared/{api, auth, components}`.
- Re-export stubs go at `auth/hostedLogin.js`, `auth/navigation.js` and `api/client.js`, the
  three paths its tests import.

---

## 5. The refactor plan: one unit at a time

Each step is **one reviewable commit**. It is stopped and verified before the next begins, and
the team stages and commits it (root CLAUDE.md).

### 5.1 The gate: identical for every step
A step is done only when **all** of the following hold:

1. **Every existing suite passes, unchanged:**
   - backend `pytest`: 393 tests at Step 0, 517 from Step 3g on (re-anchored, §8), plus the 5
     live-SIS tests run against a freshly seeded SIS;
   - backend `ruff check`, `ruff format --check` and `mypy --strict`;
   - Mrsad and SIS frontends: `vitest`, `eslint` and `vite build`;
   - SIS backend: `npm test` and `npm run lint`.
2. **The contract is frozen:**
   - the `app.openapi()` JSON is byte-identical to the Step 0 baseline;
   - the route table is identical;
   - `alembic check` reports no drift.
3. **No test changed:** `git diff --stat` over `marsad/backend/tests/`, `SIS/backend_sis/tests/`,
   `**/*.test.*` and both `e2e/` folders is empty.
4. **Aliases are for tests and not-yet-moved code only** (as amended, §8):
   - no module under `app/core/` imports an alias path or the `app.models` aggregator;
     `core/auth.py` is the single recorded exception;
   - every module moved in the current step imports only new paths;
   - the remaining alias imports elsewhere are counted, the count only goes down, and it reaches
     zero by the end of Step 3.
5. **The e2e suite passes** for steps marked ▲, which touch runtime wiring:
   - `full-chain.spec.js`, `security.spec.js` and the SIS specs;
   - run on a **throwaway stack**: throwaway databases, Mailpit, the production builds;
   - the stack is torn down afterwards, with no orphaned processes or containers.

If a step breaks a test, the step is reverted and rethought. The test is not edited.

### 5.2 Steps
**Step 0 — the safety net.** No production code changes.
- Record the baselines: the OpenAPI JSON, the route table and the suite counts, in the session
  scratchpad, outside the repo.
- Spike the alias mechanism on one leaf module (`services/branding_service.py` →
  `features/identity/branding.py`). Show that its tests, including the private `_ttl` access,
  pass untouched.

**Step 1 — the shared kernel** (as amended, §8). Five sub-steps, in dependency order, each
behind the gate:
- **1a.** `ws/hub.py` → `core/realtime/hub.py` (S3).
- **1b.** The ORM kernel into core:
  - `models/base.py` → `core/orm.py`, and `models/enums.py` → `core/enums.py`;
  - `models/{tenant, people, academic}.py` → `core/reference/`;
  - `models/platform_admin.py` → `core/identity/platform_admin.py`.
- **1c.** Sync into core: `services/sync_service.py` → `core/reference/sync.py`, and
  `workers/periodic_sync.py` → `core/reference/periodic_sync.py`.
- **1d.** Identity into core: `services/identity_service.py` → `core/identity/principal.py`, and
  `services/access.py` → `core/identity/access.py` (S5).
- **1e.** The guards into core: `api/deps.py` → `core/deps.py`, plus `TeachingUser` from
  `api/scheduling.py` (S4). The branding provider moves out to `features/identity/deps.py`,
  since core must not import a feature.

S2 is no longer part of Step 1. Each of those four types lands in the same feature as the schema
that uses it, in Step 3, where the reversed import disappears without an extra move.

**Step 2 — ports, with no runtime change** (D1, D2, I1, L1).
- Add `core/sis_ports.py` (three Protocols) and the `FaceInference` Protocol.
- Narrow consumers' type hints from the concrete classes to the ports.
- Protocols are structural, so nothing at runtime changes. mypy proves that `SISClient`,
  `InferencePool` and the tests' `StubInferencePool` all satisfy them.

**Step 3 — the features, lowest risk first.** Function bodies move **byte-identically**: a move
is a move, not a chance to tidy.

| Sub-step | Feature | Notes |
|---|---|---|
| 3a | scheduling | |
| 3b | reporting | split into one module per report (R6) |
| 3c | enrollment | includes `FaceEmbedding` and `recognition_service` |
| 3d | identity, admin and sync ▲ | the `app.api.admin` alias keeps its monkeypatch working |
| 3e | notifications | into `core/notifications` (`service.py` becomes `outbox.py`), with `models/logs.py` → `core/audit/models.py`; the read API into `features/notifications` (S8); `api/health.py` → `features/health` (§8, Step 3e). The channel registry (O1) was dropped (§5.3) |
| 3f | attendance ▲ | `api/attendance`, `services/{attendance_service, live_attendance}`, `ws/sessions` (→ `live_state`), `schemas/attendance` and `models/attendance` into `features/attendance`. The models stay in the feature (Amendment 3) |
| 3g | absence_automation ▲ | a **pure move** of the state machine and drop decisions (§6) |
| 3h | proctoring ▲ | the move first; then the R2 split into `lifecycle` / `camera_pairing` / `events` as its own commit. The `app.services.exam_service` alias keeps its monkeypatch working |

**Step 4 — the cross-cutting design changes.** Only after every move, and one at a time:
- **4a ▲ WebSocket split** (S6, O3, R5): `ws/routes.py` → `core/realtime/{protocol, routes}.py`,
  plus a `CameraBinder` in each of attendance and proctoring, registered by `session_kind`.
- **4b ▲ Ticker registry** (O4, S7): `core/ticker.py` runs `TickJob`s from `attendance/jobs.py`
  and `proctoring/jobs.py`. `app.workers.ticker` stays an alias that still exports the three job
  functions by name.
- **4c ▲ One after-commit dispatcher** (R1): `core/effects.py` replaces the five hand-wired
  "commit, then deliver and publish" sites. This is the one step that reshapes control flow, so
  it gets its own commit and the full e2e run, including the Mailpit counts.

**Step 5 — the Mrsad frontend ▲** (S10, R8).
- Move pages and components into `features/` and `shared/`, with a stub at `auth/sisLogin.js`.
- Extract `useCameraStream`, then move data access into each feature's `api.js`.

**Step 6 — the SIS ▲** (S9). **Cancelled by the team on 2026-10-10:** the mock SIS stands in for a
real university system and is deliberately not refactored; nothing under `SIS/` changes.
- Move the routes into `features/`.
- Extract the drop rule into `enrollments.service.js`, keeping its checks in the same order.
- Then move the SIS frontend.

**Step 7 — the docs.** Rewrite the layout sections of ARCHITECTURE.md, `marsad/CLAUDE.md` and
`SIS/CLAUDE.md` to describe the new structure.

**Step 8 — a team decision:** keep the aliases, or remove them (§7).

### 5.3 Deliberately not planned
- **O2: a `SeatCheck` registry for proctoring checks.** It would touch the ML package and the
  events that instructors review, in order to make room for a variant nobody has asked for.
  Recorded as the design to use when a fourth check is actually needed.
- **R3: extracting the notice composition out of `run_for_absence`.** The gain is small and it
  sits in the most sensitive function in the project. It moves as a unit instead.
- **R7: breaking up `apply_snapshot`.** Long, but one job, and sensitive.
- **O1: a notification channel registry** (dropped at Step 3e, by the team's decision). Of the
  five hard-coded sites in §2.4, two cannot change without changing behaviour:
  - the `email` and `whatsapp` fields of `/api/health` are part of the frozen API contract;
  - `Recipient.address_for` is the data model's own fact about which contact field each channel
    uses.

  What was left is three lines in `Channels` and the channel loop in `outbox.queue()`, which every
  warning letter passes through. If that loop and the registered channels ever disagreed,
  `deliver()` would raise before recording anything and leave rows at `pending`. A new channel
  would still need the enum value and its migration, `address_for` and a health-contract change
  either way.

  **When a third channel is actually needed**, this is the design to use:
  - a tuple of channel classes drives `Channels.__init__`, `__iter__` and `by_name`, with
    `.email` and `.whatsapp` kept as properties;
  - `queue()` loops over `NotificationChannel`;
  - `Channels` refuses to start if any channel value has no implementation;
  - the health contract change is made deliberately.

---

## 6. Risks

### 6.1 Safe, mechanical moves
- Relocating a module behind a `sys.modules` alias, provided the gate passes.
- Adding Protocols and narrowing type hints. No runtime behaviour changes, and mypy checks every
  implementation.
- Splitting `reporting_service.py`. The reports are read-only queries.
- Moving the schemas' shared data types to break the reversed imports.
- Moving frontend files, where tests reach pages only through `<App/>`.
- Moving SIS route files, where tests reach routes only through `app.js`.

### 6.2 Moves that touch working, sensitive logic
These get a pure move only, with bodies byte-identical, plus the full gate and the e2e run:

- **The absence state machine** (`services/absence_automation.py`). Four things are load-bearing:
  - the derived count: `final_absence_count` is never stored, by D-AUTO-3;
  - the `SELECT … FOR UPDATE` on the state row;
  - `>=` on the warning threshold, by D-AUTO-7;
  - the notification `scope` strings, which become part of `notifications_log.dedupe_key`.
    Changing even their formatting would break "exactly once" against rows already in a
    database: a student could receive a second warning letter.
- **The SIS write-path ordering** (`services/drop_decisions.decide_yes`):
  - The order is **SIS first, then local, then the log**, with the commit on the failure path
    (R4). It stays one function.
  - A `SISRosterWriter` port must not wrap, retry or re-type `SISError`. The `except SISError`
    branch is the whole guarantee.
  - The SIS side (`enrollments.routes.js:91-122`) keeps its authorization checks in the same order
    when it is extracted.
- **JWT validation** (`core/auth.py`, and `core/sis_client.py` key caching).
  - Neither is moved or edited. Only type hints change in Step 2.
  - The cached public key, the rate-limited refetch and `_public_key_fetched_at` (which tests read
    directly) must stay exactly as they are.
- **The after-commit dispatcher** (Step 4c). It must keep two guarantees:
  - notices are delivered only after the commit;
  - a drop-prompt alert is published only after the commit.
  
  This duplication has already caused one real bug (D-EXAM-3), and a regression here would show up
  as letters stuck at `pending`. The pending → sent tests and the e2e Mailpit counts catch it.
- **The WebSocket split** (Step 4a). These must survive intact:
  - the origin check before accept;
  - authentication in the first message only;
  - the pairing-code cap on the socket path;
  - early-disconnect handling (D-RT-2), whose tests drive the ASGI app directly.
- **Import cycles and the SQLAlchemy registry**, as model classes move.
  - The schema has only three `relationship()`s. All three sit on `CourseSection`
    (`models/academic.py:63-65`) and are typed through `Mapped[...]` annotations. They move together
    into `core/reference/models.py`, so no relationship crosses a feature boundary.
  - The larger risk is an import cycle between a feature's models and the `app.models` aggregator.
    Features import their own models directly, never through the aggregator.
  - `alembic check` is the tripwire for anything that slips.
- **The alias mechanism itself.** An alias written as a re-export instead of a `sys.modules`
  alias breaks silently, and the two monkeypatch tests are what catch it. The rest of what tests
  touch (§3) must stay: the `app.state` names, the ticker job names and the three private members.
- **Frontend selectors.** Tests and e2e select on `aria-label`s, roles, visible text and a few
  CSS class names (`.card`, `.pill`, `.user-trigger`). None of them may be renamed.

### 6.3 Out of scope: these change behaviour
None of these is part of this refactor. Each needs its own explicit decision:
- **the D4 clock fixes**, which would change what the camera and ticker paths see under test;
- **R4**, transaction ownership in `decide_yes`;
- **corrections to finalized sessions**, which are not built (PROGRESS.md);
- **letting instructors edit thresholds**, which are director-only by the Phase 7 brief
  (PROGRESS.md).

---

## 7. Open decisions for the team
1. **The alias end state** (Step 8). Recommended: (a), because it honours "a test is never
   modified" literally, at the cost of a thin `app/services/` of aliases. The options:
   - **(a)** keep the aliases permanently, so no test file ever changes;
   - **(b)** one final, separately reviewed commit that changes **only import lines** in tests,
     with assertions byte-identical and checked by diff, and then deletes the aliases.
2. **The D4 clock fixes.** Apply them as a separate, behaviour-changing change after the
   refactor, or not at all.
3. **O2 and the CSS split.** Both are deferred. Recommended: revisit O2 when a fourth proctoring
   check is actually wanted. Split `global.css` only alongside visual checks, since no test covers
   styling.
4. **The depth of the SIS service layer.** Recommended: the drop rule only (§4.4).

**Decided by the team on 2026-10-08:**
- **`core/auth.py`'s one alias import and the `app.services.exam_service.verify_password`
  monkeypatch string stay exactly as they are.** Neither that line nor that test is edited during
  the refactor. Revisit both once the whole refactor is finished.
- **R2 (splitting proctoring's `service.py`) is deferred.** It stays recorded as awaiting a team
  decision (§8, Step 3h) and is not started.
- **The failed-drop log line** is fixed after the refactor, as its own one-line commit
  (PROGRESS.md).
- **The full-chain e2e's time window** stays as it is; the e2e runs happen outside it
  (PROGRESS.md).

---

## 8. Amendments

### Amendment 1 — the shared kernel (2026-09-26, found at the start of Step 1)
**What the audit missed.** Step 1 was labelled mechanical. Two of its moves would have made core
import a feature, breaking this document's own rule:
- **`resolve_principal` lazily syncs a user it does not know yet.**
  `services/identity_service.py:17` imports `SyncService`, and it is called at `:76`.
- **The auth guard in `api/deps.py` imports three features:** `SyncService`, `BrandingService`
  (moved in Step 0), and the `PlatformAdmin` model, which the tree had placed in
  `features/admin`.

**The team's decision: sync becomes core.**
- The sync maintains the reference data that every feature reads, and authentication depends on
  it. So `SyncService`, `fetch_snapshot`, `apply_snapshot` and the periodic worker move to
  `core/reference/`, next to the reference models.
- Only the two HTTP entry points stay in features: the director's `/api/sync` and the admin's
  sync.
- `PlatformAdmin` moves to `core/identity/`, because the admin-token guard is core auth.
- The branding provider moves into the identity feature.

**Consequences, recorded rather than left implicit:**
1. **Core-bound modules import from core, never through `app.models`.** That package's
   `__init__` imports every model. Once feature models move (Step 3), a core module importing
   `app.models` would sit in an import cycle. So the ORM base, the enums and the reference models
   move into core first (1b).
2. **A moved module's import statements are rewritten to the new paths.** Everything below the
   import block stays byte-identical, and each sub-step's diff shows only import lines changed.
   The same holds for the auth path: `resolve_principal`, `visible_sections` and both guards
   change their imports and no other line.
3. **`core/auth.py` (JWT verification) is not edited at all**, and stays md5-identical. Its one
   `from app.models.enums import Role` keeps resolving through the alias to the very same `Role`,
   with no cycle: nothing a model imports imports `core.auth`. It is the single recorded
   exception to gate 4. Changing that one import is left as a separate micro-change for the team
   to approve.
4. **Gate 4 is amended** (§5.1). As written, it would have forced import rewrites into every
   not-yet-moved module now, including `drop_decisions.py` and `absence_automation.py`. Now each
   module switches to the new paths in its own move step, with its own before/after tests. The
   count of remaining alias imports must reach zero by the end of Step 3.
5. **S2 moves into Step 3** (see Step 1 above).
6. **Allowed dependencies between features** — until now the plan was silent on this. A feature
   may import another feature's public module only along this acyclic graph, which is what the
   code does today:
   - attendance → scheduling, enrollment (recognition), absence_automation;
   - proctoring → enrollment (recognition), absence_automation;
   - reporting → absence_automation, proctoring;
   - every feature → core.

   There are no cycles, and a step that would create one stops for review. (This graph covers
   services and routes only; model reads across features are in Amendment 3.)

### Amendment 2 — shared response shapes (2026-09-26, found at the start of Step 3a)
**What the plan missed.** Response shapes that more than one feature uses had no home:
- `SessionCourse` and `SessionSectionResponse` were defined in `schemas/scheduling.py`, but
  attendance, proctoring and absence automation all embed them.
- `CourseSummary`, `SemesterSummary` and `InstructorSummary` were in `schemas/identity.py`, and
  scheduling and reporting use them.
- `APIModel`, the base of every response model, was in `schemas/common.py`.

Moving scheduling as planned would have made proctoring and absence automation depend on the
scheduling feature, which is outside the graph Amendment 1 allows.

**The team's decision: `core/schemas.py`.** It holds all of `schemas/common.py` (whose old path
becomes an alias), and the five shared shapes.
- The two modules the shapes left keep **explicit re-exports** (`X as X`), so importers in
  features that have not moved yet keep working, and mypy accepts them.
- Each importer switches to `core/schemas.py` when its own feature moves. The re-exports are
  removed by the end of Step 3, alongside the gate 4 alias count.
- Class names are unchanged, so OpenAPI component names are unchanged. The contract freeze
  verifies this at every step.

**Recorded with it:**
- **`AdhocAttendanceSession` moves to `features/scheduling/models.py`.** The feature table in §1.1
  already assigned it to scheduling, but the target tree had omitted it. Only scheduling uses it,
  and attendance refers to its table by a string foreign key, so the move creates no cycle.
- **The inference pool's move has no step yet.** `workers/inference.py` → `core/inference.py` is in
  the target tree, but no step schedules it. The pool runs spawn workers, which pickle tasks by
  module path, so it needs a step of its own with the full end-to-end run. Until then the
  `FaceInference` Protocol (Step 2) sits beside the pool's own types in `workers/inference.py`.

### Step 3e — what the move settled (2026-09-27)
- **`models/logs.py` moved with the outbox**, to `core/audit/models.py`, where the target tree
  already placed it. The outbox is core, and core may not import the `app.models` aggregator
  (gate 4). `ManualOverrideLog` shares the file and came along. The full DDL is identical.
- **`api/health.py` moved in 3e.** No step scheduled it. It belongs with notifications in §1.1,
  which is why it moved here. Like enrollment, it still imports `workers/inference.py`
  until the pool gets its own step.
- **The read API keeps the OpenAPI tag `automation`.** `features/notifications/routes.py` is
  registered directly after the automation router, so the route order and the OpenAPI document are
  byte-identical to the baseline. Its `_channels` accessor is a copy of the one in
  `api/automation.py`, whose drop-decision route still uses the original. That route is not
  edited here.
- **Gate 4 reaches zero for modules that have no Step 3 move of their own.** `workers/ticker.py` and
  `ws/routes.py` move only in Step 4, so each one's import lines are rewritten as its targets
  move. For example, the ticker's two notification imports changed here. Nothing else in those
  files changes.
- **E2E delivery timing is noisy, and the noise comes from the harness.**
  - Each SMTP connection to the throwaway Mailpit waits about 1.0 s for its banner while Mailpit
    reverse-resolves the client inside Docker. With `--smtp-disable-rdns` the wait is 0.00 s.
  - Under e2e load that lookup sometimes stalls in 5-second steps.
  - A run of the pre-3e code on the same machine stalled the same way (avg 15.0 s against 17.7 s
    and 19.1 s for the moved code).
  - The compiled code of the whole delivery path is identical.

### Amendment 3 — reading another feature's tables (2026-10-06, found at the start of Step 3f)
**What the graph missed.** Amendment 1 called its feature graph acyclic and "what the code does
today", but it was built from service and route imports alone. Model imports go through the
`app.models` aggregator, which hid two reverse edges:
- **The state machine reads attendance's and proctoring's tables.** Its derived count (D-AUTO-3)
  reads `Attendance` and `AttendanceSession` (`services/absence_automation.py:113-120`) and
  `ExamPreAttendance` (`:125-130`). Meanwhile attendance (Finalize, overrides) and proctoring (the
  grace window closing) call the state machine.
- **Reporting reads all three tables.**

There is no Python import cycle, because a model module imports only core. Behaviour is the same
wherever the classes live.

**The team's decision: the models stay in their features.**
- `Attendance` and `AttendanceSession` move to `features/attendance/models.py` in 3f.
- `ExamPreAttendance` moves to `features/proctoring/models.py` in 3h.

This is what the target tree already said. The dependency rule is restated:
- **Services and routes** follow the acyclic graph in Amendment 1, unchanged.
- **Reading another feature's tables through its `models` module** is allowed, and each case is
  listed:
  - absence_automation → attendance.models and proctoring.models, for the derived count;
  - reporting → attendance.models and proctoring.models;
  - reporting → absence_automation.models (the thresholds, the automation state and the drop
    prompts the report workspace shows; added 2026-10-06);
  - proctoring → absence_automation.models (`DropDecisionPrompt`, only as the type of the prompts
    the grace-window job collects, no table read; added 2026-10-08 in Step 4b, which moved that
    job into proctoring).
- A new cross-feature model import is added to this list in the step that introduces it, or that
  step stops for review.

**Rejected:** moving the record tables into core, the way the reference data moved in
Amendment 1. Core tables would then hold foreign keys to feature tables
(`adhoc_attendance_sessions`, `exam_sessions`), and the attendance feature would own no models.

### Step 3f — what the move settled (2026-10-06)
- **The four reporting modules that read attendance's tables** changed their import line to
  `features/attendance/models`. This is the reporting → attendance.models read that
  Amendment 3 lists.
- **One import sits inside a function body:** `visible_section_ids`, now in
  `features/attendance/service.py`. It stays lazy, because hoisting it would change import
  timing. Its path was rewritten, so this is the one function whose compiled code differs. The
  only difference is the `IMPORT_NAME` target (38 instructions each), and since Step 1d both names
  resolve to the same module object.
- **A final sweep is needed before Step 3 ends.** `workers/ticker.py` and `ws/routes.py` changed
  only their attendance import lines. They still import `ws/hub`, `services/identity_service` and
  `services/sync_service` through aliases from Step 1, before the Step 3e rule existed. So does the
  `app.models` aggregator, for its Step 1b models. A sweep of import lines only, at the end of
  Step 3, brings the gate 4 count to zero.
- **The drop timestamps do not show the order of writes.**
  - Mrsad's `section_enrollments.dropped_at` and `drop_decision_prompts.decided_at` hold the
    request's `now`, captured before the SIS call. `manual_override_log.timestamp` is the
    transaction's start time.
  - All three therefore come slightly before the SIS's own `dropped_at`, by design.
  - The order of writes is guaranteed by `decide_yes` itself and pinned by its tests.
- **The verification baselines were re-taken.**
  - The scratch folder that held them was wiped between Steps 3e and 3f.
  - They were rebuilt from the post-3e tree, which had been verified byte-identical to the Step 0
    baseline and was unchanged since.
  - They reproduce the historical anchors: 56 routes, 44 OpenAPI paths, 65 test files.

### Between 3f and 3g: the Reports workspace (2026-10-06)
The refactor was paused for a deliberate change to behaviour and UI, built on its own (see
ARCHITECTURE.md §9.9 and PROGRESS.md). What it means for the remaining steps:
- **The contract baseline must be re-taken before 3g.** The API gained new endpoints under
  `/api/reports`, and CORS now exposes `Content-Disposition`. Steps 0–3f were verified against the
  old baseline. From 3g on, "byte-identical" means identical to the post-workspace contract,
  re-anchored at the start of 3g.
- **The tests manifest must be re-taken too.** Test files were added (`test_reports_workspace.py`
  and four frontend test files), and two were extended: `Reports.test.jsx` fixtures and tab
  clicks, and `full-chain.spec.js`, which gained one tab click and one new step.
- **`services/absence_automation.py` changed, and 3g moves the new version.** The count is now
  batched: `final_absence_counts`, with `final_absence_count` a call into it (D-REP-9). 3g is
  still a pure move, so its md5 and fingerprint baselines start from this version.
- **The workspace already lives where the target tree says:** `features/reporting/workspace/`,
  in place of the old Reports UI, which was replaced in `src/features/reporting/`. Those are new
  homes rather than moves, so there are no aliases. Steps 5 and 6 should treat
  `src/features/reporting/` as already in place.
- **The harness now refuses a shared port.** `up.sh` will not start if any port it needs is in
  use, on any address; `down.sh` stops only the processes it recorded; and the e2e runner checks
  that every port belongs to the throwaway stack. On 2026-10-06 a run started beside a developer's
  own servers and partly reached them. It wrote nothing (checked in both dev databases), and this
  closes that gap.

### Also between 3f and 3g: evidence clips (2026-10-07)
Another deliberate change, built while the refactor is paused (ARCHITECTURE.md §8.10). What it
means for the remaining steps:
- **The baselines must be re-taken again before 3g:**
  - **the contract**: new endpoints (`/api/proctoring/clip-policy`, `…/events/{event}/clip`,
    `…/clip/stream`, `POST /api/exams/{id}/flags`); new response fields (`clip`, `flagged_by`,
    `camera_feeds`, `seated_student_ids`); `confidence` now nullable; CORS allowing `Range` and
    exposing `Content-Range`;
  - **the tests manifest**: four new backend test files plus `tests/clip_probe.py`, an extended
    `tests/fake_inference.py`, three new frontend test files, and one changed assertion block each
    in `Proctoring.test.jsx` and `Help.test.jsx`;
  - **the schema**: migration `f4888564ca02`.
- **The new code already lives in the target home**, `app/features/proctoring/clips/`. Those are
  new files rather than moves, so there are no aliases. Its models are registered in the
  `app.models` aggregator, like attendance's.
- **3h moves new versions of five proctoring modules**, each now carrying a guarded clip hook or
  field:
  - `ws/routes.py` (each exam frame; a camera leaving) and `services/live_proctoring.py` (an event
    opened; a condition cleared);
  - `api/exams.py` (clip summaries; retention on review; camera feeds);
  - `schemas/exam.py` (`ProctoringEventResponse.from_event`, the new fields);
  - `models/exam.py` (`flagged_by`, nullable `confidence`, two CHECKs).

  3h stays a pure move: take the md5 and fingerprint baselines from these versions.
- **Gate 4 gains import lines to rewrite in 3h:**
  - The clip package reaches proctoring through today's paths: `app.models` for `ExamSession`,
    `ProctoringEvent`, `ExamPreAttendance`, `CameraToken` and `Student`;
    `app.services.exam_service` for `load_for`; `app.ws.exam_sessions` for `LiveExam`.
  - All are within proctoring itself, so no new edge in the feature graph (Amendment 1). They are
    rewritten to the feature's own modules when 3h moves them.
  - Reporting does not import the clip package.
- **Step 4a (the WebSocket split)** should move the two `ws/routes.py` clip hooks into
  proctoring's `CameraBinder`. Step 4b's ticker registry need not absorb the clip purge, which is
  its own lifespan task on the injected clock.
- **Found while building it, not fixed here:** Ultralytics can `pip install` packages at runtime
  when a camera frame fails to decode (PROGRESS.md, "Found during the evidence-clip work"). The
  proposed fix touches `workers/inference.py`, which still has no step of its own (Amendment 2):
  a team decision.

### Step 3g — what the move settled (2026-10-08)
- **The baselines were re-taken first**, from the tree as the Reports workspace and evidence clips
  left it. From 3g on, "identical" means identical to these:
  - the contract: 75 routes and 63 OpenAPI paths;
  - the schema: 25 tables;
  - the tests: 80 test files, md5 manifest;
  - the counts: backend 517, Mrsad UI 183, SIS UI 39, SIS API 54; e2e 19 Mrsad and 6 SIS.
- **Five modules moved whole** into `features/absence_automation/`: `models`, `schemas`,
  `state_machine` (from `services/absence_automation.py`), `decisions` (from
  `services/drop_decisions.py`) and `routes` (from `api/automation.py`). Each old path is a
  `sys.modules` alias.
- **Pure move, checked three ways:**
  - the text: outside the import blocks every line of the five modules and the ten importers is
    identical;
  - the compiled code: every function is identical, except two (below);
  - the bindings: every global name in those modules resolves to the same definition as before.
- **Two lazy imports changed path only.** `open_prompts_for` and `prompt_for` in `decisions.py`
  import `visible_sections` inside the function, from `app.core.identity.access` instead of
  `app.services.access`. Since Step 1d both are the same module object. They stay lazy, as in
  3f, and their bytecode is otherwise identical.
- **The sensitive logic is unchanged, not just relocated.**
  - The state machine: `run_for_absence`, `should_warn`, `should_prompt`, the derived count
    (`final_absence_counts`) and `mark_dropped_locally` have identical compiled code. The
    `FOR UPDATE`, the `>=` and the dedupe scope strings are in that code.
  - The drop write path: `decide_yes` and `decide_no` have identical compiled code, and
    `core/sis_client.py` and `core/auth.py` are md5-identical.
  - On the running throwaway stack, before and after the move, with the same results: with the
    SIS stopped, Yes returned 502 `sis_drop_failed`, the prompt became `sis_failed`, and the
    enrollment, the automation state and `manual_override_log` did not change. With the SIS
    back, Yes dropped the student in the SIS, then locally, with one log row
    (`sis_first_then_mrsad`). A third Yes was refused with 409.
- **The state machine reads proctoring's `ExamPreAttendance` through `app.models.exam`** until
  3h moves it. This is the read Amendment 3 lists; 3h changes the path, not the edge.
- **Gate 4: 53 alias imports in 15 modules before, 32 in 10 after.** All five moved modules
  import only new paths.
- **The e2e harness now runs on its own ports:** SIS API 4100, SIS UI 5183, Mrsad API 8100,
  Mrsad UI 5184, databases 15433/15434. A developer's own stack can keep running beside it. The
  backend gate leaves out `tests/live`, which signs in to whatever SIS `.env.test` names (a
  developer's own, on :4000).
- **Found: the full-chain e2e depends on the time of day.** The seed's CS401, the course the
  chain uses, meets Tuesday and Thursday 11:00–12:30. During that class, attendance shows the
  regular session instead of the chain's extra one, and step 4 fails. That happened to the
  baseline run on unchanged code, at 11:30 on a Thursday; it passed at 12:31. Run the chain
  outside that window. Changing the spec or the seed is a team decision (PROGRESS.md).
- **Found: a failed drop logs the student's SIS id** (PROGRESS.md). Not changed here: it is a line
  inside `decide_yes`, which this refactor moves byte-identically.

### Step 3h — what the move settled (2026-10-08)
- **Seven modules moved whole** into `features/proctoring/`, each old path now a `sys.modules`
  alias:

  | Old path | New module |
  |---|---|
  | `models/exam.py` | `models.py` |
  | `schemas/exam.py` | `schemas.py` |
  | `ws/exam_sessions.py` | `live_state.py` |
  | `services/exam_service.py` | `service.py` |
  | `services/exam_absences.py` | `absences.py` |
  | `services/live_proctoring.py` | `live.py` |
  | `api/exams.py` | `routes.py` |

  The package docstring, which said the feature still lived at the old paths, now lists the
  modules.
- **Pure move, checked the same three ways as 3g** (text outside the import blocks, compiled
  code, bindings) over the 7 modules and their 17 importers.
- **Three nested imports changed path only,** each resolving to the same object:
  - `absences._semester_of` imports `CourseSection` from `app.core.reference.academic` instead
    of the `app.models` aggregator;
  - `ws/routes._open_live_exam` imports `ExamPreAttendance` from `app.features.proctoring.models`
    instead of the aggregator;
  - `schemas.py` imports `ProctoringEvent` inside `if TYPE_CHECKING:`, which never runs.

  The two lazy ones stay lazy; their bytecode is otherwise identical.
- **The `app.services.exam_service` alias keeps its monkeypatch.** Patching
  `app.services.exam_service.verify_password`, as `test_security.py` does, reaches the globals of
  `_first_matching`, the function that calls it. This was checked directly, because the test
  itself would also pass if it did not (next point).
- **Within the feature:** the clip package now imports the feature's own `models`, `service`,
  `live_state` and `schemas`, so there is no new edge (Amendment 1). Reporting and the state
  machine read `features/proctoring/models` (Amendment 3). `ws/routes.py` and `workers/ticker.py`
  changed import lines only; they move in Step 4.
- **Gate 4: 32 alias imports before, 12 after.** All seven moved modules import only new paths.
- **R2 (the split of `service.py` into lifecycle, camera pairing and events) is not done. It is
  messier than this plan assumed.**
  - The plan says the `app.services.exam_service` alias keeps its monkeypatch through the split.
    As written, it cannot. `test_security.py` patches `verify_password` through that path, and
    the function that calls it belongs to camera pairing. The tests also call
    `exam_service.record_recognition` through the same path, and that function belongs to the
    lifecycle. An alias is one module object, so it cannot be both.
  - If the alias pointed to a facade that re-exports the three, the patch would land on the
    facade and miss camera pairing. `test_checking_pairing_codes_does_not_stall_other_requests`
    would not notice. It asserts that an unrelated request is not held up, and that also holds
    when the slow verify never runs. The canary would go silent instead of failing.
  - **Options for the team:**
    - **(a) Keep `service.py` whole. Recommended:** R2 is a size and cohesion finding, with no
      defect behind it.
    - **(b) Split out the lifecycle and events, and keep camera pairing in `service.py`** with
      explicit re-exports. The alias then stays on the module that calls `verify_password`.
    - **(c) The Step 8 (b) route:** one reviewed change to that monkeypatch string, with the
      assertions untouched.

### The sweep that closes Step 3 (2026-10-08)
- **Import lines only, in five modules:**
  - `models/__init__.py` imports its Step 1b models from their core homes (`core/orm`,
    `core/reference/{academic, people, tenant}`, `core/identity/platform_admin`) instead of
    through the five aliases;
  - `workers/ticker.py` and `ws/routes.py` import the enums, the hub, identity and sync from core;
  - the Amendment 2 re-exports in `features/scheduling/schemas.py` and
    `features/identity/schemas.py` are plain imports now that no importer is left, and the comment
    that explained them went with them.
- **Gate 4 reaches its end state: one alias import is left.** It is `core/auth.py`'s
  `from app.models.enums import Role`, the recorded exception (Amendment 1, point 3). Every other
  module under `app/` imports new paths only. The 54 alias modules stay, for the tests (Step 8).
- **The same checks as 3g and 3h:** text outside the import blocks, compiled code and bindings
  are identical; the contract and the schema are byte-identical; the tests are unchanged; the e2e
  run and the drop check give the baseline's results.
- **Not swept: `cli.py`** imports `PlatformAdmin` through the `app.models` aggregator. That is not
  an alias, and `cli.py` is not core. Switching it would change which models the CLI loads, so it
  stays as it is.
- **A side effect worth knowing:** the aggregator no longer goes through the five Step 1b aliases,
  so those alias modules now load only when something imports the old path, as the tests do.
  Nothing in `app/` or `alembic/` reads `app.models.<submodule>` without importing it.

### Step 4a — what the split settled (2026-10-08)
- **Done as a pure move, by the team's rule for this step:** statements move whole and only
  import lines change. `ws/routes.py` was split by job:

  | Moved | To |
  |---|---|
  | the origin check, first-message authentication, the refusal and close, the frame size limit, the close message (`RefusedError`, `_authenticate`, `_accept_if_allowed_origin`, `_close`, `_is_close_request`, `MAX_FRAME_BYTES`, and the unused `AUTH_TIMEOUT_SECONDS`) | `core/realtime/protocol.py` |
  | the attendance camera (`_open_live`, `_stream`) | `features/attendance/camera.py` |
  | the exam camera (`_open_live_exam`, `_stream_exam`, with its per-frame clip hook) | `features/proctoring/camera.py` |

  `ws/routes.py` keeps the two endpoints (`/ws/events`, `/ws/camera`) and the camera dispatch
  (`_authenticate_camera`, `_bind`, `_Binding`). It is a real module, not an alias, because it
  still holds that code.
- **Not done: the CameraBinder registry (O3) and the loop rework (R5).** Moving the dispatch into
  core needs each feature to register a binder by `session_kind`, which rewrites the
  `if kind == "exam"` branches in `_bind`, `_authenticate_camera` and `camera_socket` (the
  camera-closed clip hook among them). That is a control-flow change, outside this step's rule,
  and it waits on a team decision, like R5. The split done here is the first half of either: the
  protocol and the two loops are already where the registry would want them.
- **Checked three ways, as before:**
  - all 18 top-level statements of the old file reappear byte-identical in the four files, and
    nothing was added besides the new modules' docstrings and imports;
  - all 16 functions and methods have identical compiled code;
  - every global name each of them reads resolves, in its new module, to the same definition as
    before. None is missing, which would otherwise surface only as a NameError on that path.
- **The WebSocket authentication path moved files and did not change.** `_authenticate` and the
  origin check now live in `core/realtime/protocol.py`, with identical code and bindings: the
  same `verify_sis_token` (`core/auth.py`, md5-identical, never edited), the same
  `resolve_principal`, the same settings, the same refusal codes. Core still imports no feature.
- **Logging is unchanged:** the protocol module uses the same `app.ws` logger name, so it is the
  same logger.
- **A cost of moving without renaming:** the camera modules and `ws/routes.py` import
  underscore-named helpers from the protocol module (`_authenticate`, `_close`,
  `_is_close_request`). Giving the protocol a public API is a rename, so it belongs with the
  registry change.
- **Real-time delivery, checked in a real browser.** The full chain cannot see a broken
  `/ws/events`: both live pages also refresh on camera acks and on a timer. A scratch browser
  check (Chrome, the fake camera, the real SIS sign-in) records every frame the page receives,
  before and after the split, with the same result. On `/ws/events`: `attendance.marked`, the
  session's `ended` state, `exam.pre_attendance`, the exam's `monitoring` and `ended` states, and
  one `drop_prompt.created` per absent student. On `/ws/camera`: `bound` for attendance and for an
  exam, and the acks. The chain's paired room camera covers the pairing-code path.

### Step 4b — what the split settled (2026-10-08)
- **Done as a pure move:** statements move whole and only import lines change.
  - `end_overdue_sessions` moved to `features/attendance/jobs.py`.
  - `close_due_grace_windows` and `end_overdue_exams` moved to `features/proctoring/jobs.py`.
  - `run_ticker` stays in `workers/ticker.py` and imports the three jobs. The tests'
    `from app.workers.ticker import <job>` therefore gets the very same functions, and
    `workers/ticker.py` is a real module (the loop), not an alias.
- **Not done: the TickJob registry (O4).** Running registered jobs from `core/ticker.py` would
  replace the loop's three direct calls: a control-flow change, outside this step's rule. It waits
  on the team, with 4a's CameraBinder registry.
- **Checked three ways, as before:** all 6 top-level statements of the old file reappear
  byte-identical in the three files; the three jobs and `run_ticker` have identical compiled code;
  every global name they read resolves to the same definition as before, and none is missing.
  Each jobs module uses the same `app.ticker` logger, so every log line is unchanged.
- **One new cross-feature model import, type only:** the grace-window job declares its prompt list
  as `DropDecisionPrompt`, so proctoring now imports `absence_automation.models` for that type.
  It reads no table. Added to Amendment 3's list.
- **The ticker, observed live.** No e2e step waits for the ticker, so a new check on the running
  throwaway stack sets up three situations through the API and lets the ticker move them on its
  own: an attendance session past its end time is ended; an exam with a 0-minute grace window is
  settled (4 absences, their notices delivered after the commit: 8 emails sent, 8 WhatsApp
  attempts failed for want of credentials); and the same exam is ended at its scheduled end
  5 minutes later. The ticker logged each transition once and no pass failed. Before and after the
  split, the results are identical.
- **The harness no longer runs anything inside `SIS/backend_sis`.** The throwaway SIS runs from a
  scratch copy with its own keys, reading the repo's `.env` in place. A developer's own
  `npm run dev` SIS stayed up through every run of this step.
- **4c has no pure-move part.** It replaces the five hand-wired "commit, then deliver and publish"
  sites with one after-commit dispatcher: by design a control-flow change (§5.2, §6.2).
  **Parked by the team on 2026-10-10.** PROGRESS.md ("Parked / deferred work") lists the five sites,
  how close each sits to the drop write path and the state machine, and the conditions for doing
  it later: its own commit after the refactor, characterization tests written and passing against
  the old code first.

### Step 5 — what the move settled (2026-10-10)
- **Done as a pure move:** files move whole, and inside a moved or edited module the only change
  is the path of a relative import. 32 files moved:

  | Where | What |
  |---|---|
  | `src/shared/api/` | `client.js`, `ws.js` |
  | `src/shared/auth/` | `AuthContext.jsx`, `context.js`, `session.js`, `sisLogin.js` |
  | `src/shared/layout/` | `Shell`, `Header`, `Footer`, `UserMenu`, `ThemeToggle`, `BrandLogo`, `LoginLayout`, `NotFound` |
  | `src/shared/ui/`, `src/shared/hooks/` | `Pieces.jsx`; `useCamera.js`, `useTheme.js` |
  | `src/features/auth/` | `Home.jsx`, `AuthCallback.jsx` |
  | `src/features/admin/`, `dashboard/`, `enrollment/`, `help/` | `AdminConsole`, `AdminLogin`; `Dashboard`; `Enrollment`; `Help` |
  | `src/features/attendance/` | `Attendance.jsx`, `LiveAttendance.jsx` |
  | `src/features/proctoring/` | `Proctoring.jsx`, `CameraStation.jsx` (beside `clips/`) |
  | `src/features/automation/` | `CourseSettings.jsx`, `Notifications.jsx`, `DropPrompts.jsx` |
  | `src/features/reporting/` | `Reports.jsx` (beside the workspace) |

  `App.jsx`, `main.jsx`, `styles/` and every test file stay where they were.
- *(Note, 2026-10-26: the frontend was reorganised again, to the reference repo's layout; every
  path in this table has a newer home. The current tree and each file's move are in
  [FRONTEND_STRUCTURE_PLAN.md](FRONTEND_STRUCTURE_PLAN.md) and [FRONTEND.md](FRONTEND.md). This
  record is left as it was.)*
- **Four one-line re-export stubs** stay at old paths that tests import directly: `api/client.js`,
  `auth/AuthContext.jsx`, `auth/context.js`, `auth/sisLogin.js`. Each re-exports exactly the moved
  module's names, so the tests reach the very same module instances. That matters for the clip
  tests, which build an `ApiError` and provide an `AuthContext`: a copied module would be a
  different class and a different context. Application code imports the new paths; no app module
  imports a stub.
- **Not done, by the rule for this step (no new abstractions):** the plan's `useCameraStream` hook
  and the per-feature `api.js` files. Both write new code rather than move it.
- **Dependency direction:** nothing under `shared/` imports a feature. Two feature-to-feature edges
  exist, both already there before the move: dashboard → automation (the dashboard shows the drop
  prompts) and reporting → proctoring (the reports play evidence clips).
- **The login handshake files moved, unchanged.** `sisLogin.js` (the state it sends to the SIS, the
  fragment it reads back and the state check) moved to `shared/auth/` byte-identical, since it has
  no imports. `AuthCallback.jsx` moved to `features/auth/`, and only its four import paths
  changed. The unit tests run against the same module through the stub, and every e2e sign-in
  goes through the real hosted login and callback. The security spec's forged callback is still
  refused.
- **Checked:**
  - every moved or edited module is identical to the old one once each import is resolved to the
    file it reaches, and every import resolves;
  - the production build is **byte-identical**: every file in `dist/` (HTML, the JS bundle, the
    CSS, fonts and images) is the same as before the move;
  - a browser crawl of every route as every role (anonymous, Platform Admin, director,
    instructor, student; 36 pages) shows the same structure before and after: the URL each route
    lands on, the five-item header, the logo from `/api/branding`, the footer, the heading, and
    no console errors. Where the full accessibility snapshot differs, it is only data each
    throwaway stack generated itself (ids, times);
  - the backend, the SIS and everything in the Mrsad UI outside `src/` are md5-identical to
    before the step.

### The Mrsad-only pass, phase 1 (2026-10-10)
The team narrowed the remaining work to Mrsad (the mock SIS is out of scope, Step 6 cancelled)
and asked for it in this order: the remaining pure moves, then the four parked items one at a
time (R2, the camera-stream hook, per-feature `api.js`, 4c last), each guarded by
characterization tests written first, passing against the old code, and then run unmodified
against the new code. Every item went through the full gate (§5.1) and the full end-to-end run.

**What remained after Step 5, with the SIS dropped:**
- one pure move: the inference pool into core (1a below);
- the four parked items, all done below;
- still parked, not part of this pass: 4a's CameraBinder registry and loop rework (O3, R5) and
  4b's TickJob registry (O4);
- Steps 7 and 8 (the docs, and whether the aliases stay): the cleanup that follows this phase.

**1a — the inference pool into core (a pure move).**
- `workers/inference.py` → `core/inference.py`, byte-identical: the module imports no app code.
  `app.workers.inference` stays an alias, the same module object.
- Its seven importers changed their import line only. The spawn workers now pickle their
  functions as `app.core.inference.*`, which each spawned process imports directly.
- Checked: OpenAPI and the route table byte-identical, the DDL identical (25 tables), the
  sensitive files unchanged, core importing no feature, and the gate and the end-to-end run the
  same as the baseline.

**R2 — proctoring's service split along its three jobs.**
- `features/proctoring/lifecycle.py`: the exam lifecycle, 17 statements moved whole, with the old
  module docstring.
- `features/proctoring/events.py`: event review (`events_for`, `review_event`), moved whole.
- `features/proctoring/service.py` keeps room-camera pairing (`issue_camera_code`,
  `redeem_camera_code`, `camera_tokens_for` and their helpers) and re-exports the other names,
  so every caller's `exam_service.<name>` is unchanged.
- Pairing stays in `service.py` because `tests/test_security.py` patches
  `"app.services.exam_service.verify_password"`, which only reaches the module whose own code
  calls `verify_password`. Moving pairing into `camera_pairing.py` waits on the team's review of
  that string.
- **Characterization first:** `tests/test_characterization_proctoring_service.py` (27 tests)
  pinned against the old module that every name callers use is the same object through the old
  path, that the patch string still reaches pairing, the pairing code's shape, the register's log
  line, the result types, and an event listed and reviewed. All pass unmodified afterwards.

**The shared camera-stream hook (`shared/hooks/useCameraStream.js`).**
- Live attendance, the live exam view and the paired room camera each carried their own copy of
  the same glue. One hook now starts the webcam, opens `/ws/camera`, sends a frame per
  acknowledgement, and stops both together on pause, when the session closes, and when the page
  goes away. Each page keeps what it does with an acknowledgement, and its own error state.
- **Characterization first:** `src/features/cameraStream.characterization.test.jsx` (18 tests:
  six behaviours on each of the three pages, with a fake webcam and a scripted socket) pinned the
  credentials and binding, the status shown, what each acknowledgement does, a server error, the
  end of a session, pausing, and releasing the camera and the socket on unmount.

**Per-feature `api.js`.**
- Every page's inline API call moved into its feature's `api.js`: `admin`, `attendance`,
  `automation`, `dashboard`, `enrollment` and `proctoring` gained one, and `reporting/api.js` three
  more hooks. 43 inline calls left 12 page files.
- `shared/api/sections.js` holds `useVisibleSections`, the `['sections']` query three features
  each declared for themselves.
- **Reads are query hooks**, with exactly the options the page passed to `useQuery`.
- **Writes are plain functions** the page calls with its own `request`, inside its own
  `useMutation`. So every callback, and the order of the side effects around a write (UI state,
  cache invalidation, stopping the camera), stays where it was. A mutation hook would have had one
  caller and nothing to vary.
- **A query key is exported only** where something outside its hook invalidates it, so a key is
  written once.
- Not moved:
  - `AuthContext.jsx`: the sign-in handshake, unchanged;
  - the header's branding query: shared layout;
  - `clips/clipApi.js`: already a per-feature module. Its `useReviewFlag` and the live exam's
    review both send the same PATCH, with different refreshes. Making them one would change a
    module these characterization tests do not pin, so it is left for later.
- **Characterization first:** `src/features/api.characterization.test.jsx` (19 tests) drove every
  page and pinned the following against the old code:
  - every request: method, path, query string, token, and JSON body or multipart fields;
  - their order, and what each write refreshes afterwards;
  - every query the page holds, by key, with its enabled flag and refresh interval, including
    the ones a role switches off.

**4c — one place commits, then delivers.**
- `core/notifications/outbox.py` gained `commit_and_deliver(session, queued, *, sessionmaker,
  channels, background=None)`: commit, then deliver what the transaction queued, never before
  the commit, and not at all if it fails. A request passes its `BackgroundTasks`, so delivery
  still runs after the response. The ticker passes none and still waits for delivery before it
  publishes.
- The five sites call it:
  - Finalize;
  - a drop decision;
  - "Settle the register now";
  - "End exam";
  - the ticker settling an exam.

  Each site's own after-commit work (drop-prompt events, state events, closing live sessions) stays
  in place. Folding the events in as well, as §4.1's `AfterCommit` planned, would have reordered
  effects at "End exam", where the live session is closed between the commit and the prompt
  events. It would also have made core import the absence-automation feature.
- `decide_yes` (SIS first), the state machine, `core/auth.py` and `core/sis_client.py` are
  byte-identical.
- **Characterization first:** `tests/test_characterization_after_commit.py` (17 tests) pinned five
  things at each of the five sites:
  - delivery starts only after the commit (its rows are already visible to another session,
    still `pending`);
  - nothing is delivered or published when that commit fails;
  - a delivery step that crashes leaves the decision and its `pending` rows committed;
  - channel errors are logged and swallowed as before (each kind's log line and the reason on the
    row);
  - notices go out in exactly the order they were queued, with events before delivery in a
    request and after it in the ticker.

  A Yes the SIS refuses delivers and publishes nothing. Which absent student comes first is the
  database's order, the same before and after, so the tests pin the order of the queue rather than
  of the students.
- Checked as well: OpenAPI and the route table byte-identical, the DDL identical, core importing
  no feature. The end-to-end delivery counts are identical (13 emails sent, 13 WhatsApp failed for
  want of credentials, 13 in Mailpit), and so are the SIS-first drop check and the live ticker
  check.

**The end-to-end runs, item by item.**
- After 1a, R2, the hook, `api.js` and 4c, both Playwright suites passed with the same tests and
  outcomes as the baseline (Mrsad 19, SIS 6). The delivery counts, the drop check and the ticker
  check were identical, and the crawl of 36 pages had the same structure.
- **Two differences had nothing to do with the code**:
  - **The crawl's greeting:** runs after noon greet "Good afternoon" where the morning reference
    says "Good morning".
  - **An `attendance.suggestion` event:** the real-browser check began receiving one on
    `/ws/events` after 11 runs without. A suggestion comes from a borderline face match, and which
    frames of the looping test video get sampled depends on timing. An A/B on fresh stacks settled
    it: the UI from before `api.js` gave one in 1 of 2 runs, and the UI after it gave one in 1 of 2.
- **The Windows asyncio `ConnectionResetError` (WinError 10054)** in an API log, when the browser
  drops a connection, appears in about a third of all runs, the phase-0 baseline included. It has
  no app frames.

### Steps 7 and 8, done by the cleanup (2026-10-10)
- **Step 8 (the aliases' end state): removed.** 53 backend alias modules and the UI's 4
  re-export stubs moved into `marsad/_cleanup_trash/`, after the tests' import lines were switched
  to the new paths. That switch changed no assertion, fixture or call, and every import binds the
  same object as before.
- **Two aliases stay:** `app/models/enums.py` and `app/services/exam_service.py`. Their last two
  references (`core/auth.py`'s import, and a patch-target string in `tests/test_security.py`) are
  with the team for review. Once approved, both aliases can go, and so can R2's last step
  (pairing into `camera_pairing.py`).
- **Step 7 (the docs):** CLAUDE.md's backend layout and the frontend data-access rules,
  ARCHITECTURE.md §0 (the code layout) with every moved path updated in place, and READMEs for
  `marsad/`, the backend, the frontend, the ML package and the docs.
- **Checked:** the full baseline suite and the end-to-end run, after each batch; the details are
  in [CLEANUP_REPORT.md](CLEANUP_REPORT.md).

### The last moves: no old folder, no alias (2026-10-13)
- **The two aliases are gone.**
  - `core/auth.py` imports `Role` from `app.core.enums`. That is one import line: the 138 lines
    below it are byte-identical, and every function compiles to the same code.
  - The two tests that patched `"app.services.exam_service.verify_password"` name
    `"app.features.proctoring.service.verify_password"`, the same attribute of the same module.
- **The four entry modules moved whole, to beside `main.py`:**

  | Was | Is | What it holds |
  |---|---|---|
  | `app/api/router.py` | `app/router.py` | mounts every feature's router |
  | `app/ws/routes.py` | `app/ws.py` | `/ws/events` and `/ws/camera` |
  | `app/workers/ticker.py` | `app/ticker.py` | the loop that runs the features' jobs |
  | `app/models/__init__.py` | `app/models.py` | the model aggregator; the import path `app.models` is unchanged |

  **Why beside `main.py` and not in `core/`**, where §4.1 put the WebSocket routes and the
  ticker: all four import features, and core imports none. §4.1 relied on the CameraBinder and
  TickJob registries for that, and both stay parked.
- **Frontend:** `App.jsx` and `main.jsx` moved into `src/app/`, and the two stylesheets into
  `src/shared/styles/` (§4.3). Only import paths and the script path in `index.html` changed.
- **Not done:** R2's last step, pairing into `camera_pairing.py`. It is a split, not a path
  change, and it waits for the team to ask.
- **The final structure:**
  ```
  backend/app/
    main.py        the composition root
    cli.py         create-platform-admin
    router.py  ws.py  ticker.py  models.py     composition: these import features
    core/          auth, sis_client, sis_ports, config, database, orm, enums, errors, deps,
                   passwords, rate_limit, security_headers, schemas, migrations, inference;
                   identity/, reference/, notifications/, realtime/, audit/
    features/      admin/, identity/, sync/, scheduling/, attendance/, enrollment/,
                   absence_automation/, notifications/, proctoring/ (clips/), reporting/
                   (workspace/), health/
  frontend/src/
    app/           main.jsx, App.jsx
    shared/        api/, auth/, hooks/, layout/, ui/, styles/
    features/      admin/, attendance/, auth/, automation/, dashboard/, enrollment/, help/,
                   proctoring/ (clips/), reporting/
    test/          setup.js, utils.jsx
    pages/, components/, auth/, App.test.jsx     test files only, left where they were written
  ```
- **The dependency rules, read from the import statements:** core imports no feature and none
  of the four composition modules; no import names an old layer package; the ten
  feature-to-feature imports are the ones Amendments 1 and 3 list, and none reaches a private
  name.
- **Checked after every batch:** see [CLEANUP_REPORT.md](CLEANUP_REPORT.md), "The 2026-10-13
  pass".
