# Progress

*A description of the current state, not a diary. Update it at every phase checkpoint.
The plan is in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md), and what is actually built is in
[ARCHITECTURE.md](ARCHITECTURE.md).*

**Branch:** `build/mrsad-implementation`. It was created during Phase 0. Since then the team
runs all git operations by hand (see the root CLAUDE.md), and nothing has been committed by the
agent.
**Last updated:** 2026-10-13 (the refactor's last moves, and the demo folder retired);
2026-10-14 (the ML pipelines' architecture and accuracy work, [ML_PIPELINE.md](ML_PIPELINE.md));
2026-10-14 (one face, one identity at enrollment, and the enrollment search: ARCHITECTURE.md §5.9);
2026-10-26 (the frontend's folders moved to the reference repo's layout: FRONTEND_STRUCTURE_PLAN.md);
2026-10-27 (the layered refactor of backend and frontend: ARCHITECTURE_STANDARD.md);
2026-11-01/02 (the `mrsad_ml` package by feature and layer: [ML_ARCHITECTURE.md](ML_ARCHITECTURE.md));
2026-11-02 (recognition measurably better on held-out data: [ML_PIPELINE.md](ML_PIPELINE.md) Part 2)

## Phases

| # | Phase | Status |
|---|---|---|
| 0 | Investigation and planning docs | ✅ Done |
| 1 | Dev infrastructure and SIS backend | ✅ Done |
| 2 | SIS frontend (admin UI and hosted login) | ✅ Done (built after Phase 3) |
| 3 | Mrsad backend foundation | ✅ Done |
| 4 | Mrsad frontend shell and scheduling | ✅ Done |
| 5 | ML serving and biometric enrollment | ✅ Done. D-ML-7 resolved: Mrsad runs on **stock VGGFace2** |
| 6 | Live attendance | ✅ Done |
| 7 | Absence automation and notifications | ✅ Done — **needs your SMTP/Twilio credentials to actually deliver** |
| 8 | Exam proctoring | ✅ Done |
| 9 | Reporting | ✅ Done |
| 10 | Hardening | ✅ Done |

## Current phase: none — the plan is complete
All eleven phases (0–10) are done and verified. Phase 10 added real Help content, one
end-to-end chain across both systems against every real service, a security review with its
fixes (ARCHITECTURE.md §10), production nginx configs for both UIs, and this documentation
pass. The known limitations, each with the decision behind it, are under "Known issues" below.
The root [README.md](../../README.md) says how to run and demo the platform, and the root
[run.md](../../run.md) how to start and stop it day to day.

### Since the plan
- **One sign-in page** (2026-11-07, the team's decision; ARCHITECTURE.md §3.2a).
  - **What:** the two buttons became one form (username or email, password, Login). The
    Platform Admin is checked locally; anyone else is signed in at the SIS by the backend
    (`POST /api/auth/login`). The user never sees the SIS.
  - **Unchanged:** the token, its checks (`core/auth`), RBAC, the session, every page after login.
  - **Protections:** one generic 401 with equal work and a minimum time; limits per identifier
    and per address (429); the password never stored, logged or kept.
  - **Verified:** the 840 backend baseline test ids unchanged (+30 tests); 224 untouched UI test
    ids unchanged (11 that asserted the old page or handshake replaced, 13 added); OpenAPI only
    gained the one path; both browser suites; every page for every role; the token claims of
    the old redirect and the new login identical.
- **The auto-mark level defaults to 0.70 in code** (2026-11-05, the team's instruction: "if the
  confidence is under 0.7 do not mark present"). A 0.50 face had been marked on a server whose
  `.env` had no `MATCH_AUTO_MARK_LEVEL`. Empty turns it off. See ML_PIPELINE.md Part 3 §15.
- **Fixed (2026-11-05): removing an extra session that already has attendance.** "Remove"
  crashed with a 500 (the attendance session's foreign key refuses the delete), shown as "Cannot
  reach the Mrsad API". It now answers 409 `attendance_taken` and keeps the attendance
  (`backend/tests/test_adhoc_session_delete.py`). The team chose `MATCH_AUTO_MARK_LEVEL=0.70`
  (`backend/.env.example`).
- **False accepts: an absent student marked present** (2026-11-05,
  [ML_PIPELINE.md](ML_PIPELINE.md) Part 3).
  - **Cause:** `MATCH_ACCEPT` (0.47) is a per-comparison threshold. A class camera compares every
    face with every roster photo, and a picture does not move, so K-of-T confirms it. On the
    held-out TEST set, 13% of unknown faces in a class of 40 were accepted frame by frame, and 49%
    of simulated sessions had a wrong mark. Reproduced on a throwaway stack: two paintings marked
    two absent students (0.584, 0.651), and one frame recorded an exam arrival.
  - **Fix, off unless set:** `MATCH_AUTO_MARK_LEVEL` (recommended 0.75) took wrong marks per session
    from 0.567 to 0.003, at a cost: 94.3% of present students are marked by the camera within a
    minute, and the rest wait under "Needs your decision". A code default would change three
    tests from 2026-11-02, so it is the team's decision.
  - **On:** `SUGGESTION_DISMISS_FOR_SESSION` (Dismiss holds for the session).
  - **New tools:** `ML/evaluation/false_accept_eval.py`; `backend/scripts/diagnose_false_accept.py`
    and `.sql` (read-only). `scripts/audit_duplicate_faces.py` runs again.
  - **Verified:** the 814 baseline test ids keep their outcomes (plus 21 new tests); OpenAPI, DDL
    and the frozen pieces are identical; the SQL trace and the golden check are identical with the
    switches off; a fresh venv; both browser suites (19 + 6) with the level off and at 0.75.
  - **Still needs real data:** negative recordings (ML_DATA_COLLECTION.md §8) to set the level for
    the university's own camera. A look-alike scoring above the level, or a photograph of an
    enrolled student, is still marked: no liveness check exists.
- **Recognition measurably better, judged on held-out data** (2026-11-02,
  [ML_PIPELINE.md](ML_PIPELINE.md) Part 2).
  - **Measured first:**
    - the LFW benchmark, split by person into DEV (for tuning) and TEST (reported once), with 95%
      intervals;
    - sessions at the live page's real rate, about one frame a second;
    - six synthetic conditions, and pose;
    - proctoring on scripted fixture scenarios only. There is no labelled footage;
      [ML_DATA_COLLECTION.md](ML_DATA_COLLECTION.md) says how to record it.
  - **On by default:**
    - two-photo agreement (`MATCH_TWO_PHOTO_AGREEMENT`): unknown faces auto-accepted 15.9% →
      10.5%, outsiders marked 19.9% → 13.4%, no genuine accept lost;
    - multi-face channels-last (`INFERENCE_MULTI_FACE_CHANNELS_LAST`): nine faces embed in 0.73 of
      the time, and no decision changed.

    Setting either switch to false restores the previous behaviour exactly.
  - **Rejected, with their numbers:** roster z-score normalisation, a live quality gate, low-light
    correction, and other ways of combining a student's photos.
  - **Off, needs a decision:** recognising faces of 30–40 px.
  - **Proctoring:** nothing changed, because there is nothing to measure yet.
  - **Verified after every batch:**
    - the 789 baseline test ids keep their outcomes (plus 25 new tests);
    - OpenAPI, DDL and the frozen pieces are identical;
    - the SQL trace is identical with the switches off;
    - the golden check, a fresh-venv install, and latency within +5%;
    - stored embeddings and `model_version` are unchanged.
  - **Real run on a throwaway stack:** both browser suites passed (19 + 6, the same ids) with the switches on and off; the stored ML rows and the model-raised alert identical, apart from frame-timing values that vary as much between repeated runs of identical code; a camera stream of fixture photographs: genuine faces marked after 3 frames, strangers and a stranger beside a student never marked, a simulated twin pair suggested with both names then marked on a clear lead, the exam's arrival and events identical on and off.
  - **How a student gets marked, step by step, for explaining it:**
    [RECOGNITION_FLOW.md](RECOGNITION_FLOW.md).
- **The ML package's layered refactor** (2026-11-01/02, [ML_ARCHITECTURE.md](ML_ARCHITECTURE.md)).
  - **What changed:** where the inference code lives, never what it computes. `mrsad_ml` is
    `core/`, `recognition/`, `proctoring/`, `evaluation/` and `runtime/`, with one folder per
    concern inside each feature (ARCHITECTURE.md §5.10; `ML/mrsad_ml/README.md`). The backend
    builds its matching thresholds in one place (`app/core/inference/matching_thresholds.py`); no
    other backend code changed, and no test.
  - **Verified after every batch** (ml-02 to ml-08: errors and config, recognition, proctoring and
    the loader, two refactoring passes, the backend call sites, cleanup):
    - ruff, ruff format and mypy `--strict` clean; `ML/scripts/check_structure.py` OK;
    - pytest's 710 baseline ids with the same outcomes, plus 79 characterization tests that pin
      every boundary, timeline and adapter detail; every SQL statement in the same order, test by
      test, outside the known noise;
    - the OpenAPI document, route table, DDL, frozen backend pieces and settings identical;
    - the ML golden check (fixed images through the package and the backend's real paths, 98,557
      values) identical, and every checkpoint's md5 unchanged;
    - latency within +5% and memory equal (interleaved A/B against the original package);
    - a fresh venv from the requirements files: install, import, API start.
  - **At the end:** the evaluation harness on its data sets (detection, embedding and quality
    caches for 4,989 images byte-identical, 3,142 result values identical); latency within +2.4%
    and memory +0.4% over six fresh pairs of workers; the real chain and a model-raised alert on a
    throwaway stack identical to the original code run the same day (ML_ARCHITECTURE.md §11).
- **The layered refactor** (2026-10-26/27, [ARCHITECTURE_STANDARD.md](ARCHITECTURE_STANDARD.md)).
  - **What changed:** where code lives, never what it does.
    - Backend: every feature is `__init__.py` plus the layer folders it needs (`models/`, `dto/`,
      `validators/`, `repositories/`, `services/`, `routes/`, `dependencies/`, `jobs/`).
    - Core: `core/config/` (typed settings groups, one cached `Settings`), `core/middleware/` (CORS,
      security headers, exception handlers), and `auth/`, `sis_client/`, `database/`,
      `dependencies/` and `enums/` as packages. `app/ws.py` is now `features/realtime/`.
    - Frontend: `src/config/env.js`; `shared/{api,auth,data,layout,ui,hooks,utils,styles}`; an
      `index.js` per feature; the clip viewer both proctoring and reporting render in `shared/`.
    - Docs: [CONFIGURATION.md](CONFIGURATION.md), [MIDDLEWARE.md](MIDDLEWARE.md) and
      [ADDING_A_FEATURE.md](ADDING_A_FEATURE.md); `scripts/check_structure.py` (backend) and
      `scripts/check-structure.mjs` (frontend) check the layout.
  - **Verified after every batch** (arch-02 to arch-18: the foundation, then one feature per
    batch, then core's sub-packages and these docs):
    - ruff, ruff format, mypy `--strict` and ESLint clean;
    - pytest's 710 ids with the same outcomes (705 passed, 5 `tests/live` skipped with the dev SIS
      down), and every statement, COMMIT and ROLLBACK in the same order, test by test, outside the
      known run-to-run noise;
    - the OpenAPI document, route table, dependency trees and DDL identical, and `alembic heads`
      still `2349f6f9f422`;
    - the frozen pieces' code objects identical. Their files are byte-identical, except two import
      lines each in `state_machine.py` and `protocol.py` once the core packages moved;
    - the settings identical, with secrets compared by hash;
    - 209 HTTP requests identical on a fresh stack, CORS preflights and 4xx included;
    - Vitest 235/235 with the same names; the production CSS byte-identical and the app's bundle
      the same statements;
    - both Playwright suites (19 and 6) with the same ids;
    - a crawl of every route as every role showing the same DOM before and after.
  - **The originals** are in `_cleanup_trash/` (MANIFEST.md, "The 2026-10-26 layered refactor").
  - **Waiting on you:** the "Needs your decision" list in the refactor's final report; the same
    items are recorded in ARCHITECTURE_STANDARD.md §7.
- **The frontend moved to the reference repo's layout** (2026-10-26,
  [FRONTEND_STRUCTURE_PLAN.md](FRONTEND_STRUCTURE_PLAN.md), guide in [FRONTEND.md](FRONTEND.md)).
  - **What changed:** file locations only. `src/main.jsx`, `src/App.jsx`, `src/App.css` at the root;
    `src/app/queryClient.js`; `shared/{api,auth,components,hooks,navigation}`; every feature in
    `pages/` (`<Name>Page.jsx`, one component each), `components/`, `hooks/`,
    `services/<area>.service.js` and `utils/`; tests beside their modules; `nginx.conf` at the
    frontend root. Inside the files only import lines changed, plus `export` on a declaration that
    moved into its own file.
  - **Verified after each of the 12 batches:** ESLint clean; Vitest 235/235 with the same test
    names (183 in older docs is the count before the 2026-10-10 characterization tests); the
    production build (CSS byte-identical throughout); both Playwright suites, 19/19 and 6/6 with the
    same ids, on a fresh throwaway stack; the moved `nginx.conf` served the build in
    `nginx:1.29-alpine` with every header. Originals are in `_cleanup_trash/frontend/` (MANIFEST.md).
  - **Waiting on you:** eight items in FRONTEND_STRUCTURE_PLAN.md §5, "Needs your decision" (the
    three cross-feature imports, the handshake files' folder, named exports, splitting the read
    hooks, the design image, two dated root docs, `useStatusFilter`, unused-export hints).
- **One face, one identity, and the enrollment search** (2026-10-14, ARCHITECTURE.md §5.9).
  - **Fixed:** the same photos could be enrolled for a second student. Enrollment now checks every
    other student of the university (same model) before saving, under a per-university lock:
    the same photo is refused, likely the same person is refused unless a director confirms
    different people (twins) with a reason, a possible match asks once. Every refusal and
    confirmation is audited; the matched student is named only to a director who may see them.
  - **Twins:** confirmed pairs are stored; in live attendance, a confirmed pair too close to tell
    apart goes to the instructor as a suggestion naming both. No twin data exists to measure the
    model on twins.
  - **Search:** one box and two filters on the enrollment screen, searched on the server (name,
    number, SIS id, email, phone, course code), paged; no search is the same list as before.
  - **One migration** (`2349f6f9f422`): `face_photo_hashes`, `confirmed_distinct_pairs`.
    **Run `alembic upgrade head` on your dev database** before starting the API.
  - **Waiting on the team:** the tier-2/3 thresholds (below), and the exam twin rule.
- **The ML pipelines: architecture, and measured accuracy work** (2026-10-14,
  [ML_PIPELINE.md](ML_PIPELINE.md)). Nothing that decides who is marked or flagged changed by
  default: same model, crop, thresholds, scoring, K-of-T and proctoring rules, and the golden
  accuracy check is equal value for value after every batch.
  - **Architecture:** `mrsad_ml` is layered (config, protocols, detection, embedding, matching,
    quality, alignment, proctoring, pipelines, loader, evaluation) behind one public surface; the
    backend imports only `from mrsad_ml import ...`, and the per-seat checks moved from the
    backend into the package so the harness scores what the API runs (ARCHITECTURE.md §5.8).
  - **Measured:** a reproducible harness (`ML/evaluation/`) on 4,989 LFW images. The finding
    that matters: `MATCH_ACCEPT` 0.47 is FAR 0.48% per comparison, not 0.1%, so 16% of unknown
    faces are auto-accepted against a 30-student roster.
  - **New switches, at the old behaviour by default:** `MATCH_COMBINE` (`mean` is the measured
    recommendation: unknown faces auto-accepted 16.3% → 7.4%, outsiders who get a student marked
    30 → 14 in 100, for about 1 genuine frame in 1,400 moved from accept to review) and
    `ENROLL_QUALITY_GATE` (refuses blurred, dark, overexposed, washed-out, small, tilted photos,
    with a reason; 0.33% of ordinary photos refused).
  - **Rejected, with numbers:** flip test-time augmentation, five-point alignment (both
    templates), a wider margin, stricter thresholds alone. The proctoring options are built,
    tested and off: there is no labelled footage to judge them on.
  - **Fixed:** the `YOLO_*` settings now reach the inference worker (they were ignored; the
    worker used the same values as its defaults).
  - **No re-enrollment needed:** stored vectors and `model_version` are unchanged.
- **The refactor's last moves, and the demo folder retired** (2026-10-13,
  [CLEANUP_REPORT.md](CLEANUP_REPORT.md), "The 2026-10-13 pass"). Behaviour is unchanged.
  - **No alias and no old layer folder is left.** The last two aliases went, and the four entry
    modules moved whole to beside `main.py`: `app/router.py`, `app/ws.py`, `app/ticker.py` and
    `app/models.py` (the import path `app.models` is unchanged).
  - **Frontend:** `App.jsx` and `main.jsx` are in `src/app/`, and the two stylesheets in
    `src/shared/styles/`. The folders that hold only test files stay, so every test id stays.
  - **What changed in code:** import lines, the script path in `index.html`, two patch-target
    strings in tests, and docstrings that named an old path. Nothing else: each moved file is
    byte-identical, or differs in its import paths alone.
  - **The standalone recognition demo** (`testing/`, at the repository root) is in
    `marsad/_cleanup_trash/testing/`. Its database, `recognition_demo`, was not dropped. The
    folder holds photos of real people and the demo's `.env`: empty the trash with that in mind.
  - **Verification, after every batch:** the same test ids and outcomes, OpenAPI and the schema
    identical, the production build byte-identical, the end-to-end run identical, and an
    **accuracy golden check** (fixed images through the real recognition and proctoring
    pipelines) equal value for value. The ML package, its weights and its thresholds were not
    touched.
  - **Still parked:** the CameraBinder and TickJob registries (below). **Waiting on the team:**
    the list at the end of the report.
- **The mock SIS is out of the refactor's scope** (team decision, 2026-10-10). It stands in for a
  real university system and is deliberately not refactored: nothing under `SIS/` is edited,
  moved, deleted or reinstalled. Refactor Step 6 (the SIS) is cancelled.
- **The cleanup after the refactor** (2026-10-10, [CLEANUP_REPORT.md](CLEANUP_REPORT.md)).
  - **Nothing was deleted.** Everything removed was moved into `marsad/_cleanup_trash/`, keeping
    its path, with a line in `MANIFEST.md`. The folder is gitignored and waits for the team's
    review.
  - **Moved:**
    - 4 stray files: two empty `.gitkeep`, a stale `frontend/dist/`, and Playwright output;
    - 1 dead constant;
    - 53 backend alias modules and 4 UI re-export stubs.
  - **Unchanged:** no dependency was unused.
  - **Kept, pending the team's review:** 2 aliases (`app/models/enums.py`,
    `app/services/exam_service.py`).
  - **Tests:** 21 of the 80 original test files changed, only in import lines, one patch-target
    string and one dynamic-import string, each proved to bind or name the same objects as before.
  - **Verification:** every batch passed the full baseline suite and the end-to-end run.
  - **Docs:** new READMEs (`marsad/`, `backend/`, `frontend/`, `ML/`, `docs/`) and completed
    `.env.example` files. CLAUDE.md and ARCHITECTURE.md (§0) describe the final layout.
  - **Waiting on the team:** eight items, listed in the report, including Ultralytics, which no
    requirements file pins.
- **The architecture refactor** ([ARCHITECTURE_REFACTOR.md](ARCHITECTURE_REFACTOR.md)): its
  steps are done for Mrsad (2026-10-10).
  - **Moves and splits:** Steps 0–3, the WebSocket split, the ticker's jobs, the UI into `shared/`
    and `features/`, the inference pool into core, and proctoring's R2 split.
  - **Shared frontend code:** the shared camera-stream hook, and per-feature `api.js` modules.
  - **4c:** one commit-then-deliver step instead of five hand-written ones.
  - **Not done:** the CameraBinder and TickJob registries stay parked (below). Step 6 (the SIS) is
    cancelled.
  - **Verification:** each item is verified by the full gate and the end-to-end run; four new
    characterization tests (81 cases) guard the items that were not pure moves.
- **The Reports workspace** (2026-10-06) is a deliberate change to behaviour and UI, built
  outside the refactor while it was paused. The Reports page is now a data workspace: Semester →
  Course → Section, a date range, and five tabs — Overview, Attendance Matrix, Students, Exams
  and Sessions. Every table pages, sorts and searches on the server and exports CSV or Excel.
  It is still pulled and never pushed, still a live query with no reports table, and still uses
  the one absence count. See "Checks performed (Reports workspace)" below.
- **Evidence clips** (2026-10-07) are another deliberate change, built while the refactor is
  paused. When a proctoring event fires, a short video of that moment is kept for the instructor
  to watch before confirming or dismissing the flag: from 5 s before the condition began to 5 s
  after it cleared, at most 45 s, cropped to the student's seat. Instructors can also "Flag
  incident" on a seat or a whole camera. A clip is never pushed, only the student's own instructor
  and the directors may watch it, and its retention follows the review. See "Checks performed
  (Evidence clips)" below and ARCHITECTURE.md §8.10.

### ⚠ Read this before running an exam on one machine
Phase 8's exit criterion was to **measure** room-camera throughput rather than assume Phase 6's
single-face number, and the measurement says the assumption would have been wrong. On this CPU,
at 1280×720:

| Seats in frame | Pre-attendance | Monitoring |
|---|---|---|
| 1 | 4.64 fps | 6.29 fps |
| 4 | 2.43 fps | 3.80 fps |
| 9 | 1.48 fps | 2.50 fps |
| 16 | **0.90 fps** | **1.81 fps** |

Phase 6 measured 7.1 fps for one face on one camera. A full hall is a different problem, and a
sixteen-seat frame costs roughly eight times as much. The design absorbs this rather than
breaking: every persistence rule is measured in **seconds, not frames**, stale frames are
dropped rather than queued, and monitoring skips embedding entirely (which is what buys the
2× difference between the two columns). But it does mean one CPU comfortably watches **one room
camera**, not several — see "Known issues" for what to do about a bigger hall.

### ⚠ Waiting on you: notification credentials
Email and WhatsApp are **built against the real SDKs** (`aiosmtplib`, the Twilio REST SDK) and
are **inert until credentials exist**. Nothing is faked and nothing is ever recorded as sent
when it was not — a missing setting produces a `failed` log row naming exactly what is absent,
a warning at startup, and a banner on the notifications page.

To turn delivery on, fill in `marsad/backend/.env` (documented in `.env.example`):

| Channel | What to supply |
|---|---|
| Email | `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, and `SMTP_USERNAME`/`SMTP_PASSWORD` if the server needs them. For a Gmail account use an **app password**. For local testing, Mailpit needs no credentials at all: `docker run -d -p 1025:1025 -p 8025:8025 axllent/mailpit`, then `SMTP_HOST=localhost`, `SMTP_PORT=1025`, `SMTP_STARTTLS=false` |
| WhatsApp | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM` (E.164; the sandbox number is `+14155238886`). Each recipient must first join the sandbox from their own phone. Outside the sandbox, WhatsApp requires pre-approved templates |

**Email was already verified end to end** against a real SMTP server (Mailpit): 10 warning
letters were delivered in Phase 7. Phase 10's end-to-end chain delivered warning letters,
exam-absence notices and a reminder again. WhatsApp has only been verified on its failure path, because
there are no Twilio credentials yet; the send itself is one SDK call away and unit-tested at the
transport boundary.

### ⚠ Waiting on you: sign-off on how long evidence clips are kept
The retention periods are **defaults the team proposed, not yet confirmed with the university**.
They are settings, so changing them needs no code:

| Flag | Its clip is deleted | Setting (default) |
|---|---|---|
| Dismissed | 7 days after the dismissal | `CLIP_RETENTION_DISMISSED_DAYS` (7) |
| Confirmed | 90 days after the confirmation | `CLIP_RETENTION_KEPT_DAYS` (90) |
| Never reviewed | 90 days after it was recorded | `CLIP_RETENTION_KEPT_DAYS` (90) |

The exam start screen shows whatever is configured, and so does `GET /api/proctoring/clip-policy`.
It says the exam is recorded for integrity review and claims no legal compliance: whether these
periods satisfy any regulation is the university's call. Also to confirm with them: the default
**seat-zone crop** (`CLIP_SCOPE=zone`), and who may watch (the student's own instructor and the
directors, never the student).

**Migration `f4888564ca02` is applied to the dev database** (2026-10-07, after a full backup).
The first start without it failed with a traceback about a missing table. Since then the API
checks its database's migration at startup and refuses, in one line naming the command to run,
when the database is behind (`app/core/migrations.py`). Other machines: run
`alembic upgrade head` after pulling, as `run.md` says.

### ✅ D-ML-7 resolved (2026-09-18): Mrsad runs on stock VGGFace2
The aligned LFW evaluation (docs/ML_EVALUATION.md) found stock ahead of the team's fine-tuned
checkpoint on every measure, and the team took the decision spec §4.8 leaves to them:

| | Fine-tuned | Stock VGGFace2 **(in use)** |
|---|---|---|
| 10-fold accuracy | 92.18% ± 0.86% | **96.93% ± 0.62%** |
| Equal error rate | 8.50% | **4.87%** |
| TAR at FAR = 0.1% (the real operating point) | 53.27% | **93.37%** |

Applied: `FACE_CHECKPOINT_SOURCE=vggface2`, `MATCH_ACCEPT=0.47`, `MATCH_REVIEW=0.39` (stock's
own measured operating points), and `ENROLL_CONSISTENCY=0.60` — re-measured on stock rather than
carried over, since thresholds do not transfer between models. `FACE_CHECKPOINT_PATH` is no
longer needed: stock's weights come from torch's cache. The fine-tuned checkpoint remains
supported and documented, so the decision is reversible.

**Re-enrollment is now enforced, not assumed.** The dev database happened to hold zero
enrollments when the switch happened, which would have made the rule true by accident. Instead
(D-ML-12): the API logs a startup warning counting stale embeddings, `GET /api/students` returns
`stale_students`, and the enrollment page shows a banner. Verified by planting embeddings on the
old model version: the startup warning fired, the count surfaced in API and UI, and a real photo
of that student came back `reject` with the only candidate at **−0.063** — a checkpoint change
produces no match, never a confident wrong one.

## Parked / deferred work
Recorded here so nothing is lost. None of these is designed or started, and no stubs, flags or
migrations exist for them. The Reports workspace (2026-10-06) is complete, so it is not listed.

- **Computer-exam proctoring (one webcam per student).** Not built. The current proctoring is
  shared room cameras with seat zones (decision D1). This needs, among other things, a per-student
  exam type and webcam stream, a frame-source abstraction and admission control.
  - **Capacity finding (2026-10-08):** one webcam frame costs about 160–190 ms on this CPU
    (MTCNN + YOLO, one face). Thirty per-seat webcams on one machine would get roughly one frame
    every 5–6 s each, too few for a 3-second persistence rule.
  - The design must choose: a GPU, fewer frames with longer thresholds, or keeping room cameras.
- **Workstation monitoring agent** (allowed-application policy, AI-tool detection, a desktop agent
  on lab PCs). Not built, and **depends on computer-exam proctoring above**. Its brief's three
  lab assumptions (Windows lab PCs, in-person exams on managed PCs, students as standard users)
  are still unconfirmed.
- **Proctoring evidence clips** (5 s before and after an event). **Not parked: built and verified
  on 2026-10-07** (ARCHITECTURE.md §8.10), and running on the dev stack. Still open: the
  university's sign-off on the retention defaults (90 days kept, 7 days after a dismissal).
- **Smartwatch detection.** A feasibility question only.
  - The pixel budget is likely too small: from a room camera, a wrist covers very few pixels.
  - Stock YOLO11n (COCO) has no watch class, so any detector would need training, which means a
    Colab notebook for the team, never this machine (D-ML-13).
- **Refactor: 4a's CameraBinder registry and 4b's TickJob registry** (ARCHITECTURE_REFACTOR.md
  §8, O3/R5 and O4). Not started. Each replaces a hard-coded choice (the camera socket's
  `if kind == "exam"`, the ticker's three jobs) with a registry: a design change with only two or
  three entries today, and not on the team's list for the Mrsad-only pass. Step 4c, parked here
  before, is done (ARCHITECTURE_REFACTOR.md §8, "The Mrsad-only pass, phase 1").

## Done so far
- **Phase 0:** investigation and planning docs. The team confirmed three product decisions:
  1. room cameras with seat zones for proctoring;
  2. browser webcam frames over a WebSocket;
  3. instructors finalize regular-class absences.
- **Phase 1:** two Docker Compose Postgres stacks (Mrsad's is pgvector-enabled), and the full
  mock SIS API with auth, reads, the idempotent drop, and director CRUD. 43 tests.
- **Phase 2:** the SIS frontend (`SIS/frontend_sis`), with no backend changes needed.
  - **Hosted "Login with SIS" page (`/login?redirect_uri&state`, plan §6.2):**
    - rejects malformed links (a `redirect_uri` that isn't http(s) or has a fragment or
      credentials; missing or oversized `state`) without showing the form;
    - always asks for credentials and sends `redirect_uri` verbatim, so the SIS API's allowlist
      decides;
    - on success calls `location.replace(redirect_uri#token=…&state=…)` and stores no SIS
      session;
    - the page cannot be framed, and it sends no referrer.
  - **Director console:**
    - University (name and logo, plus semesters), Students, Instructors (with assigned
      sections), Courses, and Sections (sections with instructor and room, the weekly schedule,
      and the roster: enroll, drop with confirmation, re-enroll);
    - director-only, with the session in `sessionStorage` and sign-out on any 401.
  - **Tests:** 39 Vitest + RTL tests; Playwright end-to-end specs (`hosted-login`, read-only;
    `admin-flow`, which creates data and runs only with `E2E_ALLOW_MUTATIONS=1`); ESLint;
    `vite build`.
- **Phase 3:** the Mrsad backend foundation.
  - **Schema:** all 23 tables in plan §5.2, in one Alembic migration that also enables `vector`.
    CHECK constraints and a partial unique index enforce the human-in-the-loop invariants.
  - **`sis_client.py`:** the only SIS I/O. It covers the cached public key with a single
    rate-limited refetch, the §3.5 reads, userinfo, and the drop write (implemented and
    unit-tested; first used in Phase 7). Every response is validated against the contract.
  - **Auth (`core/auth.py`, `api/deps.py`):** SIS RS256 verification and Platform Admin HS256
    tokens, each accepted only on its own routes. Principal resolution checks that the tenant is
    onboarded and active, and runs a lazy sync for unknown users. RBAC section scoping covers
    all three roles.
  - **Platform Admin:**
    - `python -m app.cli create-platform-admin` (no default credentials);
    - login with rate limiting and timing-safe checks;
    - onboarding (`POST /api/admin/universities`, which also works when the SIS is down);
    - `PATCH` for timezone and `is_active`; a manual sync endpoint.
  - **SIS sync:** fetches a full snapshot, then applies it in one locked transaction. It runs on
    onboarding, on a periodic lifespan task, from director "Sync now", and lazily. Failures are
    recorded and nothing partial is written.
  - **Endpoints:** `/api/me` (all three roles; directors' names come from SIS userinfo),
    `/api/branding` (live from the SIS, TTL cache, stale value on outage), `/api/sections`
    (role-scoped), `/api/sync`, `/api/health`.
  - **Tests:** **65 pytest tests.** 60 run against the real `mrsad_test` pgvector database with a
    contract double for the SIS; 5 are live tests against the real running SIS.
- **Phase 4:** the Mrsad frontend shell and scheduling, end to end across both systems.
  - **Scheduling (backend):** `services/scheduling_service.py` turns the synced timetable plus
    ad-hoc sessions into the sessions happening on a given day, in the **tenant university's
    timezone**, limited to the semester containing that day, scoped by role, and combining
    sections of the same course that meet at the same time with the same instructor. Every
    function takes `now` as an argument, so nothing depends on the wall clock.
  - **New endpoints:** `GET /api/dashboard/today` (today's **unfinished** sessions),
    `GET /api/attendance/current` (the one session covering now, instructors and directors
    only), and `GET/POST/DELETE /api/adhoc-sessions` (spec §4.11 B extra sessions, which stay
    in Mrsad).
  - **Frontend (`marsad/frontend`):** the two-button home page; the §6.2 callback that checks
    the `state` nonce and strips the fragment before anything else; the shell with the live
    SIS logo, the five nav items, and a footer on every page; the dashboard; the Attendance page
    with the auto-detected session and extra-session management; Proctoring, Reports, and Help;
    and the Platform Admin console as its own visually separate surface.
  - **Honest empty states:** a day with nothing scheduled renders nothing at all, and pages that
    are not built yet say so and name the phase that will build them.
  - **Tests:** 15 frozen-clock scheduling tests (80 pytest total), 25 Vitest + RTL tests, and a
    Playwright test that runs the whole cross-system login-to-dashboard chain against both real
    backends.
- **Phase 5:** face recognition, served for real and wired into biometric enrollment.
  - **`mrsad_ml` package** (`ML/mrsad_ml/`, installed editable): the embedder (512-d vectors,
    **strict checkpoint load**), the MTCNN detector, and the accept/review/reject rule. The
    package knows nothing about HTTP or the database.
  - **Strict load (D-ML-1, risk R2 closed):** the checkpoint is a 716-tensor backbone
    `state_dict` still carrying VGGFace2's `logits.*` head. Exactly those two keys are dropped
    and everything else must match. The notebook's `strict=False` would have accepted a
    checkpoint for a different architecture and produced embeddings that look normal and mean
    nothing.
  - **Serving:** a spawn `ProcessPoolExecutor` that loads the models once per worker, started
    during the lifespan so a bad checkpoint is found at startup. With no checkpoint the API
    still runs and the ML endpoints answer **503 with the reason**; `/api/health` reports
    `face_recognition` as ready / not_configured / unavailable.
  - **Enrollment (spec §4.3):** 3–5 photos, multipart, **held only in memory**. Exactly one
    face per photo; every *pair* must agree (not the average); a failing batch is refused
    entirely; vectors are stored with the `model_version` that made them and the bytes are
    dropped. Plus verification of a fresh capture against the whole university, and deletion.
  - **Identity search:** one ORM pgvector query, best photo per student, always filtered by
    university, active status and `model_version`, with an optional roster filter for Phase 6.
  - **Director UI:** camera capture with thumbnails, a file fallback, honest camera errors, and
    a plain statement that the signature is kept and the photo is not. Reached from the user
    menu, so the spec's five nav items are untouched.
  - **Aligned LFW re-evaluation** of both checkpoints, replacing the notebook's unaligned
    number, and the checkpoint switch that followed — see the resolved decision above.
- **Phase 6:** live attendance, from camera frame to finalized register.
  - **Session lifecycle** (`services/attendance_service.py`): `active → ended → finalized`.
    Starting takes the **key of the detected session**, never a course id (spec §4.11), and is
    idempotent so a page reload cannot split a class in two. **Finalize is the only thing that
    creates an absence** (D3), attributed to the instructor, with no model confidence.
  - **Camera path** (`app/ws/routes.py`): `/ws/camera` authenticates on the **first message**,
    binds to a session, and acks every frame so the page paces itself — one frame in flight,
    never a queue of stale ones. Frames are analysed and discarded.
  - **Recognition to mark** (`mrsad_ml/attendance_logic.py`, `services/live_attendance.py`):
    a pgvector search over **this session's roster only**, then K-of-T confirmation. Borderline
    scores become suggestions for the instructor and never count toward K.
  - **Live events** (`app/ws/hub.py`): `/ws/events` pushes marks, suggestions and session state
    to instructors and directors, scoped to the sections they can see; a subscriber that stops
    reading has events dropped rather than buffered without limit.
  - **Ticker** (`workers/ticker.py`): ends sessions past their end time, guarded so it cannot
    apply the transition twice, and **never finalizes**.
  - **Review UI** (`frontend/src/pages/LiveAttendance.jsx`): who was seen (with confidence and
    review state), who has **not been seen yet** — labelled as that, not as absent —
    suggestions to accept or dismiss, overrides, and Finalize with a plain statement of how many
    absences it will record.
  - **Injected clock** (`app.state.clock`): the API no longer reads the wall clock anywhere, so
    "what is happening now" and "has this session ended" are both testable.
- **Phase 7:** absence automation and notifications (spec §4.6).
  - **The state machine** (`services/absence_automation.py`) runs on every absence that becomes
    **final** — i.e. from Finalize, the real Phase 6 trigger. The absence **count is derived**
    from finalized attendance rows every time, never stored, and the state row is locked for the
    length of the decision.
  - **Warning letter** once ever at the threshold, to the student **and** their instructor, over
    email **and** WhatsApp, in the spec's exact wording.
  - **Drop prompt** at the drop threshold and again per `re_ask_interval` after a "No" — an
    **in-platform** decision that is never emailed, with at most one open at a time.
  - **Yes** writes to the **SIS first** and only then to Mrsad; if the SIS refuses, nothing
    local changes, the prompt records the reason, and the instructor can retry. **No** keeps the
    student, reminds them, and schedules the next question.
  - **Notifications** (`services/notifications/`): real `aiosmtplib` and Twilio, a log row
    written before the attempt with a `dedupe_key`, delivery after the commit, and `sent` or
    `failed` with the reason. A missing credential is a **failed row naming the setting**, never
    a silent skip.
  - **UI:** the director's per-course thresholds (each explained in words), drop prompts on the
    dashboard, and a notifications page that shows failures and warns when a channel cannot
    send.
- **Phase 8:** exam proctoring (spec §4.5, decision D1).
  - **Starting an exam** (`services/exam_service.py`) over one section, several sections of a
    course, or several courses sharing a hall. Each student keeps **their own** course and
    section, so a combined hall does not misattribute anyone. A student enrolled in two of the
    exam's sections is **refused with their name** rather than silently assigned to one — the
    absence notice would otherwise go to the wrong instructor.
  - **Pre-attendance with a grace window.** Recognition anchors a **seat zone** per student
    (decision D1), not a one-time identity check. Everyone starts `pending`; the window closing
    is what turns the rest into absences.
  - **The window closes on the ticker**, or early by hand, or when the exam ends during it. All
    three paths go through one function, so a student who never arrived is never left `pending`.
  - **Absences reuse Phase 7 entirely** (`services/exam_absences.py`): the §4.5 notice to the
    student and to *that student's own* instructor, and the §4.6 state machine — the warning
    letter and the drop prompt — because missing an exam is an absence in that course
    (D-AUTO-2). `final_absence_count` sums lecture and exam absences, so the count stays derived
    and is never stored twice.
  - **Monitoring** (`services/live_proctoring.py`): YOLO (stock `yolo11n.pt`, nothing trained)
    plus an IoU tracker, with the three checks run **per seat zone** and measured in **seconds**.
    Embedding is skipped once the register is settled, which is what makes monitoring affordable.
  - **Events are flags, not verdicts.** Every one carries confidence, a timestamp and
    `review_status=unreviewed`; only an instructor may confirm or dismiss one, and the reviewer
    is recorded. A detection that fits no seat is stored with `student_id = null` and its camera
    rather than pinned on whoever is nearest.
  - **Extra room cameras** pair with a short-lived code (`/api/exams/pair`, `pages/CameraStation.jsx`,
    route `/camera`, outside the signed-in shell). The code is hashed, shown once, expires, and
    buys exactly one thing: the right to stream into one exam. A paired tablet is told the exam
    id, its own label and when the exam ends — **no roster, no names, no events**.
  - **UI** (`pages/Proctoring.jsx`): start an exam over chosen sections, watch the register
    settle, see events with Confirm/Dismiss, and manage pairing codes.
- **Phase 9:** reporting (spec §4.7) — four pulled views, every one a live query.
  - **No reports table, no cache, no stored totals** (`services/reporting_service.py`). §4.7 ends
    by saying the reports are queries over `attendance`, `exam_pre_attendance` and
    `proctoring_events`, so reopening one re-reads the records: a correction an instructor made
    in between shows up, because the records are the truth and the report is only a view.
  - **Nothing is pushed.** Every endpoint is a GET that writes nothing, sends nothing and queues
    nothing — which is the distinction §4.7 exists to draw against §4.5 and §4.6.
  - **Post-exam report:** the spec's three lists — present with their detected timestamp, absent,
    and flagged for review with each event's type, timestamp, confidence and review state. Events
    the pipeline could not tie to a seat appear in their own group rather than being dropped.
    A report for an exam still running says so instead of implying the register is final.
  - **Daily digest:** who was absent in a course on a day, plus **how many of that day's sessions
    are not yet finalized** — without that number an empty digest cannot be told apart from "you
    have not finished taking attendance".
  - **Semester summary:** every student with at least one absence, with their total and attendance
    rate. The total comes from `absence_automation.final_absence_count` — the same function §4.6
    uses to decide on a warning letter, so the report and the letter cannot disagree.
  - **Historical dashboard:** Semester → Course, then the past exams and past sessions of that
    course, each openable in full.
  - **Students see only themselves** (`GET /api/me/records`): no student id in the path, so the
    only record it can return is the caller's own. Only finalized sessions appear — a provisional
    "absent" that later becomes present would tell them something untrue about themselves.
- **After Phase 9 — sign-in pages restyled** (both `/` and `/admin/login`), from the team's
  reference image `mrsadLogindemo.png`: the Mrsad logo above a centred title, one line of
  guidance and a call to action, with a light/dark switch in the corner.
  - **Both spec'd entry points stay** (§4.1.2). "Login with SIS" is the primary, in the accent
    colour (white on dark, black on light — see the colour note below); "Login as
    Admin" is a plain underlined link beneath it, though still a `<button>` element. The reference
    shows one button; the spec requires two.
  - **The theme switch is a third control on a page the spec says has "exactly two buttons".**
    That reads as two *login entry points*, and a theme switch is not one — but it is a judgement
    call, easy to remove if the team reads the spec more literally. The existing test now asserts
    the two logins while excluding the switch by name.
  - **The logo has no transparency** (opaque black on white), so it is blended into the page with
    CSS rather than shown as a white tile — see ARCHITECTURE.md §4.4. The asset itself is
    untouched. A transparent PNG (or an SVG) would be sturdier than a blend mode if the team ever
    has the source artwork.
  - **Vite now serves `marsad/public`** (`publicDir: '../public'`); `frontend/public` never existed.
  - **The page follows the OS colour scheme until someone picks one**, as the rest of the app
    already does. The reference happens to be dark; it is not forced.
  - Verified in real Chrome: pixel-exact logo blend in both themes and across a live toggle, the
    choice remembered across reload, no horizontal overflow at 360 px. 95 frontend tests, ESLint
    and `vite build` clean.
  - Also corrected two stale statements in ARCHITECTURE.md §4.3 (Proctoring and Reports were
    described as unbuilt, and live capture as "Phase 6").
- **After Phase 9 — the accent colour is black and white, not teal.** The team asked for the
  main colour to be black and white. The accent token (`--accent`) is now near-black on the light
  theme and near-white on the dark one, and its text colour flips to match, so every primary button
  and the current-page rule in the nav follow from that one change.
  - **Deliberately not changed:** the green/amber/red *status* colours (success pills such as
    "In progress", warnings, errors). They carry meaning rather than brand, so they stay. The
    Platform Admin console keeps its own blue-grey palette (it was never green), and the separate
    mock SIS UI is untouched.
- **After Phase 9 — header and footer reworked**, following the dashboard reference: simpler,
  aligned, and correct in both themes. See ARCHITECTURE.md §4.2 and §4.4.
  - **Simpler:** the header is now logo, the five nav items, a bare theme icon, the signed-in
    person and a plain-text Sign out — no bordered buttons, and the same ground as the page. The
    three always-visible links (Face enrollment, Absence automation, Notifications) moved into a
    real **user menu**, where spec §7 / D-UI-7 already said they belong. **This means those tools
    are now one click further away** for directors and instructors; a student has no menu.
  - **Aligned:** the header uses the page's own column, so its edges match the content below it
    (0px off, measured) and every item shares one vertical centre. The footer is centred.
  - **The dark-mode university logo** showed a white tile, because the SIS's logo is an *opaque*
    image with a white ground. Emblems (square images) are now clipped to a circle, and other
    shapes get a small light plate in dark mode. A transparent logo from the SIS would be the
    sturdier fix.
  - **A bug found by measuring, not looking:** between about 760 and 900px wide the header did not
    fit on one row and the whole page scrolled sideways. The two-row layout now starts at 900px,
    and all five nav items fit down to 360px (320px scrolls the nav row).
  - The admin console header now uses the same structure and also gets a theme switch.
  - 108 frontend tests (13 new: the menu's open/close paths and who gets one, the logo shape
    logic, the footer, the admin header), ESLint and `vite build` clean.
  - **A tooling note for whoever runs the dev server:** overwriting an existing file with a
    truncate-then-write (`cat >`) can leave a running Vite dev server serving it as an *empty
    module* until the file is touched — a blank page with "does not provide an export named …".
    Writing to a temp file and renaming avoids it.
- **Phase 10:** hardening. The platform is now reviewed end to end rather than phase by phase.
  - **Help is real** (`pages/Help.jsx`, spec §4.12). It is written per role, and each person sees
    only their own topics: sign-in, attendance with Finalize, extra sessions, exams and the grace
    window, extra cameras, warnings and SIS-first drops, notifications, reports, privacy and
    troubleshooting for instructors; enrollment and thresholds for directors; and a short,
    different set for students. Every statement describes built behaviour, and tests pin the
    wording the invariants rely on (D-UI-8).
  - **One end-to-end chain across both systems** (`e2e/full-chain.spec.js`, D-TEST-4). It runs
    admin onboarding → director thresholds → **enrollment by camera** → SIS login → live
    attendance → Finalize → warning letters → an exam with a **paired tablet** → notices → drop
    decisions (No, and a Yes that removes the student from the SIS first) → reports → a
    student's own view. It uses every real service and the real model. `e2e/security.spec.js`
    checks the running stack. The rotted Phase 4 and Phase 6 one-offs are gone.
  - **Security review**; the full account is in ARCHITECTURE.md §10.
    - **Found and fixed:** a burst bypass of the admin login limit; an uncapped camera pairing
      path that stalled the event loop; `CORS_ORIGINS` accepting `*`; WebSockets open to any page;
      logs that could carry the row an error failed on (Postgres `DETAIL`, a Prisma invocation
      with a password hash); no security headers on the API; WebSocket disconnects logged as
      crashes.
    - **Resolved:** httpx's INFO request logging (now WARNING).
  - **Production headers shipped, not just documented:** `deploy/nginx.conf` for both UIs,
    verified in a container, with the whole e2e suite run against the production builds behind
    them.
  - **Two gaps closed:** ended exams whose flags are unreviewed stay reachable (D-EXAM-8), and
    drop decisions are grouped by course (D-UI-9).
  - **Declined:** the optional full-stack compose file (D-SEC-7). The root `README.md` gives the
    verified start order instead.
  - **Every earlier known issue got an explicit call**: see "Known issues" below.

## Key files implemented
*Each list below gives the paths as that phase created them. The 2026-10 refactor moved most
backend and UI files into `core/`, `features/` and `shared/`. The current layout is in
ARCHITECTURE.md §0 and the READMEs beside the code. ARCHITECTURE_REFACTOR.md §8 maps each
move.*

**Evidence clips (2026-10-07)**, under `marsad/`:
- **Backend, added:**
  - `app/features/proctoring/__init__.py`, and `app/features/proctoring/clips/`:
    `__init__`, `ports`, `window`, `buffer`, `recorder`, `encoder`, `storage`, `streaming`,
    `service`, `worker`, `runtime`, `hooks`, `flags`, `schemas`, `models`, `routes`
  - `alembic/versions/20261006_f4888564ca02_evidence_clips.py`
- **Backend, also added:** `app/core/migrations.py` (the startup schema guard) and
  `tests/test_schema_check.py`.
- **Backend, changed:**
  - `app/core/config.py` (the `CLIP_*` settings) and `app/core/enums.py` (`instructor_flag`,
    `ClipStatus`, `ClipScope`)
  - `app/models/exam.py` (nullable `confidence`, `flagged_by`, two CHECKs) and
    `app/models/__init__.py`
  - `app/main.py` (the runtime, the worker and purge tasks, CORS `Range` / `Content-Range`) and
    `app/api/router.py`
  - `app/api/exams.py` (events with their clip, retention on review, camera feeds) and
    `app/schemas/exam.py`
  - `app/ws/routes.py` and `app/services/live_proctoring.py` (the four hooks)
  - `app/features/reporting/{exam_report,schemas}.py` and
    `app/features/reporting/workspace/{rows,schemas}.py` (a flag's confidence may be absent)
  - `requirements.txt` (`imageio-ffmpeg==0.6.0`), `pyproject.toml` (mypy override),
    `.env.example`
- **Backend tests:**
  - added `tests/test_clips_logic.py`, `tests/test_clips_encoder.py`, `tests/test_api_clips.py`,
    `tests/test_clips_socket.py` and `tests/clip_probe.py`;
  - extended `tests/fake_inference.py` (`room_jpeg`).
- **Frontend, added:** `src/features/proctoring/clips/`: `clipState.js`, `clipApi.js`,
  `ClipPlayer.jsx`, `FlagRow.jsx`, `RecordingNotice.jsx`, `clips.css`, and their tests, plus
  `src/pages/ProctoringClips.test.jsx`.
- **Frontend, changed:**
  - `src/pages/{Proctoring,Help,CameraStation}.jsx`
  - `src/features/reporting/{ExamReport,StudentDetail}.jsx` and `present.js`
  - `src/pages/{Proctoring,Help}.test.jsx` (one statement each, see the checks)
- **Docs and rules:** `marsad/docs/{PROGRESS,ARCHITECTURE,IMPLEMENTATION_PLAN,ARCHITECTURE_REFACTOR}.md`,
  `marsad/docs/clip_encode_contention.json`, `marsad/CLAUDE.md`, the root `CLAUDE.md`, and
  `marsad/.gitignore`.

**Infrastructure (Phase 1):**
- `SIS/docker-compose.yml`, `marsad/docker-compose.yml`
- `*/docker/postgres-init/01-create-test-db.sh`
- env examples, `.gitignore`, `.gitattributes`

**SIS backend (Phase 1):** everything under `SIS/backend_sis/` (see `SIS/CLAUDE.md`).

**SIS frontend (Phase 2)**, under `SIS/frontend_sis/`:
- `package.json`, `package-lock.json`, `vite.config.js`, `eslint.config.js`,
  `playwright.config.js`, `index.html`, `.env.example`
- `src/main.jsx`, `src/App.jsx`, `src/styles.css`
- `src/api/client.js`
- `src/auth/{AuthContext.jsx,context.js,session.js,hostedLogin.js,navigation.js}`
- `src/components/{Layout,RequireDirector,ErrorMessage}.jsx`, `src/components/useLoad.js`
- `src/pages/{Login,Universities,Students,Instructors,Courses,Sections}.jsx`
- tests: `src/**/*.test.{js,jsx}`, `src/test/{setup.js,utils.jsx}`, `e2e/*.js`
- **Also changed:** `SIS/.gitignore` (Playwright output folders).

**Mrsad backend (Phase 3)**, under `marsad/backend/`:
- `app/main.py`, `app/cli.py`
- `app/core/{config,database,errors,passwords,rate_limit,auth,sis_client}.py`
- `app/models/*.py`
- `app/services/{sync_service,identity_service,access,branding_service,tenant_service}.py`
- `app/api/{deps,identity,admin,sync,health,router}.py`, `app/schemas/*.py`
- `app/workers/periodic_sync.py`
- `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`,
  `alembic/versions/20260917_ac018e9d954b_initial_schema.py`
- `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `.env.example`,
  `.env.test.example`
- `tests/{conftest,fake_sis,test_*}.py`, `tests/live/test_live_sis.py`

**Mrsad backend (Phase 4)**, added under `marsad/backend/`:
- `app/services/scheduling_service.py`, `app/schemas/scheduling.py`, `app/api/scheduling.py`
- **Also changed:** `app/api/router.py` (registers the scheduling router) and
  `tests/live/test_live_sis.py` (derives the university name from the SIS instead of hardcoding
  it)
- tests: `tests/test_scheduling.py`

**ML (Phase 5)**, under `marsad/ML/`:
- `pyproject.toml` (the `mrsad_ml` package), `mrsad_ml/__init__.py`, `mrsad_ml/errors.py`,
  `mrsad_ml/py.typed`
- `mrsad_ml/recognition/{__init__,embedder,face_detector,matcher}.py`
- `evaluation/evaluate_lfw_aligned.py`
- **Unchanged on purpose:** `senior.ipynb` (the team's training record) and the gitignored
  `finetuned_facenet_arcface_final.pth`.

**Mrsad backend (Phase 5)**, added under `marsad/backend/`:
- `app/workers/inference.py` (the process pool), `app/services/enrollment_service.py`,
  `app/services/recognition_service.py`, `app/api/enrollment.py`, `app/schemas/enrollment.py`
- `requirements-ml.txt`, `requirements-nodeps.txt`
- **Also changed:** `app/core/config.py` (ML settings), `app/main.py` (pool lifecycle),
  `app/api/health.py` (`face_recognition` check), `app/api/router.py`, `requirements.txt`
  (python-multipart), `requirements-dev.txt` (scikit-learn/scipy for the evaluation),
  `pyproject.toml` (the `model` marker, `mypy_path`), `.env.example`
- tests: `tests/test_ml_models.py` (marker `model`), `tests/test_matcher.py`,
  `tests/test_recognition_service.py`, `tests/test_api_enrollment.py`, `tests/fake_inference.py`
- **Also changed:** `tests/test_api_identity.py` (health now reports face_recognition)

**Mrsad frontend (Phase 5)**, added under `marsad/frontend/`:
- `src/pages/Enrollment.jsx`, `src/pages/Enrollment.test.jsx`, `src/hooks/useCamera.js`
- **Also changed:** `src/App.jsx` (the `/enrollment` route), `src/components/Header.jsx` (the
  director's menu link), `src/api/client.js` (multipart support), `src/styles/global.css`,
  `src/test/{setup.js,utils.jsx}`

**Docs (Phase 5):** `docs/ML_EVALUATION.md`, `docs/ml_evaluation_results.json`.

**Repository root (Phase 10):** `README.md` (new: what this is, how to run it, how to demo it).

**Mrsad backend (Phase 10)**, under `marsad/backend/`:
- **Added:** `app/core/security_headers.py`, `tests/test_security.py`
- **Changed:**
  - `app/core/rate_limit.py` (rewritten: `admit`, no key created on check, aged-out keys
    deleted)
  - `app/core/config.py` (exact-origin validation; `CAMERA_PAIR_*`)
  - `app/main.py` (quiet httpx/httpcore, the pairing limiter, the headers middleware, no docs in
    production)
  - `app/core/database.py` (`hide_parameters`)
  - `app/core/errors.py` (data-free logging of database and validation errors)
  - `app/api/admin.py` (the login counts on arrival)
  - `app/api/exams.py` (pairing capped; `GET /api/exams/awaiting-review`)
  - `app/api/attendance.py` (an honest refusal for finalized sessions)
  - `app/api/health.py` (`email`, `whatsapp`)
  - `app/services/exam_service.py` (pairing checked in a thread; `ended_exams_awaiting_review`)
  - `app/schemas/exam.py` (`ExamAwaitingReviewResponse`)
  - `app/ws/routes.py` (origin check before accept; the pairing cap on `camera_code`; early
    disconnects are ordinary closes)
  - `app/services/notifications/{service,channels}.py` (failures logged by row id; no number in
    the E.164 error)
- **Tests changed:** `tests/test_api_exams.py`, `tests/test_ws_and_ticker.py`,
  `tests/test_notifications.py`, `tests/test_api_identity.py`

**Mrsad frontend (Phase 10)**, under `marsad/frontend/`:
- **Added:** `src/pages/Help.test.jsx`, `deploy/nginx.conf`, `e2e/full-chain.spec.js`,
  `e2e/security.spec.js`, `e2e/support.js`
- **Changed:**
  - `src/pages/Help.jsx` (rewritten)
  - `src/components/DropPrompts.jsx` (grouped by course)
  - `src/pages/Proctoring.jsx` (ended exams to review)
  - `src/pages/Reports.jsx` (where flags are reviewed)
  - `src/styles/global.css` (Help and grouped decisions)
  - `src/test/setup.js` (a 3 s async wait)
  - `src/pages/{Automation,Proctoring}.test.jsx`
  - `e2e/env.js` (the chain's environment)
- **Removed** (superseded by `full-chain.spec.js`): `e2e/login-and-dashboard.spec.js`
  (Phase 4) and `e2e/live-attendance.spec.js` (Phase 6). Both were agent-created and never
  committed.

**SIS (Phase 10):**
- **Added:** `SIS/backend_sis/tests/security.test.js`, `SIS/frontend_sis/deploy/nginx.conf`
- **Changed:** `SIS/backend_sis/src/middleware/errorHandler.js` (data-free logging of Prisma and
  Postgres errors) and `SIS/backend_sis/src/config.js` (exact-origin `CORS_ORIGINS`)

**Docs (Phase 10):** `marsad/docs/{PROGRESS,ARCHITECTURE,IMPLEMENTATION_PLAN}.md`,
`marsad/CLAUDE.md`, `SIS/CLAUDE.md`.

**Mrsad backend (Phase 9)**, added under `marsad/backend/`:
- `app/services/reporting_service.py`, `app/api/reports.py`, `app/schemas/reports.py`
- **Also changed:** `app/api/router.py` (the reports router)
- tests: `tests/test_api_reports.py`

**Mrsad frontend (header and footer rework, after Phase 9)**, under `marsad/frontend/`:
- `src/components/{BrandLogo,UserMenu}.jsx`, `src/components/Header.test.jsx`
- **Also changed:** `src/components/{Header,Footer,ThemeToggle}.jsx`,
  `src/pages/admin/AdminConsole.jsx` (same header structure), `src/styles/global.css`,
  `src/styles/tokens.css` (`--content-max`, `--gutter`), `src/pages/Enrollment.test.jsx`
  (the enrollment link now lives in the user menu), `docs/ARCHITECTURE.md`

**Mrsad frontend (sign-in restyle, after Phase 9)**, under `marsad/`:
- `public/images/logo.png` (the team's asset; it was untracked, so it needs staging)
- `frontend/src/components/{LoginLayout,ThemeToggle}.jsx`
- **Also changed:** `frontend/src/pages/Home.jsx`, `frontend/src/pages/admin/AdminLogin.jsx`,
  `frontend/src/styles/global.css` (the sign-in block replaces the unused `.home-actions`),
  `frontend/src/hooks/useTheme.js` (a layout effect, so the theme is set before first paint),
  `frontend/vite.config.js` (`publicDir`), `frontend/src/App.test.jsx`,
  `docs/ARCHITECTURE.md`

**Mrsad frontend (Phase 9)**, under `marsad/frontend/`:
- `src/pages/Reports.test.jsx`
- **Also changed:** `src/pages/Reports.jsx` (rewritten from a placeholder into the four reports
  plus the student self-view), `src/App.test.jsx` (Reports is a real page now),
  `src/components/Pieces.jsx` (`NotBuiltYet` removed — nothing is unbuilt any more)

**Mrsad backend (Phase 8)**, added under `marsad/backend/`:
- `app/services/exam_service.py`, `app/services/exam_absences.py`,
  `app/services/live_proctoring.py`
- `app/api/exams.py`, `app/schemas/exam.py`, `app/ws/exam_sessions.py`
- **Also changed:** `app/ws/routes.py` (the exam camera stream, and pairing-code
  authentication alongside a user token), `app/workers/inference.py` (`detect_scene`),
  `app/workers/ticker.py` (close due grace windows, end overdue exams, publish drop prompts),
  `app/services/absence_automation.py` (`final_absence_count` sums exam absences too),
  `app/services/drop_decisions.py` (the shared `publish_prompt`), `app/api/attendance.py`
  (uses it), `app/core/config.py` (YOLO, `PROCTOR_*_SECONDS`, `CAMERA_CODE_MINUTES`),
  `app/main.py`, `app/api/router.py`, `requirements-ml.txt`, `.env.example`
- tests: `tests/test_api_exams.py`, `tests/test_proctoring_logic.py`;
  `tests/test_ws_and_ticker.py` gained the exam camera socket, and `tests/fake_inference.py`
  gained room frames and `detect_scene`

**ML (Phase 8):** `marsad/ML/mrsad_ml/proctoring/{__init__,tracking,object_detector}.py`,
`marsad/ML/mrsad_ml/proctoring_logic.py`,
`marsad/ML/evaluation/measure_proctoring_throughput.py`.

**Mrsad frontend (Phase 8)**, under `marsad/frontend/`:
- `src/pages/CameraStation.jsx`, `src/pages/Proctoring.test.jsx`
- **Also changed:** `src/pages/Proctoring.jsx` (rewritten: start, live register, events with
  Confirm/Dismiss, pairing codes), `src/api/ws.js` (`openCameraStream` takes a pairing code),
  `src/App.jsx` (the `/camera` route, outside the shell), `src/App.test.jsx`,
  `src/test/setup.js` (stubs `WebSocket` so unit tests stay off the network)

**Docs (Phase 8):** `docs/proctoring_throughput.json`.

**Mrsad backend (Phase 7)**, added under `marsad/backend/`:
- `app/services/absence_automation.py`, `app/services/drop_decisions.py`
- `app/services/notifications/{__init__,templates,channels,service}.py`
- `app/api/automation.py`, `app/schemas/automation.py`
- **Also changed:** `app/api/attendance.py` (Finalize runs the state machine and publishes
  `drop_prompt.created`; the start endpoint can now start any session happening today, not only
  the single auto-detected one), `app/main.py` (channels on app state, the startup warning),
  `app/core/config.py` (SMTP/Twilio settings), `app/api/router.py`, `requirements.txt`,
  `pyproject.toml` (twilio has no type stubs), `.env.example`
- tests: `tests/test_absence_automation.py`, `tests/test_notifications.py`,
  `tests/test_api_automation.py`; `tests/fake_sis.py` gained the DELETE roster endpoint

**Mrsad frontend (Phase 7)**, added under `marsad/frontend/`:
- `src/pages/CourseSettings.jsx`, `src/pages/Notifications.jsx`,
  `src/components/DropPrompts.jsx`, `src/pages/Automation.test.jsx`
- **Also changed:** `src/App.jsx` (routes), `src/components/Header.jsx` (menu entries),
  `src/pages/Dashboard.jsx` (drop prompts)

**Mrsad backend (Phase 6)**, added under `marsad/backend/`:
- `app/services/attendance_service.py`, `app/services/live_attendance.py`
- `app/api/attendance.py`, `app/schemas/attendance.py`
- `app/ws/{__init__,hub,sessions,routes}.py`, `app/workers/ticker.py`
- **Also changed:** `app/main.py` (event hub, live-session registry, ticker, injectable clock,
  unpooled-database option), `app/api/deps.py` (the `Now` dependency), `app/api/scheduling.py`
  and `app/api/router.py`, `app/core/config.py` (`TICKER_INTERVAL_SECONDS`),
  `app/core/database.py` (`pooled=False` for tests), `app/services/identity_service.py`
  (`Principal.sis_user_id`)
- tests: `tests/test_attendance_logic.py`, `tests/test_api_attendance.py`,
  `tests/test_ws_and_ticker.py`; `tests/conftest.py` gained a frozen clock

**ML (Phase 6):** `marsad/ML/mrsad_ml/attendance_logic.py`.

**Mrsad frontend (Phase 6)**, added under `marsad/frontend/`:
- `src/pages/LiveAttendance.jsx`, `src/pages/LiveAttendance.test.jsx`, `src/api/ws.js`
- `e2e/live-attendance.spec.js` (removed in Phase 10, superseded by `full-chain.spec.js`),
  `e2e/make_y4m.py`
- **Also changed:** `src/pages/Attendance.jsx` (start a session, live view, the
  waiting-to-be-finalized list), `src/auth/AuthContext.jsx` (exposes the token for the
  WebSockets), `src/pages/Attendance.test.jsx`, `marsad/.gitignore` (`*.y4m`)

**Mrsad frontend (Phase 4)**, under `marsad/frontend/`:
- `package.json`, `package-lock.json`, `vite.config.js`, `eslint.config.js`,
  `playwright.config.js`, `index.html`, `.env.example`
- `src/main.jsx`, `src/App.jsx`, `src/api/client.js`, `src/hooks/useTheme.js`
- `src/auth/{AuthContext.jsx,context.js,session.js,sisLogin.js}`
- `src/components/{Shell,Header,Footer,Pieces}.jsx`
- `src/pages/{Home,AuthCallback,Dashboard,Attendance,Proctoring,Reports,Help,NotFound}.jsx`
- `src/pages/admin/{AdminLogin,AdminConsole}.jsx`
- `src/styles/{tokens,global}.css`
- tests: `src/App.test.jsx`, `src/auth/sisLogin.test.js`, `src/pages/Attendance.test.jsx`,
  `src/test/{setup.js,utils.jsx}`, `e2e/{env.js,login-and-dashboard.spec.js}` (the spec was
  removed in Phase 10, superseded by `full-chain.spec.js`)
- **Also changed:** `marsad/.gitignore` (Node and Playwright output folders).

## Database / API / frontend / ML changes
- **Mrsad database (evidence clips, 2026-10-07):** migration `f4888564ca02`.
  - It adds `proctoring_clips` and `proctoring_clip_access_log`.
  - On `proctoring_events` it adds the `instructor_flag` type and `flagged_by`, and makes
    `confidence` nullable, with CHECKs keeping a model event's confidence and a flag's author.
  - It is applied to `mrsad_test`, the throwaway databases, and, after a full backup, the dev
    database.
- **Mrsad API (evidence clips):**
  - new: `GET /api/proctoring/clip-policy`, `GET /api/exams/{id}/events/{event}/clip`,
    `GET …/clip/stream` (Range) and `POST /api/exams/{id}/flags`;
  - events now carry `clip` and `flagged_by`, and `confidence` may be null;
  - the live state carries `camera_feeds` and `seated_student_ids`;
  - the WebSocket gains `proctoring.clip`;
  - CORS now allows the `Range` request header and exposes `Content-Range`.
- **New dependency:** `imageio-ffmpeg` 0.6.0, which ships ffmpeg 7.1 (a GPL build with libx264).
- **SIS database:** migration `20260917104447_init` (Phase 1).
- **Mrsad database:** migration `ac018e9d954b`, 23 tables plus the `vector` extension.
  - It was **applied to the dev database** (`mrsad` on :5434).
  - The dev database now contains **Demo University** (onboarded, timezone Asia/Beirut, synced:
    8 students, 2 instructors, 3 courses, 4 sections, 7 schedule slots, 4 assignments, 16
    enrollments) and one dev Platform Admin, `admin@mrsad.local`.
- **Mrsad API:** `/api/me`, `/api/branding`, `/api/sections`, `/api/sync`, `/api/health`,
  `/api/admin/auth/login`, `/api/admin/universities` (GET, POST), `PATCH` and `POST .../sync`
  on `/api/admin/universities/{id}`.
- **Mrsad API (Phase 4):** `GET /api/dashboard/today`, `GET /api/attendance/current`,
  `GET /api/adhoc-sessions`, `POST /api/adhoc-sessions`,
  `DELETE /api/adhoc-sessions/{id}`. **No new migration:** `adhoc_attendance_sessions` already
  existed from the Phase 3 schema, and `alembic check` still reports no drift.
- **SIS frontend:** added (Phase 2). No SIS API routes were added or changed in Phase 2 or 4.
- **Mrsad frontend:** added (Phase 4), on :5174.
- **Mrsad API (Phase 5):** `GET /api/students`, `POST /api/students/{id}/face-enrollment`,
  `POST /api/students/{id}/face-enrollment/verify`,
  `DELETE /api/students/{id}/face-enrollment`. `/api/health` gained a `face_recognition` check.
  **No new migration:** `face_embeddings` already existed from the Phase 3 schema, and
  `alembic check` still reports no drift.
- **Mrsad API (Phase 7):** `GET/PUT /api/courses/{id}/automation-config`,
  `GET /api/drop-prompts`, `POST /api/drop-prompts/{id}/decision`, `GET /api/notifications`,
  `GET /api/notifications/channels`, and the `drop_prompt.created` / `drop_prompt.decided`
  events. **No new migration:** `absence_automation_config`, `absence_automation_state`,
  `drop_decision_prompts` and `notifications_log` all existed from the Phase 3 schema.
- **New dependencies:** `aiosmtplib` 5.1.3 and `twilio` 9.11.1.
- **Mrsad API (Phase 6):** `POST /api/attendance/sessions`,
  `GET /api/attendance/sessions/{id}`, `POST .../end`, `POST .../finalize`,
  `PATCH .../records/{student_id}`, `POST .../records/{student_id}/confirm`,
  `POST .../suggestions/{student_id}`, `GET /api/attendance/pending-finalization`, and the
  WebSockets `/ws/camera` and `/ws/events`. **No new migration:** `attendance_sessions`,
  `attendance` and `manual_override_log` already existed from the Phase 3 schema.
- **Mrsad API (Phase 9):** `GET /api/reports/exams/{id}`, `GET /api/reports/daily?course_id&date`,
  `GET /api/reports/semester?course_id&semester_id`, `GET /api/reports/history`,
  `GET /api/reports/history/course?course_id&semester_id`, and `GET /api/me/records`.
  **No new migration and no new table** — §4.7 says the reports are queries over records that
  already exist, and `alembic check` still reports no drift. **No new dependencies.**
- **Mrsad API (Phase 8):** `POST /api/exams`, `GET /api/exams`, `GET /api/exams/{id}`,
  `POST .../close-grace`, `POST .../end`, `GET .../events`,
  `PATCH .../events/{event_id}`, `GET/POST .../camera-codes`, and the **unauthenticated**
  `POST /api/exams/pair`. `/ws/camera` now also binds to an exam (`session_kind: "exam"`) and
  accepts a `{"type": "camera_code"}` first message in place of a token. **No new migration:**
  `exam_sessions`, `exam_pre_attendance`, `proctoring_events` and `camera_tokens` all existed
  from the Phase 3 schema, and `alembic check` still reports no drift.
- **Mrsad API (Phase 10):** `GET /api/exams/awaiting-review`. `/api/health` gained `email` and
  `whatsapp` (configured or not). Every HTTP response now carries the security headers, and
  `ENVIRONMENT=production` turns off `/docs`, `/redoc` and `/openapi.json`. Both WebSockets
  refuse a foreign `Origin`. **No new migration** (`alembic check`: no drift), **no new
  dependency**, and no SIS API route added or changed. The SIS now refuses a non-exact
  `CORS_ORIGINS` at start-up.
- **New dependency (Phase 8):** `ultralytics` (YOLO11), with the stock `yolo11n.pt` weights.
  **AGPL-3.0** — recorded as D-ML-4; nothing was trained.
- **ML (Phase 5):** `marsad/ML` is now the installable `mrsad_ml` package. The dev database
  holds no embeddings — the live check ran against a disposable container.
- **New dependencies:** torch 2.14.0+cpu, torchvision 0.29.0+cpu, numpy, pillow, requests, tqdm
  (`requirements-ml.txt`); facenet-pytorch 2.6.0 (`requirements-nodeps.txt`, installed
  `--no-deps` because it pins `torch<2.3` and `numpy<2`, neither of which installs on
  Python 3.13); python-multipart; scikit-learn and scipy for the evaluation only.

## Checks performed (Phase 2)
- **`npm test` (Vitest + RTL): 7 files, 39 tests passed.** They cover:
  - **Link validation:** `javascript:`/`data:` URIs, fragments, credentials, and missing or
    oversized `state` are rejected.
  - **Callback URL:** the token and state are placed only in the fragment, and
    `redirect_uri` is kept verbatim.
  - **Hosted login:**
    - `redirect_uri` is sent to the API, and the browser navigates to
      `redirect_uri#token&state` with the state round-tripping special characters;
    - no console session is created, and no `Authorization` header is sent;
    - `invalid_redirect_uri` and `invalid_credentials` are shown with no navigation, and a
      retry works;
    - malformed links show no form and make no API call;
    - an existing console session does not skip the credential prompt.
  - **Console:**
    - a director is signed in; instructors and students are refused and no session is stored;
    - a non-director or expired stored session is cleared;
    - the navigation has exactly five links; sign-out clears the session.
  - **Pages:**
    - student create (a blank phone is sent as `null`), field-level validation errors, edit
      and deactivate;
    - course create, and the delete 409 message;
    - section create (unassigned instructor and empty room sent as `null`);
    - adding a schedule slot;
    - enrolling (only active students not already enrolled are offered) and dropping with
      confirmation.
- **Mutation check on the unblocking piece:** two deliberate bugs in `hostedLogin.js` were
  each caught, by 3 failing tests apiece:
  1. putting the token in the query string instead of the fragment;
  2. accepting a `javascript:` redirect.
  The source was then restored and all 39 tests pass.
- **`npm run lint`** is clean. **`npm run build`** succeeds (293.8 kB of JS, 89.6 kB
  gzipped). **`npm audit`** reports 0 vulnerabilities.
- **Exit criteria, end to end, in a real browser** (Playwright driving the installed Edge,
  against the **real SIS API code** on a **disposable, freshly migrated and seeded
  `postgres:17` container**, later removed), 6 of 6 passed:
  - **Director sign-in → create course `E2E795988` → section Z (Fall 2026, Dr. Rana Saab, room
    "E2E Lab") → Wednesday 10:00–11:30 → enroll Sara Nassar.**
    - After a page reload the selection is still shown.
    - The SIS API confirmed the course, the section with the right instructor, the exact
      schedule slot, and the roster.
    - Dropping in the UI empties the API roster, and re-enrolling restores it.
    - **Direct Postgres reads confirmed** the course, section, slot, and `enrolled` row.
  - **Hosted login:**
    - lands on the allowlisted `http://localhost:5174/auth/callback`; the callback request's
      URL contains no token; `state` comes back unchanged (including `ä&=/`);
    - the token verifies RS256 against `/auth/public-key` with `aud ∋ mrsad`;
    - Back does not return to the login page;
    - a non-allowlisted `https://evil.example` is refused, with zero requests to it;
    - wrong credentials stay on the page;
    - a link without state shows no password field;
    - `X-Frame-Options: DENY` and `frame-ancestors 'none'` are present.
- **Against the real dev SIS** (:4000, its real `ALLOWED_REDIRECT_URIS` and seed accounts):
  the 5 hosted-login specs passed, and `admin-flow` correctly **skipped** (no mutation flag).
  Dev data is unchanged (3 courses, 16 enrollments).
- **Across both systems:** a token obtained through the real browser hosted-login flow
  (instructor Dr. Ahmad Khalil) was **accepted by the real Mrsad API** on `GET /api/me`
  (200, instructor, Demo University). A tampered copy got **401**.
- **Visual check:** screenshots of the hosted login page and the Sections page with schedule
  and roster. The pages are plain and functional, as intended. The screenshots are not
  committed.
- **Cleanup:** every server started for verification was stopped (SIS API :4000 and :4100, Vite
  :5173, Mrsad API :8000), as were the Playwright browsers. The disposable container and its
  scratch secrets file were removed. All those ports are free. Only the two long-running
  database containers from Phase 1 remain.

## Checks performed (Phase 3)
- **`pytest`: 65 passed** (`tests/live` ran, not skipped, with the SIS running). The suites cover:
  - **`sis_client`:** service-key header; public-key caching, TTL, rate-limited refetch, stale
    key during an outage; error mapping (5xx, timeout, connection error → unavailable; 4xx →
    response error; bad JSON or shape → contract error); drop sends both credentials with
    escaped ids and raises unless the SIS returns `{success: true}`.
  - **SIS tokens:** expired, wrong audience, wrong issuer, unknown role, `sub` ≠ `user_id`,
    foreign key, and garbage tokens are all rejected; a **hand-crafted HS256
    algorithm-confusion token is rejected**; key rotation is picked up after one refetch; an
    unreachable SIS with no cached key gives 503.
  - **Admin tokens:** round trip; wrong secret, expiry, and missing scope are rejected; the two
    token types never interchange.
  - **Schema:** `alembic check` finds no drift. Database constraints reject an AI attendance
    mark without confidence, a review without a reviewer, and a second open drop prompt.
    Cosine-distance ordering works through the ORM, and wrong vector dimensions are rejected.
  - **Sync:**
    - the initial sync creates the exact counts, and a re-sync is all zeros;
    - renames, deactivations, roster drops and re-enrollments, schedule removals, and
      instructor reassignment are all reflected, with history kept;
    - an SIS outage writes nothing except the failure;
    - a contract violation mid-snapshot rolls back every change;
    - an unknown university gives `sis_error`.
  - **API:**
    - `/api/me` works for all roles, and a missing token gives 401 with `WWW-Authenticate`;
    - a university that isn't onboarded or is inactive gives 403;
    - a lazy sync finds a user created in the SIS after the last sync; an unknown user gets 403;
      an inactive student gets 403;
    - an admin token is refused on university routes and an SIS token on admin routes;
    - branding: the second call is served from cache, and the stale value during an outage;
    - section scoping for director, instructor, and student, including after an SIS roster
      drop;
    - director sync returns 200; an instructor gets 403; an SIS outage gives 502;
    - health reports ok, and degraded when the SIS is down.
  - **Admin:** login records `last_login_at` and a bcrypt hash; wrong password and unknown email
    produce identical responses; rate limit → 429 with `Retry-After`; onboarding runs the first
    sync, a duplicate gives 409, a bad timezone 422, an unknown SIS university 422; onboarding
    works with the SIS down and the retry succeeds; `PATCH` validation and 404; CLI validation
    (length, email, 72-byte limit, duplicate) and the real CLI subprocess reading the password
    from stdin, which is never echoed.
  - **Live, against the real SIS:**
    - onboarding syncs **exactly the counts read directly from the SIS API**, and a re-sync is
      all zeros;
    - real instructor, student, and director tokens work on `/api/me`, with names from SIS data
      and userinfo;
    - wrong-route tokens get 401;
    - a forged RS256 token (foreign key) is rejected against the real public key;
    - branding `logo_url` equals the SIS value;
    - section scoping for Dr. Ahmad Khalil, Dr. Rana Saab, and the director.
- **`ruff check`** passes, **`ruff format --check`** is clean, and **`mypy --strict`** reports no
  issues (42 files).
- **End-to-end on the dev database** (real uvicorn on :8000 and the real SIS on :4000; a
  throwaway script, not committed):
  - health ok;
  - admin login with a wrong password gives 401, the correct one 200;
  - `/api/me` before onboarding gives 403;
  - onboarding returns 201 with the synced seed counts, and a duplicate gives 409;
  - `/api/me` works for instructor, student, and director;
  - admin token on `/api/me` 401, SIS token on admin routes 401, no token 401;
  - branding `logo_url` resolves to the SIS SVG (200 image/svg+xml);
  - section scoping per role;
  - director sync returns 200 with all zeros, and an instructor gets 403;
  - **direct Postgres reads confirmed the synced rows** (schedules, rooms, instructors,
    enrollments) and the bcrypt hash.
- **Periodic sync:** after a server restart, the lifespan task synced the tenant automatically
  (`last_sync_attempt_at` advanced, status ok). The logs show only §3.5 reads.
- **SIS outage, with the real SIS stopped:**
  - health reports degraded;
  - `/api/me` still returns 200 (cached key, local profile) and `/api/branding` 200 (cached);
  - director sync gives **502 `sis_unavailable`**, recorded on the tenant, with synced data and
    `last_synced_at` kept.
  - The SIS was then restarted and a sync restored `status=ok`.
- **Fresh-database migration** on a throwaway `pgvector/pgvector:pg17` container, later
  confirmed removed: `upgrade head` created 23 tables plus `alembic_version` and the `vector`
  extension; `alembic check` is clean; `downgrade base` left only `alembic_version`; a second
  `upgrade head` succeeded.
- **Cleanup:** the Mrsad API and SIS API processes started for verification were stopped, and
  ports 4000 and 8000 are free. The two long-running database containers (started in Phase 1)
  are still up.

## Checks performed (Phase 4)
- **`pytest`: 80 passed** (65 from Phase 3 plus 15 new), with the live SIS tests running rather
  than skipped. (With the SIS stopped the same command reports 75 passed, 5 skipped: the live
  tests skip themselves rather than pretending to pass.) The 15 scheduling tests use a **frozen clock** — every one passes an explicit
  `now` — and cover:
  - a class that spans the moment is in progress; one that has ended is gone from today; one
    later today is still listed as upcoming;
  - sections of the same course, at the same time, with the same instructor come back as **one**
    session carrying both sections and both rooms, while a different instructor keeps them
    separate;
  - the tenant timezone decides the day: the same UTC instant is a different local day, and the
    same local time in two tenants resolves differently;
  - a schedule outside the semester's date range contributes nothing;
  - role scoping: an instructor sees only their sections, a student only the sections they are
    enrolled in, a director the whole university;
  - ad-hoc sessions appear alongside scheduled ones and are auto-detected the same way;
  - current-session detection returns nothing when no session covers `now`, and reports the
    overlap count when two do;
  - a dropped student's session disappears.
- **Mutation checks on `scheduling_service.py`** (source restored afterwards, then 15/15 passing
  again):
  - keeping finished sessions on the dashboard → **1 test failed**;
  - reading schedules in the server's timezone instead of the tenant's → **6 tests failed**.
- **API-level checks** in `tests/test_scheduling.py` against the real `mrsad_test` database:
  a student is refused on `/api/attendance/current`; an ad-hoc session in the past is refused
  with `date_in_past`; a section with no instructor gives `section_has_no_instructor`; an
  end time at or before the start is a 422; a section the caller cannot see is a 404.
- **`ruff check`**, **`ruff format --check`**, and **`mypy --strict`** (45 files) are all
  clean.
- **Mrsad frontend: `npm test` (Vitest + RTL): 25 tests passed**, plus `npm run lint` and
  `npm run build`. They cover:
  - the home page offers **exactly** the two logins, and "Login with SIS" leaves with both
    `redirect_uri` and `state`;
  - a callback whose `state` does not match is refused and **no session is stored**; a replayed
    callback is refused; the fragment is stripped from the URL;
  - the shell renders exactly the five nav items, the logo fetched from `/api/branding` (asserted
    against the branding response, never a literal URL), and the footer;
  - a 401 from the API signs the user out and clears `sessionStorage`;
  - the dashboard greets the user and renders a session card with its time, sections, rooms and
    status — and on an empty day renders **no** "Today" region, **no** card, and no
    "nothing scheduled" text;
  - Attendance shows the detected session with the Phase 6 notice, says so plainly when nothing
    is running, tells students attendance is automatic, and creates and removes extra sessions;
  - Proctoring and Reports name the phase that will build them;
  - the admin console has no university navigation, onboards a university with the admin token,
    and an admin session cannot reach the university app.
- **SIS frontend** re-checked after the shared work: 39 tests, lint, and build all still pass.
- **Cross-system Playwright run (the Phase 4 exit criterion)** —
  `e2e/login-and-dashboard.spec.js`, against the **real** SIS API and UI, the **real** Mrsad API
  and UI, and a **disposable** `mrsad-e2e-db` container (the dev database was never written to;
  the SIS was only read):
  `ok 1 … onboards a university, signs in through the SIS, and shows today on the dashboard (7.7s)`.
  In one run it: onboarded the university as Platform Admin and saw the SIS-supplied name appear;
  signed in through the **SIS's own hosted login page**; landed on the Mrsad dashboard with the
  right greeting; confirmed **no token anywhere in the URL**; checked the logo element against the
  SIS's `logo_url` **and fetched that URL (200)**; checked the five nav items and the footer;
  created an extra session covering "now"; saw it auto-detected on Attendance as *In progress*
  with no course picker, and listed on the dashboard; saw Proctoring say it is not built; and
  signed out back to the home page. The test reads the university name, logo and instructor name
  from the SIS at runtime, so renaming the university in the SIS cannot break it — which is how
  the rename to "University Of Balamand" was caught and fixed rather than papered over.
- **Manual pass with screenshots** at 1280×800 and at 400 px: the dashboard matches the reference
  image's language (greeting, uppercase TODAY label, card with a green *In progress* pill, the
  university logo from the SIS), the Attendance page shows the detected session above an honest
  "Phase 6" notice, the admin console is visibly a different product surface, and dark mode and
  the narrow layout both hold up.
- **Cleanup:** the SIS API and UI, the Mrsad API and UI, and the Playwright runner were all
  stopped; ports 4000, 5173, 5174, 8000, 8100, 55433 and 55434 are free; the disposable
  `mrsad-e2e-db` container and its scratch env file were removed. Only the two long-running
  development databases (`mock-sis-db`, `mrsad-db`) are still up.

## Checks performed (Phase 5)
- **`pytest`: 138 passed, 5 skipped** (80 from Phase 4 plus 58 new; the 5 skips are the live-SIS
  tests, which skip themselves when the SIS is not running). With the SIS up the live tests run
  too.
- **Model tests** (`tests/test_ml_models.py`, marker `model`) load the **real checkpoint**: 11
  passed. The skip path was checked too, by pointing `FACE_CHECKPOINT_PATH` at a file that does
  not exist: all 11 report `SKIPPED ... face checkpoint not found at <path> - it is gitignored,
  so copy it into marsad/ML/`. They never pass silently. They cover:
  - the strict load succeeds, dropping **exactly 2** keys (`logits.weight`, `logits.bias`);
  - `model_version` equals the file's SHA-256 and is 64 characters, so it fits the column;
  - embeddings are 512-d and unit-norm, deterministic across calls, and different for different
    inputs (a constant-output model would pass the first two);
  - **a checkpoint with a layer removed, or with one extra key, is fatal** — this is the
    `strict=False` hazard, tested by actually constructing both broken files;
  - a file that is not a state_dict, and a missing file, each fail with a message naming the
    cause;
  - the normalisation is `(x/255 − 0.5) / 0.5`, asserted against the model called directly.
- **Matcher tests** (pure logic, no model, no database): a clear strong match is accepted; a lone
  candidate needs no margin; a middling score becomes a suggestion; a weak score names nobody;
  **two students scoring 0.81 and 0.79 go to review even though both clear accept**; the margin
  is measured from the runner-up; incoherent thresholds are refused at construction.
- **pgvector search tests** against the real `mrsad_test` database with real vectors: the right
  student ranks first; a student scores their **best** photo, not their worst; another
  university's students are never candidates; embeddings from a different `model_version` are
  excluded; inactive students are not recognised; the roster filter works and an empty roster
  matches nobody; deleting a student cascades away their biometric data.
- **Enrollment API tests** (real database, stub inference so the awkward cases can be produced
  on demand): the happy path stores 3 vectors with the model version; re-enrolling **replaces**
  rather than appends; a photo with no face and a photo with two faces are each refused naming
  the photo index; **a batch mixing two people is refused entirely and stores nothing**; an
  unreadable file, a non-image upload and an oversized file are refused, the non-image before
  any inference runs; only a director can enroll (instructor and student get 403, a Platform
  Admin token 401); a student from another university is 404; a missing checkpoint gives **503
  `model_unavailable`** and health says `unavailable`; deletion works and a second delete is
  404; verification identifies the right student, reports when a capture matches somebody else,
  ignores other-model embeddings, and needs exactly one face.
- **Mutation checks** — each safety rule was deliberately broken and a test had to catch it.
  All five were caught, and every file was restored (5 of 5):
  - batch agreement measured as the **best** pair instead of the weakest -> 1 failure;
  - the `model_version` filter dropped from the pgvector search -> 1 failure;
  - the runner-up margin ignored, so lookalikes would be marked automatically -> 1 failure;
  - the checkpoint loaded with **`strict=False`** (the R2 hazard itself) -> 1 failure;
  - enrollment's exactly-one-face rule removed -> 1 failure.
- **`ruff check`**, **`ruff format --check`** and **`mypy --strict`** (50 files) are clean.
- **Mrsad frontend: 39 tests passed** (25 from Phase 4 plus 14 new), lint clean, `vite build` OK.
  The new tests cover: the menu link appears for a director and not an instructor; a
  non-director is told the page is not theirs; the page states that photos are not kept; who is
  already enrolled; **the upload really is multipart and the browser sets its own boundary**;
  fewer than three photos cannot be submitted; a server refusal is shown per photo counting from
  one; a 503 is reported as the model not being loaded rather than as bad photos; embeddings
  from an older model are flagged for re-enrollment; **a checkpoint change raises a banner
  naming how many students must be re-enrolled, and no banner appears when none are stale**;
  switching student discards captures; and a camera that cannot start explains why.
- **Aligned LFW evaluation** (`ML/evaluation/evaluate_lfw_aligned.py`), 6 000 pairs, 10-fold, on
  CPU at ~7.2 images/s including detection (~28 min): fine-tuned **92.18% ± 0.86%**, stock
  VGGFace2 **96.93% ± 0.62%**; full table in docs/ML_EVALUATION.md. MTCNN found a face in
  **99.975%** of the 12 000 images (3 centre-crop fallbacks, counted and reported). A margin
  scan over 0/14/20/32 kept `MTCNN_MARGIN=20`. The thresholds are the **measured** FAR = 0.1%
  and FAR = 1% operating points, not estimates: `MATCH_ACCEPT=0.55`, `MATCH_REVIEW=0.43` for
  the fine-tuned checkpoint (0.47 / 0.39 for stock). Every pair's similarity is saved in
  `ml_evaluation_results.json`, so a different operating point can be derived later without
  another half hour of CPU.
- **End-to-end against the real API and the real model** (the Phase 5 exit criterion), on a
  **disposable** pgvector container with the real SIS running read-only:
  - the API loaded the fine-tuned checkpoint through the process pool at startup:
    `face_recognition: "ready"`, version `912737ac…`;
  - a student was enrolled from **three real photographs** of one person (batch agreement
    0.611), and a second student from three of another person;
  - one of those photos was **refused for containing a second face** — a real background person
    in the LFW shot, caught by the rule rather than by a fixture;
  - **a fourth, unseen photograph of the first person was accepted and matched to the right
    student: similarity 0.799, runner-up 0.111**;
  - a photograph of the *other* person was matched to that other student (0.815) and explicitly
    **not** to the expected one — the verification endpoint reporting a mismatch instead of
    rubber-stamping it;
  - a batch mixing the two people was refused with `inconsistent_photos`;
  - the database held 6 rows of 512 dimensions, each tagged with the checkpoint hash, and
    **no image file was written anywhere and no image data appeared in the logs**.
- **After the D-ML-7 switch, the affected checks were re-run against stock VGGFace2** on a fresh
  disposable stack, with **no** `FACE_CHECKPOINT_PATH` set at all — stock loaded from torch's
  cache by itself (`face_recognition: "ready"`, version `281cebca...`):
  - model tests: 14 passed, now covering both checkpoints. The stock ones skip with a reason if
    the weights are not cached, and one test asserts the two models give **different**
    `model_version`s and disagree on the same input — the reason re-enrollment is mandatory.
  - the live enrollment/matching run passed again, and measurably better than the fine-tuned
    one: an unseen photo of an enrolled person scored **0.922** (was 0.799) against a runner-up
    of **0.051** (was 0.111); enrollment batch agreement **0.798 / 0.801** (was 0.611 / 0.618);
    a photo of the other enrolled person was again attributed to that other student, not the
    expected one; a mixed batch was refused.
  - `ENROLL_CONSISTENCY` was re-measured from those numbers and raised to **0.60**; carrying
    over the fine-tuned 0.55 would have been exactly the not-transferable mistake the
    evaluation warns about.
  - the stale-embedding path was exercised live (see the D-ML-7 section above).
- **Cleanup:** the SIS and Mrsad processes started for the checks were stopped, ports 4000/8000
  are free, and the disposable `mrsad-p5-db` and `mrsad-p5b-db` containers were removed. Only
  the two long-running development databases remain.

## Checks performed (Phase 6)
- **`pytest`: 203 passed** (138 after the Phase 5 checkpoint plus 65 new), with the live-SIS
  tests running rather than skipped.
- **K-of-T confirmation** (`tests/test_attendance_logic.py`, 17 tests, frozen clock, no model
  and no database): one good frame marks nobody; three inside the window do; three spread across
  a lecture never add up; the window **slides** rather than resetting; the stored confidence is
  the best sighting, not the last; a borderline score is only ever a suggestion however many
  times it is seen; two students 0.02 apart never accumulate; a student a human marked stops
  being counted, and one whose mark a human removed is counted again **from zero**; two students
  are counted independently; nonsense settings are refused at construction.
- **Attendance API** (23 tests, real database, stub model so the awkward cases are producible):
  starting uses the detected session and returns the combined two-section session; starting
  twice returns the same one; a session that is not current is refused; a student cannot start
  one; another instructor's session is a 404 while a director sees it; three frames mark a
  student and one does not; a **stranger** and a **student not on this roster** are never marked
  (asserted via `unmatched`, so the roster filter itself is what is being tested); marks land
  under the student's **own** section in a combined session; a marked student is not marked
  again; an instructor can mark someone the camera missed; **every override is logged with what
  it replaced**; an override clears the model's confidence; a student overridden to absent is
  not re-marked by the next frame; confirming leaves the mark attributed to the AI; ending
  decides nothing; **Finalize writes exactly the absences**, attributed to the instructor with
  no confidence; finalizing twice is refused; a finalized session cannot be overridden here; a
  student who dropped leaves the roster.
- **WebSockets and hub** (20 tests): a subscriber receives only its own sections' events and
  never another university's; a subscriber that stops reading has events **dropped, not
  buffered**; both sockets authenticate on the **first message** and refuse a bad token, a
  wrong first message, a student, and a Platform Admin token; the camera socket refuses another
  instructor's session and an unknown one; a frame is acknowledged (back-pressure); an oversized
  frame is refused **without closing the socket**.
- **Ticker** (within the same file): ends a session whose time has passed and leaves one still
  running; **never applies the transition twice**; **never finalizes anything**; an ended
  session still appears in the finalize queue; ending closes the in-memory session so frames
  stop counting.
- **Mutation checks** — eight Phase 6 safety rules broken deliberately, all caught, every file
  restored (8 of 8). The first run caught only six, and the two that escaped were real gaps in
  the tests, now closed:
  - marking on the first accept (ignoring K-of-T) -> caught;
  - letting a borderline "review" score count toward K -> caught;
  - searching every student instead of this session's roster -> **initially not caught**, because
    a second guard (the roster section lookup) masked it; the test now asserts on `unmatched`;
  - letting the camera mark a student who already has a record -> caught;
  - dropping the override audit log -> caught;
  - having the ticker finalize as well as end -> caught;
  - keeping the model's confidence on an overridden mark -> **initially not caught**; the
    override test now asserts the confidence is cleared and the old value survives in the log;
  - delivering events to every subscriber regardless of section -> caught.
- **`ruff check`**, **`ruff format --check`** and **`mypy --strict`** (59 files) are clean.
- **Mrsad frontend: 52 tests passed** (39 after Phase 5 plus 13 new), lint clean, `vite build`
  OK. The new tests cover: opening the detected session without choosing a course; an AI mark
  shown as "AI · unreviewed" while the unseen students are **not** called absent; the page
  saying what Finalize will do before it is clicked; suggestions offered as a decision with
  "nothing is recorded until you decide"; the decision reaching the API; marking someone the
  camera missed; taking back a mark; confirming without claiming a human saw it; a human's mark
  shown as theirs with no confidence; finalizing; the statement that frames are not stored; an
  ended session shown as "not finalized" rather than done; and the waiting-to-be-finalized list.
- **The Phase 6 exit criterion — the real model on a synthetic camera** (`PW_CHANNEL=msedge`,
  a disposable `mrsad-p6-db`, the real SIS read-only):
  - `e2e/make_y4m.py` built a 12-second 640x480 Y4M from **real LFW photographs**, which
    Chromium used in place of a webcam (`--use-file-for-fake-video-capture`). Everything
    downstream is real: getUserMedia, `/ws/camera`, MTCNN, the embedder, pgvector, K-of-T,
    Finalize.
  - Enrollment used the **first three** photographs and the video the **later** ones, so the
    model was never matching a face against itself.
  - Result: `ok 1 … recognises an enrolled student and Finalize writes the absences (8.3s)` —
    **recognised after 2.0 s of camera**, shown as "AI · unreviewed", confirmed by the
    instructor, then **finalized: 1 present, 4 absent**, with every absence attributed to
    `instructor:…` and carrying no confidence.
  - A first version of this test passed for the wrong reason: the student's name also appears in
    "Not seen yet", so an unscoped row locator matched before anything was recognised. The
    tables are now labelled and the locator is scoped to **Present**.
- **CPU throughput** (640x480 JPEG, one face per frame, stock VGGFace2, this laptop):
  **7.1 frames/s** (141 ms/frame) at 4 torch threads, **6.1 frames/s** (164 ms) at 2. The page
  requests a frame every 400 ms (2.5 fps), so a single camera has roughly 3x headroom; detection
  dominates the cost.
- **Cleanup:** the SIS API and UI, the Mrsad API and UI, and the Playwright runner were stopped;
  ports 4000, 5173, 5174, 8000 and 55437 are free; the disposable `mrsad-p6-db` container, the
  generated `.y4m` and the Playwright output were removed. Only the two long-running development
  databases remain.

## Checks performed (Phase 7)
- **`pytest`: 250 passed** (203 after Phase 6 plus 47 new), with the live-SIS tests running.
- **The state machine** (16 tests, real database, real finalized sessions): the count comes from
  **finalized** sessions only and is never stored (a corrected record changes it); the warning
  fires at the threshold to both recipients on both channels; it **never fires twice**; a
  threshold *lowered* mid-semester still warns a student already past it; the exact spec wording
  for both the student's and the instructor's copy; **the instructor hears about every student,
  not just the first**; the prompt fires at the drop threshold; the prompt is never emailed; only
  one prompt is open at a time; after a "No" it returns exactly `re_ask_interval` absences later;
  a dropped student stops being tracked; and `should_warn`/`should_prompt` are checked directly
  as predicates as well as through the flow.
- **The spec's worked example** is a test of its own: warning 3 / drop 6 / re-ask 1 → warned on
  absence 3, prompted on 6, "No", prompted again on 7, and **no second warning**.
- **Notifications** (14 tests): an unconfigured channel names every missing setting and raises
  rather than skipping; a partly configured channel is not "configured"; a recipient with no
  address is a **failure, not a skip**; a non-E.164 number is refused before Twilio is called;
  one `pending` row per channel is written with the address as it was; the same notice is never
  queued twice while a **different occurrence still is**; an unconfigured channel records
  `failed` with the reason and **no `sent_at`**; a successful send records `sent` with a
  timestamp and calls `aiosmtplib` with the right host and port; a refused send records the
  provider's own words; one channel failing does not stop the other.
- **The API** (17 tests): defaults reported when a course is unconfigured; the director sets the
  thresholds and an **instructor cannot**; a drop threshold below the warning is refused;
  prompts are scoped to what the caller teaches and hidden from students; **Yes drops in the SIS
  first and then in Mrsad**, with the audit row recording the ordering; **when the SIS refuses,
  the enrollment, the automation state and the audit log are all untouched** and the prompt
  records the failure; a failed drop can be retried once the SIS is back; a decided prompt
  cannot be answered again and a second answer never reaches the SIS; "No" keeps the student,
  records `count_at_last_no` and queues a reminder; the log shows failures; and **finalizing a
  session really does run the whole state machine**.
- **Mutation checks** — nine safety rules broken deliberately, all caught, every file restored
  (9 of 9). The first run caught eight; the escape was a real test gap:
  - sending the warning every time, ignoring that it already went out -> caught;
  - counting absences from sessions that were never finalized -> caught;
  - raising a second prompt while one is open -> caught;
  - **prompting a student who has already been dropped -> initially NOT caught**, because an
    early return in `run_for_absence` masked the same check inside `should_prompt`; the
    predicate is now tested directly;
  - ignoring the re-ask interval after a No -> caught;
  - **marking the student dropped locally even when the SIS refused -> caught**;
  - forgetting `count_at_last_no` -> caught;
  - recording a notification as sent when delivery failed -> caught;
  - dropping the channel from the dedupe key -> caught.
- **`ruff check`**, **`ruff format --check`** and **`mypy --strict`** (67 files) are clean.
- **Mrsad frontend: 64 tests passed** (52 after Phase 6 plus 12 new), lint clean, `vite build`
  OK: the thresholds page is director-only and lists each course once; it states what each
  number will do; it saves what was typed; drop prompts render **nothing** when there is nothing
  to decide, carry the spec's question with both answers on the dashboard, send the decision,
  show an SIS refusal with "nothing was changed in Mrsad" and stay answerable, and are hidden
  from students; the notifications page warns when a channel cannot send and shows failures with
  their reason, never as sent.
- **End to end against real services** — the real SIS, the real API, and **a real SMTP server**
  (Mailpit), on a disposable `mrsad-p7-db`. Walked the spec's §4.6 sequence with thresholds
  2 / 3 / 1 on a five-student section:
  - the director set the thresholds; an instructor was refused (403);
  - absence 1: no notice, no prompt;
  - absence 2: **20 attempts queued** (5 students × student+instructor × 2 channels). All **10
    emails `sent`** and **really arrived** — read back out of Mailpit — with the spec's student
    wording *and* instructor wording. All 10 WhatsApp attempts `failed`, each naming
    `TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_WHATSAPP_FROM not set`;
  - absence 3: a prompt per student, carrying "…Drop this student from the course?", and **no
    notification of any kind for the prompt itself**;
  - **"No"**: the student stayed on the SIS roster, a reminder went **to the student only**
    (email `sent`, WhatsApp `failed`), and at the next absence the question returned **for that
    student at count 4** while the four unanswered prompts stayed at 3;
  - **"Yes" with the SIS stopped**: 502 `sis_drop_failed` saying "nothing was changed in
    Mrsad"; verified directly in the database that the enrollment was still `enrolled`, no
    `dropped_at`, and **zero `drop_enrollment` audit rows**; the prompt became `sis_failed` with
    the reason and stayed answerable;
  - **"Yes" after restarting the SIS**: accepted; the **SIS roster went 5 → 4** with the
    enrollment recorded as `dropped` (not deleted); Mrsad then marked it dropped with
    `dropped_at` set; the audit row recorded `order = sis_first_then_mrsad` and the reason;
  - the dropped student **stopped being tracked**: the next finalized session marked 4 absent of
    4, not 5.
- **A bug the live run found and fixed:** the warning letter's dedupe scope was keyed on
  course + semester, so the **instructor** only ever heard about the first student to reach the
  threshold — the other four were silently swallowed. The scope now includes the student, and a
  regression test covers it. This is exactly the failure that unit tests with one student could
  not have shown.
- **Cleanup:** the SIS and Mrsad processes were stopped; ports 4000, 8000, 1025, 8025 and 55438
  are free; the disposable `mrsad-p7-db` and the `mrsad-mailpit` container were removed. Only
  the two long-running development databases remain.

## Checks performed (Phase 8)
- **324 backend tests pass**, 80 frontend tests pass. `ruff check`, `ruff format --check`,
  `mypy --strict` and `vite build` are all clean.
- **Room-camera throughput measured**, which was the phase's stated exit criterion rather than
  an assumption carried over from Phase 6. `evaluation/measure_proctoring_throughput.py` builds
  1280×720 hall frames from real LFW photographs and times both halves of an exam; the numbers
  are at the top of this file and in `docs/proctoring_throughput.json`. The headline: **16 seats
  runs at 0.90 fps in pre-attendance against Phase 6's 7.1 fps for a single face.** The
  instruction to measure rather than assume was warranted.
- **YOLO is stock.** `yolo11n.pt` pretrained on COCO, classes person=0 and cell phone=67.
  Nothing was trained, fine-tuned or adapted, and no notebook was needed (D-ML-4).
- **End to end against real running services** — the real SIS on :4000, the Mrsad API on :8000
  against a disposable pgvector container, a real Mailpit SMTP server, and **the real MTCNN,
  VGGFace2 and YOLO models** on frames built from real photographs. On a freshly migrated,
  freshly onboarded database, every one of the following was observed:
  - migrations applied cleanly from empty, and the tenant sync brought in 8 students, 3 courses,
    4 sections and 15 enrollments;
  - an exam started over CSIS222-A with its whole roster `pending` and nobody absent;
  - one student enrolled from three real photographs, then **recognised from a fourth photograph
    that was not used for enrolment**, through the real pipeline over `/ws/camera`;
  - the recognition recorded as an **arrival**, still `pending` — the register is not settled by
    a camera;
  - **the background ticker** closed the grace window: 1 present, 3 absent;
  - **12 exam-absence attempts** (3 absent × student+instructor × 2 channels). All 6 emails
    `sent` and **really arrived at the SMTP server**, carrying the spec's student wording *and*
    instructor wording; all 6 WhatsApp attempts `failed`, each naming
    `TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_WHATSAPP_FROM not set`. The student who was
    present was notified about nothing;
  - **the §4.6 machine ran off the exam absence**: 12 warning-letter attempts, every one
    delivered (not left `pending`), with 6 warning letters really arriving by email;
  - **a real proctoring event** produced by the real pipeline during monitoring
    (`multiple_persons`), arriving `unreviewed`, **confirmed by the instructor** with the
    reviewer recorded — and **refused (403) to a student**;
  - **camera pairing**: a code issued, redeemed by an unauthenticated client, streaming frames
    with only that code, and told nothing but the exam id, its label, the status and the end
    time. A made-up code was refused (401);
  - ending the exam stopped it accepting frames and **invalidated its pairing codes** (409).
- **A real bug the live run found and fixed.** The §4.6 warning letters triggered by an exam
  absence were written to `notifications_log` as `pending` and **never delivered** — the log
  said a letter was owed and nothing would ever send it. `exam_absences.handle_absences` was
  returning the automation's queued notifications in a separate field that all three callers
  (the ticker, close-grace and end) ignored, while `attendance.py` flattened the equivalent
  field and delivered it. The existing test asserted only that warning *rows existed*, which is
  why it passed throughout. Fixed in one place so all three callers benefit, and the test now
  asserts delivery. The same gap meant a **drop prompt** raised by an exam absence never
  published its live alert, which is now shared through `drop_decisions.publish_prompt`.
- **Mutation checks.** Ten deliberate breakages, each reverted immediately:
  - *caught:* warning letters queued but never delivered; a drop prompt with no live alert;
    the persistence threshold ignored (fires on first sighting); the cooldown removed;
    `people_in` ignoring the seat zone; `zones_touching` returning every seat; `zone_for`
    ignoring overlap; expired camera codes still pairing; the reviewer not recorded; faces
    embedded during monitoring.
  - *three escaped at first* and are now covered: the seat-zone scoping had **no test that
    bit** — `people_in` was untested entirely, and the phone-between-two-seats test anchored
    only the two seats it expected, so "return every seat" passed it. Camera-code **expiry** was
    untested, which matters because that code is a credential handed to a device nobody is
    signed in on. And the exam camera socket had **no unit test at all** — the stub inference
    pool could not answer `detect_scene`, so no API test could reach `_stream_exam`. The stub
    now speaks room frames, and four tests cover binding, recognition, the no-embedding rule and
    an event reaching review.
- **A non-Phase-8 fix:** the frontend unit tests were opening **real WebSockets** to
  `localhost:8000`, so they silently connected to whatever dev server happened to be running
  (and emitted 11 unhandled errors doing it). `src/test/setup.js` now stubs `WebSocket`, and the
  suite is off the network.
- **Cleanup:** the SIS and Mrsad processes were stopped; ports 4000, 8000, 1025, 8025 and 55439
  are free; the disposable `mrsad-p8-db` and the `mrsad-mailpit` containers were removed. Only
  the two long-running development databases remain.


## Checks performed (Phase 9)
- **356 backend tests pass**, 92 frontend tests pass. `ruff check`, `ruff format --check`,
  `mypy --strict` and `vite build` are all clean.
- **No schema change.** `alembic check` reports no drift: §4.7's reports are queries over tables
  that already existed, and no new dependency was added.
- **Nothing in the offline tests is a hand-written fixture.** `tests/test_api_reports.py` drives
  the real Phase 6, 7 and 8 endpoints — start a session, override a record, Finalize; start an
  exam, recognise somebody, let the ticker close the grace window — and then pulls the report
  over what those produced. A report that agreed with a fixture but disagreed with the platform
  would be worse than no report.
- **End to end against real running services** — the real SIS on :4000, the Mrsad API on :8000
  against a disposable pgvector container migrated from empty, a real Mailpit SMTP server, and
  **the real MTCNN, VGGFace2 and YOLO models**. Every report below was pulled over records a
  real session and a real exam had just written:
  - a real attendance session: started, one student marked present by hand, **Finalized** — 1
    present, 2 absent;
  - a real exam: one student enrolled from three photographs and then **recognised from a
    fourth** over `/ws/camera`, the ticker closing the grace window — 1 present, 2 absent;
  - the **post-exam report's** present and absent lists matched the exam's own counts exactly,
    the recognised student appeared with their detected timestamp, and the report was not marked
    provisional once the exam had ended;
  - the **daily digest** listed exactly the students Finalize had marked absent, excluded the one
    marked present, counted the finalized session, and showed every absence attributed to
    `instructor:…` — never to the AI;
  - the **semester summary** listed only students with an absence (2 of 3) and every attendance
    rate matched its own counts;
  - the **history dashboard** showed Semester → Course, listed the exam and the session that had
    just run, and its per-exam counts agreed with the exam's own;
  - a **student's own record** showed the session they attended marked present, named no other
    student, and was refused (403) the semester summary, the post-exam report and the daily
    digest;
  - an instructor was refused (404) a report for CSIS290, which they do not teach, while the
    director could see all three courses;
  - reading every report changed nothing: the notification log stayed at 8 rows and Mailpit at 4
    messages.
- **Two claims the first live run could only pass vacuously were re-run until they bit.** With
  nobody over the warning threshold and no proctoring event, "the count matches the letters"
  and "every event reaches the report" were both `0 == 0`. So:
  - the threshold was lowered to 1 and a real exam run: **3 warning letters really went out**,
    and the semester summary listed **exactly** those 3 students, each at or over the threshold,
    each rate consistent — and the student's own view showed the **same** absence count and rate
    the instructor saw;
  - the room camera was held on **one continuous socket across the grace window closing**, the
    way a real camera is plugged in once, and the real pipeline raised a real
    **`multiple_persons`** event. It reached the report's flagged list with the student named and
    all four details §4.7 A asks for, and **confirming it changed what the report said** —
    which is the point of the report being a query rather than a stored document.
- **Mutation checks.** Twelve deliberate breakages, each reverted immediately:
  - *caught:* a second implementation of the absence count; listing students with a clean record;
    not counting unfinalized sessions; ignoring section scope in every report; a student's record
    not scoped to them; drafts shown to the student; a draft absence leaking into the digest;
    unattributed events dropped; a running exam not marked provisional; pending exams counted in
    the attendance rate; another course's exam appearing in this course's history.
  - *five escaped at first*, and all five were **vacuous tests** rather than missing code — the
    most useful thing this phase found. `test_a_students_record_contains_nobody_else` could never
    fail because the payload contains no student id at all; the draft-session tests had no
    attendance row to leak because nothing had been marked; nothing covered `provisional`, a
    `pending` exam in the rate denominator, or another course's exam in the history. Each is now
    a test that distinguishes: ST1 is the only student marked present, so their record differs
    from everybody else's; the instructor marks somebody absent *before* finalizing, so the row
    really exists; and the rest assert the case they name.
- **A real behaviour the mutation checks surfaced:** an instructor can mark a student absent
  while a session is still open and then change their mind, so a draft session genuinely can
  hold an `absent` row. The digest's `status == FINALIZED` filter is therefore load-bearing, not
  defensive, and is now covered by a test that creates exactly that row.
- **Cleanup:** the SIS and Mrsad processes were stopped; ports 4000, 8000, 1025, 8025 and 55440
  are free; the disposable `mrsad-p9-db` and `mrsad-mailpit` containers were removed. Only the
  two long-running development databases remain.

## Checks performed (Phase 10)
- **Every suite is green.**
  - Mrsad backend: **393 passed**, plus the 5 live-SIS tests, which skip without a SIS and
    **passed** against a freshly seeded one. `ruff check`, `ruff format --check` and
    `mypy --strict` are clean.
  - Mrsad frontend: **120 passed**, ESLint and `vite build` clean.
  - SIS backend: **54 passed**, ESLint clean.
  - SIS frontend: **39 passed**, ESLint and `vite build` clean.
  - End to end: **18 Mrsad + 6 SIS Playwright tests passed**, twice, each time on freshly
    migrated databases.
- **An isolated stack on the standard ports.** Throwaway `postgres:17` and
  `pgvector/pgvector:pg17` containers held the data, and the dev databases (`mock-sis-db`,
  `mrsad-db`) were never touched. Both APIs ran from source against those containers, overridden
  through `DATABASE_URL`. SMTP went to a throwaway Mailpit, and Twilio was deliberately left
  unset. **Both UIs were served as production builds by `nginx:1.29-alpine` with the new
  `deploy/nginx.conf` files**, so the suite also proved the deploy configs work with the real
  app. The real MTCNN, VGGFace2 and YOLO models ran throughout.
- **Fresh-database migrations:** `prisma migrate deploy` and `alembic upgrade head` both applied
  cleanly to empty databases, twice. `alembic check` reports no drift, and Phase 10 needed no
  migration.
- **The full chain**, in order:
  1. The admin onboarded the SIS university.
  2. The director set CS401's thresholds to 1 / 2 / 1.
  3. The director enrolled a student **by camera** from the identity's first three
     photographs, and "Capture and check" said Recognised.
  4. The instructor signed in through the SIS's hosted page and took attendance: **recognised
     after 2.0–2.5 s of camera** from photographs never enrolled. The mark read "AI ·
     unreviewed" until confirmed. Finalize wrote exactly the 3 absences, attributed to the
     instructor with no confidence.
  5. Warning letters arrived in Mailpit for all 3 and their instructor. The 6 WhatsApp attempts
     were recorded as failed with the reason.
  6. The exam: the student was recognised, a tablet paired with its code streamed and showed no
     names, and settling the register sent 3 exam-absence notices plus the instructor's copies.
  7. 3 drop decisions appeared, grouped under CS401. No sent a reminder, and **Yes removed the
     student from the SIS roster** (the SIS API confirms it) before Mrsad changed.
  8. The reports showed 2 absences each, "of 2", the day's absences and the exam's lists.
  9. Mailpit held only the three pushed kinds of message: no report and no drop decision.
  10. The student's own record showed their two absences and **named nobody else**.
- **The lazy sync, live:** a student created in the throwaway SIS got 200 from Mrsad's
  `/api/me` seconds later, with no manual sync. This closes a Phase 3 open item.
- **Logs audited** across both APIs and both nginx logs: 206 API requests, 3 camera sockets and
  2 drop decisions. They were searched for JWTs, `token=`, every password (seed, admin,
  database), the service key, the admin JWT secret, bcrypt hashes, and the seeded names, emails
  and student numbers.
  - The **first** audit found two WebSocket tracebacks, now fixed (D-RT-2).
  - The **second** found **zero hits, zero tracebacks and zero ERROR lines**. The only warnings
    were the intended "WhatsApp is DISABLED" ones.
- **Measured, before and after:**
  - An unrelated API request during four wrong pairing codes: **1,377 ms → 30 ms**.
  - A concurrent burst of 20 wrong admin passwords: **20 → 5 attempts** reached bcrypt.
  - Each fix's test was written first and watched failing.
- **The deploy configs, by themselves:**
  - Both pass `nginx -t`.
  - curl shows every header on the pages, on every SPA route (`/auth/callback`, `/admin`,
    `/camera`, `/login?…`), on a hashed asset and on a 404.
  - `index.html` is `no-cache`, assets are cached for a year, and a missing asset is a real 404
    rather than `index.html`.
- **Mutation checks.** Ten deliberate breakages, each restored byte-for-byte, **all caught**:
  - the SIS logging the raw error;
  - the SIS accepting any origin;
  - no API security headers;
  - the awaiting-review list including running exams;
  - the awaiting-review list ignoring section scope;
  - the admin login checking without counting;
  - a camera disconnect raising;
  - drop prompts ungrouped;
  - directors losing their Help topic;
  - students given the instructor's attendance walkthrough.
- **A flaky test, found by running the suite three times:** one frontend test failed about one
  run in three under parallel load. The fix is Testing Library's wait raised from 1 s to 3 s,
  after which there were three clean runs in a row.
- **`npm audit`** re-checked: both frontends clean. The SIS backend still has the 4 dev-only
  Prisma CLI advisories (R16), and there is still no fix short of a downgrade.
- **Cleanup:** both API processes were stopped (with their inference workers). The seven
  throwaway containers were removed: two databases, Mailpit, the two UI servers, and the two
  nginx containers from the config check. Ports 1025, 4000, 5173, 5174, 8000, 8025, 15433 and
  15434 are free, and only the two long-running dev databases remain.

## Checks performed (Reports workspace, 2026-10-06)
**What was built** (ARCHITECTURE.md §9.9):
- **Navigation.** Semester → Course → Section and a date range, kept in the URL, so a view can
  be bookmarked. The five tabs keep their own sort, page and search while you move between them.
- **Overview.** Seven tiles:
  - students;
  - sessions held;
  - attendance;
  - students at or above the warning threshold;
  - students at or above the drop threshold;
  - pending drop decisions;
  - exam flags awaiting review.

  The spec's semester summary (§4.7 C) and single-day digest (§4.7 B) follow, unchanged.
- **Attendance Matrix.** Students down and sessions across, with a sticky header and name
  column. Each cell has a symbol as well as a colour (✓ present, ✗ absent, ✎ overridden, · not
  yet seen in a draft). On hover or focus it shows when the record was made, the confidence,
  who marked it and the review status. Draft sessions are hatched and badged, and count for
  nothing. The trailing columns are the official totals and the threshold status.
- **Students.** Every student in scope, with every requested column. Clicking a name opens their
  whole record:
  - the timeline of every session;
  - the warning, the drop prompts and decisions;
  - every notice with its channel and real status;
  - each exam with its flags;
  - every manual change.
- **Exams.** The post-exam report is one table, read by default as the spec's three lists. An
  "All students" view adds group filters and expandable per-student events. Flags are "flagged
  for review", with their review status.
- **Sessions.** One row per session; opening one shows its full per-student register.
- **Exports.** CSV and Excel for every table. An export is the same filtered and sorted view
  with only the visible columns, produced by the same service functions, so the server applies
  the same access checks. Text that a spreadsheet would run as a formula is written as text.

**Tests:**
- **Backend: 422 passed, 5 skipped.**
  - The 393 tests that existed before are all still there, unchanged.
  - 29 are new, in `tests/test_reports_workspace.py`. They cover every endpoint, the RBAC cases
    (a student is refused everything; another instructor's course or section is 404; another
    university's course, session, exam or student is 404), and a frozen clock with a date at the
    timezone boundary (22:30 UTC belongs to the next day in Beirut).
  - They also check that the table's count equals `final_absence_count` for every student, that
    reading the whole workspace sends nothing, and that the queries a page makes **do not grow
    with the roster**: one section and the whole course cost the same.
  - ruff, `mypy --strict` and `alembic check` are clean. There is no migration.
- **Frontend: 155 passed.**
  - 120 existed before; 35 are new: unit tests for the URL filters, the table state and the
    matrix cells, plus workspace component tests.
  - Four existing Reports tests needed fixtures for the new endpoint and one click on the Exams
    tab. Every `expect` line is unchanged (21 before, 21 after, identical).
- **End to end on a fresh throwaway stack: 19 of 19 pass** (one new step), with the SIS 6 and
  live SIS 5.
  - The new step opens the matrix, where the AI's mark shows its confidence and Finalize's
    absence says "Marked by Instructor".
  - It drills into the student kept by the No decision: the timeline, "Kept (No)", and the email
    sent while WhatsApp failed.
  - It opens the exam register filtered to the absent, then downloads a CSV and reads it.
  - The existing reports step gained one click on the Exams tab.
- **Two real bugs were found by the browser and fixed, each now covered by a test.**
  - Leaving one matrix cell could hide the tooltip of another cell in focus.
  - The export's file name was invisible to the UI, because CORS hid `Content-Disposition`. It
    is now exposed.
- **Volume: 40 students × 30 sessions** (28 finalized, 2 drafts), 2 exams and 10 flags.
  - The data was synthetic, inserted into the throwaway database only.
  - Median server times: every endpoint answers in 33–133 ms (overview 75, matrix 91 for 25 rows
    and 121 for 40, students 61, one student 80, exports 68–133).
  - For every student, the official count equals the absent cells in finalized columns plus the
    exam absences.
  - The layout was checked at 1366 px and 820 px (tablet), light and dark.

## Checks performed (Evidence clips, 2026-10-07)
**What was built** (ARCHITECTURE.md §8.10, D-CLIP-1 … D-CLIP-12): a per-camera in-memory frame
buffer, a recorder that turns events into clip windows (onset − 5 s to clear + 5 s, capped at
45 s, overlapping events of one student sharing one recording), an encoder that writes H.264
through the bundled ffmpeg off the frame path, local storage behind a `ClipStorage` port, the
`proctoring_clips` and `proctoring_clip_access_log` tables, a metadata endpoint and an
authenticated Range-capable stream, "Flag incident", a scheduled retention purge, and the player
in the live review table, the exam report and the student drawer, with Confirm and Dismiss beside
the video.

**Tests:**
- **Backend: 517 passed, 5 skipped.** The 5 are the live-SIS tests, which skip without a SIS
  running. In one earlier run they ran against the developer's own SIS, where they only sign in
  and read; what they write goes to `mrsad_test`.
  - The 422 tests that existed before all pass, unchanged. 95 are new: the 89 below, plus 6 in
    `tests/test_schema_check.py` for the startup guard (a database behind the code is refused
    with the command to run; a migration the code does not know only warns).
  - `tests/test_clips_logic.py` (49), on a frozen clock:
    - the window, the cap, merging, and when a newcomer gets its own clip;
    - back-filling an earlier onset, constant-rate resampling, the marker;
    - the seat crop, and reading a JPEG's size without decoding it;
    - buffer eviction by age and by bytes;
    - the recorder's lifecycle: the cap, a camera leaving, the sweep, instructor flags;
    - the retention rules, and HTTP Range parsing.
  - `tests/test_clips_encoder.py` (12): the real ffmpeg, probed independently of the encoder, and
    the settings: a blank `CLIP_FFMPEG_PATH` means the bundled ffmpeg, not the current folder; a
    relative clip folder is anchored to the backend; a cap too short to hold the pre- and post-roll
    is refused.
    - H.264, `yuv420p`, size, constant rate, the frame count, duration within 0.25 s, faststart.
    - A seat crop, and frames of mixed sizes.
    - Garbage frames fail with a reason and leave no file. A missing ffmpeg, and one without
      libx264, are refused with the fix named.
  - `tests/test_api_clips.py` (27):
    - **Access:** a student is refused everything (403); an instructor outside the exam gets 404;
      in a shared hall the other section's instructor gets 403 while the flag stays visible;
      directors see all; another university is 404.
    - **The stream:** 200 whole; 206 for ranges, suffix included; 416 past the end; no-store.
    - **The access log:** one row per request, with its bytes; nothing for a 416 or a refusal.
    - **Reviews move retention** (7 or 90 days).
    - **The purge, on a frozen clock:** one second early nothing happens; at the time the file is
      gone and the row expired; a shared file is kept until no event needs it; a file that cannot
      be deleted is retried, never marked gone; the scheduled loop runs on the injected clock.
    - **A restart** leaves no clip "processing".
    - **"Flag incident":** a camera that is not streaming gets 409; a camera flag gets its clip
      (10 s, marker at 5 s); a seat flag is cropped; no seat zone gets 409; a student not in the
      exam gets 404; an ended exam gets 409.
    - **Failures:** an encoder failure leaves the event intact and reviewable, with the clip
      failed and the reason shown; no ffmpeg fails every clip with that reason.
    - **Never pushed:** a clip's whole life queues no notification, and no template mentions a
      clip.
  - `tests/test_clips_socket.py` (1): real JPEG frames through `/ws/camera`.
    - The seat is placed, a phone appears, and the event fires.
    - **The alert is published before the clip.** The cap ends the clip.
    - The file is H.264 `yuv420p` with faststart, cropped to the seat (320×620), with its marker
      at the pre-roll.
  - ruff, `ruff format`, `mypy --strict` (172 files) and `alembic check` are clean.
  - Migration `f4888564ca02` was applied, downgraded and re-applied on a throwaway
    `pgvector/pgvector:pg17`.
- **Ten deliberate breakages, each caught and reverted** (md5-verified):
  - another section's instructor watching;
  - a student reaching a clip;
  - playback not logged;
  - Range ignored;
  - a shared file deleted while still needed;
  - a review not moving retention;
  - the window starting at confirmation instead of onset;
  - the seat not cropped;
  - full-range colour (`yuvj420p`);
  - an ended exam accepting a flag.
- **Frontend: 183 passed.** 155 existed; 28 are new:
  - the clip states and the recording notice;
  - the ranged download, with the token in a header and never in the URL;
  - on the live page: every clip state in words, the player with its marker and the decision
    beside the video, an instructor's flag with no confidence, "Flag incident" on a camera and on
    a seat, and refusals;
  - in a report: the clip is fetched only when opened, and never fetched when withheld.

  ESLint and the build are clean.
- **Two existing frontend tests changed**, because what they pinned stopped being true:
  - Help's "No video or image is ever stored";
  - Proctoring's "Frames are analysed and discarded. No video or image is stored".

  Each now pins the new wording, with 3 assertions where there was 1. `tests/fake_inference.py`
  gained `room_jpeg` (a real JPEG room frame); every existing frame behaves as before.
- **End to end: Mrsad's full chain and security specs, 19 of 19**, on a throwaway stack with the
  SIS API on 4100, because a developer's own SIS held 4000.
  - 13 emails were sent; 13 WhatsApp attempts failed (no Twilio credentials).
  - The API log has no tracebacks or ERROR lines.
  - The SIS's own specs and the live-SIS tests were not run, because they default to port 4000.

**Live check.** A throwaway stack; the real MTCNN, VGGFace2 and stock YOLO11n; frames built from
real LFW photographs plus a CC0 photograph of a phone held in a hand (Wikimedia Commons). Stock
YOLO11n does not see a drawn phone (0.18–0.20, under the 0.25 threshold) or a COCO phone lying flat
(0.06), and sees this one at 0.86–0.88, inside the seat.
- **The setup:** a student enrolled from three photographs was recognised from a fourth, the
  register settled, and a phone appeared in the seat for about 5 s.
- **The live alert was not delayed.** It arrived 289 ms after the confirming frame was sent,
  before that frame's own ack (299 ms). The clip's "processing" notice followed 9 ms after the
  alert.
- **The clip matches pre-roll + action + post-roll.**
  - The condition held 5.27 s, so 5 + 5.27 + 5 = 15.27 s was expected; the clip is 15.4 s (the
    next 0.2 s frame at 5 fps), with its marker at 5.0 s.
  - It is a seat crop of 792×674: H.264, `yuv420p`, faststart, 77 frames.
  - It was ready while the camera was still streaming, 6.9 s before its last frame.
  - An unpaced run gave 16.0 s against 15.98 s expected.
- **It plays in real Chrome** (the production UI build behind nginx).
  - "Watch clip (0:15)" opens it: Chrome reports H.264 "probably", the video is 15.4 s and 792×674,
    and it plays (2.53 s in after 2.5 s).
  - "Jump to the flagged moment" lands on 5.0 s, and the marker sits at 32.5% of the timeline.
  - There is one Confirm, beside the video; confirming updated the row.
  - The stream request carried the token in its header only (`Range: bytes=0-2097151`, answered
    206).
- **A/B, clips on vs off** (same stack, same scenario):

  | | Before (ms) | Phone (ms) | After (ms) | Alert after the frame (ms) |
  |---|---|---|---|---|
  | Clips on, paced like the camera page | 320 | 322 | 320 | 289 |
  | Clips off, paced like the camera page | 327 | 309 | 317 | 358 |
  | Clips on, unpaced | 356 | 313 | 328 | 342 |
  | Clips off, unpaced | 344 | 367 | 329 | 502 |

  The first three columns are median frame round trips. Nothing differs beyond noise, including
  the "after" phase, where the clip was encoded.

**Encoding cost.** The raw numbers are in `docs/clip_encode_contention.json`; this CPU is an
i7-6820HQ (4 cores, 8 threads).
- **One clip:** a 17 s clip costs about 1 s of CPU as a seat crop and 2.2–2.6 s as a full frame
  (measured while inference ran beside it). At the 45 s cap and the 5 fps default it takes 0.95 s
  (seat) and 2.75 s (full frame) of wall time on an idle machine; at 10 fps, 1.6 s and 4.4 s.
- **Size:** the live ~16 s seat clip is 26 KB; 45 s at 5 fps is 49 KB as a seat crop and 136 KB
  full frame.
- **Beside the pipeline:** the Phase 8 monitoring step (MTCNN + YOLO on a 1280×720 hall, 4 torch
  threads) was timed with clips encoded back to back without pause, which is deliberately
  pessimistic — a real exam encodes once per flag.
  - It slowed by 7–17% (1, 9 and 16 seats) while an encode ran.
  - Two idle runs in the same session differed by 4–11%.
  - Today's idle baseline is 15–18% slower than the Phase 8 file with nothing changed (the machine
    varies), which is why the comparison is made within one session.
- **Steady state:** the frame path gains one deque append, and the live A/B above shows no
  difference.

**The dev stack, afterwards.**
- The first start failed: the dev database had not been migrated. Fixed by backing it up and
  applying `f4888564ca02`; the startup guard was added so this cannot recur as a traceback. It
  was proven against a throwaway database left one migration behind: one plain line, then exit.
- `start.sh` brought all four apps up, with health OK and face recognition ready.
- A read-only smoke test passed:
  - the instructor's dashboard, sections, exams, awaiting-review list and clip policy;
  - the director's history, and every past exam's flags with the new fields;
  - a student's own record, while the clip policy and the exams are refused (403).
- A real-browser pass, signed in through the real "Login with SIS", passed: the recording
  notice, an ended exam's flags, the report, and Help. The only console noise is a 404 for
  `/favicon.ico` on both UIs, which is pre-existing: neither ships one.
- A real exam then ran on the dev stack: a phone flag got a ready seat clip and was played.

**Cleanup.**
- Every throwaway container and process was removed; their ports are free.
- The developer's own SIS on 4000 was never touched; nothing under `SIS/` changed.
- No clip was written into the repository tree. `backend/var/` and `*.mp4` are git-ignored.
- `imageio-ffmpeg` 0.6.0 is installed in the backend venv (pinned in `requirements.txt`).
- `pi-heif`, which Ultralytics installed by itself during one scratch experiment (see "Found
  during the evidence-clip work"), was uninstalled again.

## Known issues and open items
Phase 10 went through **every item this list held at the end of Phase 9, one at a time**, and
made a call on each. Nothing was dropped silently: each earlier item is in exactly one of the
tables below, with the reason. The items Phase 10 itself found follow the tables.

### Fixed in Phase 10
| Item (phase raised) | What was done |
|---|---|
| A whole class reaching the threshold puts one prompt per student on the dashboard; "grouping them is a UI question for Phase 10" (7) | **Grouped by course**, and the decision stays per student, with no bulk drop (D-UI-9). Tested, and driven in the end-to-end chain |
| The SIS UI's security headers are set by Vite only (2, R19) | `SIS/frontend_sis/deploy/nginx.conf` sends them in production, and it was verified in `nginx:1.29-alpine` (D-SEC-6) |
| The Mrsad UI's security headers are set by Vite only (4) | `marsad/frontend/nginx.conf` (in `deploy/` until 2026-10-26), verified the same way. The whole end-to-end suite ran on the production builds behind both configs |
| httpx logs every SIS request URL at INFO (3) | **Resolved: lowered to WARNING** (D-SEC-4). The request lines held student ids on a drop, and the audit trail is the database, not stdout. A test asserts a sync leaves no request lines |
| The enrollment UI's camera path was never driven by a browser (5) | The chain now **enrolls by camera**: Chromium's fake device plays the identity's first photographs, three shots are taken and enrolled, and "Capture and check" says Recognised |
| The lazy sync was verified only with the contract double (3) | **Verified live** against a throwaway SIS. A student created there seconds earlier got 200 from Mrsad's `/api/me`, with their SIS name, and no manual sync |

### Kept, and why that is right for a project this size
| Item (phase raised) | Why it stays |
|---|---|
| The semester summary runs two queries per student (9) | **Resolved by the Reports workspace:** the automation's count itself was batched (`final_absence_counts`, D-REP-9). `final_absence_count` is now one entry of it, so there is still exactly one definition, and the summary costs two queries for the whole roster |
| The attendance rate is over the student's own settled records (9) | A decision (D-REP-3), not a defect. The total is always shown beside the percentage, and Help now explains it |
| Email and WhatsApp deliver nothing until credentials are supplied (7) | Needs the team's credentials (see "Waiting on you" above). Nothing is faked: a missing setting produces a `failed` row naming it. Email was delivered for real again in Phase 10, through Mailpit |
| WhatsApp's success path has not been exercised against Twilio (7) | Needs a Twilio sandbox account, which only the team can create. The failure path and the SDK boundary are tested. Watch the first real send |
| A process restart between commit and send leaves a notification `pending`, and it is not retried (7) | A faithful retry needs the message as it was composed, and the row stores the outcome, not the body; re-rendering later could send different words. A `pending` row is visible and obviously unfinished. Add a stored body and a sweep if it ever matters |
| The API must run as a single uvicorn worker (6) | Architecture: the event hub, the live registries, the inference pool and the ticker are in-process. Redis pub/sub is the recorded upgrade path (R10) |
| Live session state is lost on restart (6) | Deliberate (D-ATT-1). Partial K-of-T counts start again, and marks already made are in the database |
| One CPU watches one room camera; inference is CPU-only with one pool worker by default (5, 8) | Hardware, measured (16 seats: 0.90 fps pre-attendance, 1.81 fps monitoring). Every rule is in seconds and stale frames are dropped, so a slow camera is still correct. For more cameras, raise `INFERENCE_WORKERS`; past a point, use a GPU |
| "Face not visible" defaults to 25 seconds (8) | Tuning it needs a real exam, which this project does not have. Every event goes to a human, and Help explains the default |
| Seat attribution is best-effort (8) | Multi-camera fusion is out of scope, as the proposal says. A detection that fits no seat is stored with no student rather than guessed |
| Exam camera pairing codes are bearer credentials (8) | Inherent to pairing a device with no account. Since Phase 10 wrong codes are also **capped per client** and checked off the event loop (D-SEC-2), and Help tells instructors to read the code off the screen |
| The fine-tuned checkpoint is no longer in use (5) | The team's decision on evidence (D-ML-7), and reversible by config plus re-enrollment. A future fine-tune must beat stock on `evaluate_lfw_aligned.py` |
| Training must not run on this machine (5) | Standing rule (D-ML-13): no usable GPU. A model change means a Colab notebook handed to the team |
| facenet-pytorch is installed `--no-deps`, and pip warns about torchvision (5) | Expected. Its pins cannot be met on Python 3.13, and the model tests plus both live runs prove the parts used work. Do not downgrade torch |
| Enrollment and matching thresholds are calibrated on LFW, not classrooms (5) | A principled starting point measured on the real pipeline. Calibrating on real classroom footage needs data the project does not have. `CONFIRM_K`/`CONFIRM_WINDOW_SECONDS` (3 in 10 s) are **still their starting values**: no still-image benchmark can set them, and they were never tuned against real video either. On the fake-camera runs they mark a student 2–2.5 s after the camera starts |
| Node 22.13 blocks `react-router` 8 (2, 4) | Tooling. Stay on 7.x until Node is upgraded to ≥ 22.22 |
| The Mrsad session lives in `sessionStorage`, one tab (4) | Deliberate: it keeps the `state` nonce per tab and matches the SIS UI. Help says so |
| The scheduling tests cover the service and API, not the browser clock (4) | By design: the UI reads `now` from the API, so a wrong device clock cannot change which session is detected |
| During an SIS outage the cached public key is used past its TTL (3, R17) | A deliberate availability trade-off. Tokens still need a valid SIS signature and an unexpired `exp` |
| `npm audit`: 4 high-severity advisories in the Prisma CLI (1, R16) | **Re-checked 2026-09-25:** still 4, all in the dev-only CLI (`mysql2`, unused; `deepmerge-ts`). npm's only fix is a downgrade to Prisma 6, and `latest` is an 8.0 release candidate. Stay on 7.10.0. Both frontends audit clean |
| The agent cannot run `prisma migrate reset` (1) | Prisma's guard, not to be bypassed. Destructive checks use throwaway containers, as all of Phase 10's did |

### The note was stale: already resolved in an earlier phase
| Item as written | What is actually true |
|---|---|
| "`drop_enrollment` is unit-tested but not yet exercised against the real SIS" (3) | Exercised live in Phase 7 (roster 5 → 4, recorded as `dropped`), and again in the Phase 10 chain, where a Yes removed the student from the SIS roster before Mrsad changed |
| "`/api/health` reports only the database and the SIS" (3) | `face_recognition` since Phase 5, and `email`/`whatsapp` (configured or not, never the setting names) since Phase 10 |
| "`ENROLL_CONSISTENCY=0.55` was sanity-checked against LFW" (5) | It is **0.60**, re-measured on stock VGGFace2 at the D-ML-7 switch. It should still be revisited once real enrollment sessions exist |
| "The recorded LFW metrics were measured without alignment and get re-evaluated in Phase 5" (1) | Re-evaluated with alignment in Phase 5 (docs/ML_EVALUATION.md), which led to D-ML-7. The checkpoint file is now needed only for `FACE_CHECKPOINT_SOURCE=finetuned`; stock weights come from torch's cache |
| "Playwright's bundled Chromium was not downloaded; local runs use `PW_CHANNEL=msedge`" (2) | Still not downloaded. Phase 10 ran on installed Chrome (`PW_CHANNEL=chrome`). CI would need `npx playwright install chromium` |
| "Ad-hoc sessions created during the end-to-end run stay in the database" (4) | Superseded. The whole Phase 10 suite writes to both systems, so it refuses to run without `E2E_ALLOW_MUTATIONS=1` (and `E2E_ALLOW_SIS_MUTATIONS=1` for the drop). The README shows how to stand up throwaway databases for it |
| "External credentials needed later (Phase 7): SMTP and Twilio" (1) | Merged into "Waiting on you" above |

### For the team: housekeeping the agent leaves alone
- **`SIS/frontend_sis/.gitkeep`, `SIS/backend_sis/.gitkeep`** are redundant now that the folders
  have content. Delete them whenever you like. Mrsad's own two (`backend/`, `frontend/`) were
  moved into `marsad/_cleanup_trash/` by the cleanup, so git shows them as deleted. The SIS is
  out of the cleanup's scope.
- **Uncommitted changes in the working tree belong to the team and are still untouched:** the
  deleted `test.py`, the ML `.py` scripts and the proposal PDF; the modified `senior.ipynb`; the
  untracked `marsad/project idea/` and `marsad/frontend/docs/`. We still recommend committing
  `marsad/project idea/`.
- **Local secrets on this machine** (gitignored, never to be committed):
  - `SIS/.env`, `marsad/.env` (database passwords)
  - `SIS/backend_sis/.env` (`SERVICE_KEY`, `SEED_PASSWORD`), `SIS/backend_sis/.env.test`,
    `SIS/backend_sis/keys/*.pem`
  - `marsad/backend/.env` (`SIS_SERVICE_KEY` copied from the SIS, `ADMIN_JWT_SECRET`, and the
    dev admin's `DEV_PLATFORM_ADMIN_EMAIL`/`DEV_PLATFORM_ADMIN_PASSWORD`, which the app does not
    read)
  - `marsad/backend/.env.test` (test admin secret, the SIS key, and `LIVE_SIS_PASSWORD`)
- **Model weights stay out of git** (`*.pth`, `*.pt` are ignored): `marsad/ML/*.pth` (the
  fine-tuned checkpoint, only for `finetuned`), `marsad/backend/yolo11n.pt`, and stock
  VGGFace2 in `~/.cache/torch/checkpoints/`.

### Reports workspace: known limitations
| Item | Why |
|---|---|
| The third cell state is "overridden", not "excused" | The data model has no excused status, and this change adds no tables. An instructor's correction (`review_status = overridden`) is what the matrix can show |
| An exam row's seat zone is always "not recorded" | Seat zones live only in memory while an exam runs (D1) and are never stored. The camera that flagged each event is shown instead |
| A date range narrows which sessions and exams are listed, never the official totals | The totals are the semester's, the figures §4.6 acted on. The page says so whenever a range is set |
| Tables page, sort and search on the server, in memory, per course | A scope is one course in one semester. Sorting by the official count needs that count, which a database ORDER BY could only see through a second definition. 40 × 30 answers in about 0.1 s |
| A director's name is not shown on what they did; "director" is | The SIS exposes no director list, so directors have no local row (Phase 3) |
| An export is capped at 10,000 rows | A course never comes close. The cap stops a pathological request from building an unbounded file |
| A matrix page of 25 students × 30 sessions is about 150 KB of JSON | Every cell carries what its tooltip shows. Fine on a LAN; make cells lazy if a course ever holds hundreds of sessions |

### Evidence clips: known limitations
| Item | Why |
|---|---|
| **The retention periods are defaults awaiting the university's sign-off** | See "Waiting on you" above. They are settings, not code |
| A clip still being recorded or encoded is lost if the API restarts | Recordings live in memory until encoded, like all live proctoring state (D-ATT-1). At startup such rows are marked **failed** with the reason, never left "processing" |
| A camera that drops and reconnects mid-moment ends that clip early | The camera's buffer leaves memory with it. The clip keeps what arrived and carries a note: "the camera stopped before the moment was over" |
| A clip's frame rate is the camera's | The camera page sends about 1–2 frames a second while it waits for each ack. The clip holds each real frame for its real duration, at a constant 5 fps |
| "Flag incident" marks the newest frame the camera had sent, not the instant of the click | Up to one frame interval earlier. It keeps the clip aligned with the frames by construction |
| An instructor of another section in a shared hall sees a flag but cannot watch its clip | Deliberate (D-CLIP-8). They can still review it, as before: review permissions are unchanged |
| Directors can confirm or dismiss, although the root CLAUDE.md says only instructors set `review_status` | **Pre-existing**, not new: `PATCH …/events/{id}` has always taken `TeachingUser`. The clip player follows the existing rule. Worth a team decision |
| No disk quota for clips | Clips are small (26 KB for a live ~16 s seat clip, 136 KB for 45 s of full frame), and the purge removes them on schedule. A busy hall with many flags is a few MB a day |
| The e2e chain makes no clip | Its camera video shows one face, so no flag fires. Clips are covered by the socket test and the live check, which uses a real phone photograph |
| The bundled ffmpeg is a GPL build (31 MB wheel), and H.264 is patent-encumbered | It runs as a separate process. Recorded like D-ML-4 (AGPL YOLO) for anyone shipping this commercially |
| The API must stay a single uvicorn worker | The frame buffers and the encode queue are in-process, like the rest of the live state |

### Found during the ML architecture refactor (2026-11-01/02; not changed, for the team)
- **Ultralytics is still in no requirements file** (also in CLEANUP_REPORT.md). A fresh venv built
  from the requirements files starts the API and recognises faces, but cannot load YOLO, so
  proctoring stays unavailable until it is installed by hand.
- **The enrollment batch rule's arithmetic lives in the backend.** `enrollment_service._weakest_pair`
  computes the photos' pairwise agreement; `mrsad_ml.consistency` only takes the minimum. Moving
  it into the package changes backend logic, so it stayed (ML_ARCHITECTURE.md §10).
- **`ML/evaluation/derive_alignment_template.py`'s docstring names the old
  `alignment/similarity.py`.** Evaluation scripts may change in import lines only; the template is
  now in `recognition/config/alignment_templates.py`.
- **104 stale `.pyc` files under `backend/app/`**, left by the 2026-10-26/27 backend refactor
  (their sources moved). Python ignores a compiled file whose source is gone; they are gitignored
  and were left alone, as outside this work.

### Found during the duplicate-face work (2026-10-14)
**The duplicate tiers as specified stop most enrollments in a large university** (open; a team
decision).
- Tier 2 ("likely the same person") is MATCH_ACCEPT (0.47) and tier 3 MATCH_REVIEW (0.39), as the
  brief specified. Those were tuned for one face against a 30-student roster; the duplicate check
  compares against every student. On LFW, at 0.47, 37% of enrollments in a 30-student
  university and 98% in a 530-student one are stopped by a different person.
- `DUPLICATE_LIKELY_SIMILARITY` / `DUPLICATE_POSSIBLE_SIMILARITY` set the tiers without touching
  attendance. At 0.75 / 0.65: 2% of enrollments stopped, 98% of one person re-enrolled from new
  photos still caught (ARCHITECTURE.md §5.9).

**Exam arrivals ignore the twin rule** (open). They have no review state, so turning a twin's
arrival into "not recognised" would make both twins absent at grace close, notices and all.

**Bulk enrollment and SIS photo sync do not exist.** The brief's per-row bulk behaviour has
nothing to attach to; the single enrollment endpoint is the only path that writes a face.

### Found during the ML work (2026-10-14)
**The `YOLO_*` settings never reached the inference worker** (fixed).
- `main.py` built the worker's config without them, so `YOLO_WEIGHTS`,
  `YOLO_IMAGE_SIZE`, `YOLO_PERSON_CONFIDENCE` and `YOLO_PHONE_CONFIDENCE` in the environment
  did nothing; the worker used its own defaults, which are the same values.
- **Fix:** `main.py` passes them, with a test (`tests/test_quality_gate.py`). No behaviour
  changes at the defaults; the golden check is identical.

**`MATCH_ACCEPT` is looser than documented** (open; a team decision).
- ML_EVALUATION.md set 0.47 as "the FAR = 0.1% threshold" from LFW's 3,000 listed impostor
  pairs. On 12.4 million pairs it is FAR 0.48%; the 0.1% point is 0.563.
- **Every stricter setting measured costs genuine students**, so it is unchanged. The trade-offs,
  and the recommendation (`MATCH_COMBINE=mean`), are in ML_PIPELINE.md §5.1.

**A short glance up does not reset "face not visible"** (open; an option is built).
- The watcher's 5 s gap tolerance, which keeps a dropped frame from breaking a run, also treats
  a student who looks up for less than 5 s as a dropped frame. Steady writing with short glances
  up can therefore still reach the 25 s flag.
- `WatcherConfig.clear_after` (off) ends the condition once the seat has been checked and found
  clear. It needs labelled footage before it is turned on (ML_PIPELINE.md §5.4).

**What still needs real data:** labelled proctoring clips (every proctoring accuracy number),
classroom video (temporal smoothing, alignment), and a sample of real enrollment captures (the
quality gate's thresholds were calibrated on LFW). The harness is ready for each.

### Found during the refactor, Step 3g (2026-10-08; pre-existing, not fixed here)
**A failed drop writes the student's SIS id to the log.**
- When the SIS cannot be reached, `decide_yes` logs `drop rejected by the SIS for prompt <id>:`
  followed by the error, and the error text holds the request path,
  `DELETE /sections/<section id>/roster/<student id>`.
- That breaks the rule in ARCHITECTURE.md §10.5: a log line says what happened and where, never
  whose data it was. It is the same leak D-SEC-4 closed for httpx's request lines. The Phase 10
  log audit did not see it, because no drop failed in that run.
- **The fix:** log the error's kind (`type(exc).__name__`) and the prompt id only. The full
  reason is already stored on the prompt (`last_error`), behind access control, as the
  notification log does.
- **Follow-up, decided by the team (2026-10-08): fix it after the refactor**, as its own one-line
  change with its own commit, so the diff can be reviewed alone. It is not part of the refactor:
  the line is inside `decide_yes`, which the refactor moves byte-identically.
- **2026-10-10:** the one-line diff and its proof are with the team for review. Only the warning
  call's third argument changes; every other instruction in `decide_yes` and every other function
  in the module compiles identically. Not applied yet.

**The full-chain e2e fails during the seeded CS401 class.**
- The chain uses the instructor's single-section course, CS401, which the SIS seed schedules on
  Tuesday and Thursday 11:00–12:30. During that class, attendance auto-detection shows the
  regular session ("1 other session also overlap this time") instead of the chain's extra one,
  and step 4 fails. The rest of the chain is then skipped.
- Left as it is (team decision, 2026-10-08). Run the e2e suites outside that window. If a step
  that needs the e2e run comes up inside the window, say so instead of working around it.

### Found during the evidence-clip work (pre-existing, not fixed here)
**Ultralytics can pip-install packages at runtime, set off by camera input.**
- **What it does:** importing YOLO monkey-patches `PIL.Image.open` (`ultralytics/utils/patches.py`).
  When an image fails to open, the patch runs `check_requirements("pi-heif")`. With Ultralytics'
  default `YOLO_AUTOINSTALL=True`, that `pip install`s a package into the server's environment.
- **How a camera triggers it:** the inference worker opens every exam frame with `Image.open`
  after YOLO is loaded. So an undecodable frame from any camera — including a paired tablet that
  holds only a code — makes the server try to install software.
- **Without network access** the install fails, and the patched function then raises
  `ModuleNotFoundError`. `_detect_scene` does not catch that, so the camera's socket ends with a
  traceback instead of an error ack.
- **How it was found:** one of this session's scratch experiments installed `pi-heif` into the
  backend venv. It was uninstalled again, and every later run set `YOLO_AUTOINSTALL=False`.
- **The proposed fix** (small, not applied here because it changes the inference worker, outside
  this feature):
  1. set `os.environ["YOLO_AUTOINSTALL"] = "false"` in `workers/inference.py::_initialise`, before
     anything imports Ultralytics;
  2. decode frames with the original `Image.open`, captured before YOLO is loaded, so a bad frame
     is an ordinary `UnidentifiedImageError` and an error ack;
  3. add a test that sends an undecodable exam frame.

### Found in Phase 10
Fixed:
- **The admin login limit could be outrun by a burst.** It was checked on arrival but counted
  after bcrypt, so 20 concurrent guesses all got through a limit of 5. It now counts on arrival
  (D-SEC-1), and a test sends the burst.
- **Camera pairing was uncapped and stalled the whole API.** Each wrong code cost a bcrypt check
  per live code on the event loop: an unrelated request waited 1.4 s. It is now capped per client
  and checked in a thread (D-SEC-2).
- **A socket closed before its first message, or mid-frame, logged a crash.** Every "End
  session" click produced "Exception in ASGI application" with a full traceback. Both cases are
  now ordinary closes (D-RT-2). Found by the log audit.
- **An ended exam's unreviewed flags had no page.** It left the running list and nothing listed
  it again. It now stays under "Ended — flags still to review" (D-EXAM-8).
- **Logs could carry the data an error failed on.** Postgres's `DETAIL` line (despite
  `hide_parameters`), a Prisma validation error's full invocation (an email and a password hash),
  and a refused phone number in a notification error. All three are now withheld (D-SEC-5).
- **`CORS_ORIGINS` accepted anything**, `*` and trailing slashes included, on both APIs. Both now
  refuse such entries at start-up (D-SEC-3). The WebSockets, which CORS does not cover, now
  check `Origin` too.
- **The Mrsad API sent no security headers**, and served its OpenAPI docs in any environment
  (D-SEC-6).
- **The override refusal said "finalized sessions are corrected through reporting"** — a feature
  that does not exist. It now says plainly that a finalized session's records can no longer be
  changed.
- **A code comment called pairing codes "single-use".** They are reusable until they expire or
  the exam ends, which is what lets a tablet reconnect. The comment now says so.
- **One frontend test failed about one run in three under parallel load.** The file's first
  render took 1.2 s against Testing Library's 1 s wait; the wait is now 3 s.
- **Help still said most of the platform was "not available yet".** It is now real, per-role
  content (D-UI-8).

Kept, recorded:
- **A finalized session cannot be corrected, in the UI or the API.** Correcting a final absence
  would have to unwind §4.6: a warning letter already sent cannot be unsent, and a drop prompt or
  answer may have followed. The spec does not say what should happen. Before Finalize, every
  record can be overridden, and Help tells instructors to review first. The design work is to
  decide what a correction does to letters and prompts already issued.
- **Absence thresholds are director-only**, while spec §4.6's text says the instructor sets them
  and a director may override. This was built to the team's Phase 7 brief ("a director-editable
  page"), and it is recorded here as a deviation from the spec text so the team can reverse it.
  The change is one API dependency (`DirectorUser` → the teaching roles, scoped to the
  instructor's own courses) plus the page's role check.
- **The mock SIS's login has no rate limit** (R20). A real SIS brings its own.
- **The admin limiter keys on client and email** (R21), and **behind a reverse proxy both limiters
  need uvicorn to trust `X-Forwarded-For`** (R22, ARCHITECTURE.md §10.7).
- **The live SIS tests pin the dev seed** (R18). After the SIS's own `admin-flow` e2e spec adds a
  course, `tests/live` fails until the SIS is freshly seeded, as seen in Phase 10. Run them
  against a freshly seeded SIS.

## Key decisions
- **Team decisions:** IMPLEMENTATION_PLAN.md §3.
- **Technical decisions:** §16.
  - Evidence clips added D-CLIP-1 … D-CLIP-12:
    - D-CLIP-1: a flagged moment keeps a clip; nothing else from a camera is stored;
    - D-CLIP-2: one clip row per event, with overlapping events sharing one recording;
    - D-CLIP-3: the window runs from onset − pre-roll to clear + post-roll, capped, with the rule
      for when an event joins;
    - D-CLIP-4: the alert never waits; encoding runs one at a time in a thread, gently, at 5 fps;
    - D-CLIP-5: ffmpeg comes from the pinned `imageio-ffmpeg` wheel, and fails loudly;
    - D-CLIP-6: H.264, `yuv420p` limited range, faststart, sample-and-hold CFR;
    - D-CLIP-7: the default scope is the seat zone plus a margin;
    - D-CLIP-8: who may watch;
    - D-CLIP-9: no public or long-lived URL — the token in a header, a blob: player, every request
      logged;
    - D-CLIP-10: retention per event, following the review (defaults awaiting sign-off);
    - D-CLIP-11: "Flag incident";
    - D-CLIP-12: built in the target feature structure.
  - The Reports workspace added D-REP-9 … D-REP-14:
    - D-REP-9: the absence count is batched in the automation itself
      (`final_absence_counts`), with the single-student form a call into it;
    - D-REP-10: Overview keeps the spec's semester summary and daily digest;
    - D-REP-11: "overridden" means `review_status = overridden`, not "an instructor marked it";
    - D-REP-12: exports run through the same service and checks as the view, never formulas;
    - D-REP-13: XlsxWriter for the Excel export;
    - D-REP-14: workspace tables page in memory per course scope.
  - Phase 10 added D-SEC-1 … D-SEC-7, D-RT-2, D-EXAM-8, D-UI-8, D-UI-9 and D-TEST-4, plus the
    risks R20–R22:
    - D-SEC-1: limiters count an attempt on arrival;
    - D-SEC-2: pairing is capped and checked off the event loop;
    - D-SEC-3: CORS allows exact origins only, and the WebSockets check Origin;
    - D-SEC-4: httpx logs at WARNING;
    - D-SEC-5: data-free error logging;
    - D-SEC-6: production headers ship as nginx configs;
    - D-SEC-7: no full-stack compose file;
    - D-RT-2: early WebSocket disconnects are ordinary closes;
    - D-EXAM-8: ended exams wait for review;
    - D-UI-8: Help is written per role;
    - D-UI-9: drop prompts are grouped by course, decided per student;
    - D-TEST-4: one end-to-end chain, run on the production builds.
  - Phase 1 added D-SIS-2 through D-SIS-6.
  - Phase 2 added D-SISUI-1 through D-SISUI-4: the hosted-login hardening, the
    `react-router` 7 pin, semesters on the University page, and the mutation guard for
    end-to-end tests.
  - Phase 3 added:
    - D-DB-6: SIS ids stored as opaque strings;
    - D-DB-7: enums as VARCHAR + CHECK;
    - D-DB-8: explicit flush ordering;
    - D-SYNC-1: spec-only endpoints;
    - D-SYNC-2: snapshot plus a single transaction;
    - D-ID-1: directors resolved through SIS userinfo;
    - D-AUTH-5: key caching and refetch policy;
    - D-BRAND-1: branding cache;
    - D-TEST-1: contract double plus live tests.
  - Phase 7 added D-AUTO-3 … D-AUTO-7, D-NOTIF-2, D-NOTIF-3 and D-SIS-7: the derived absence
    count, running the state machine inside the finalizing transaction, queueing notices there
    but sending after the commit, the per-student dedupe scope, `>=` on the warning threshold,
    a missing credential being a logged failure rather than a skip, `send()` having exactly two
    outcomes, and a failed SIS drop changing nothing but the prompt.
  - Phase 6 added D-ATT-1 … D-ATT-7 and D-TEST-3: in-memory live state, frame-by-frame
    back-pressure, WebSocket auth in the first message, a ticker that ends but never finalizes,
    how an override differs from a confirmation, dropping events for a stalled subscriber, the
    single injected clock, and replacing only the camera *sensor* in the end-to-end test.
  - Phase 5 added D-ML-5 … D-ML-11 and D-UI-7: where the matching decision lives versus the
    pgvector search, `model_version` as the raw checkpoint hash, **the open fine-tuned-vs-stock
    decision**, weakest-pair batch agreement, verification searching the whole university, the
    counted detection fallback in the evaluation, keeping `MTCNN_MARGIN=20`, and enrollment
    living in the user menu rather than the five-item nav.
  - Phase 4 added:
    - D-UI-1: the callback checks and consumes the `state` nonce, then strips the fragment;
    - D-UI-2: `now` is passed into every scheduling read, never read inside the service;
    - D-UI-3: an empty day renders nothing at all (the spec beats the reference image);
    - D-UI-4: unbuilt pages say so and name their phase;
    - D-UI-5: the Platform Admin console is a separate surface and signs out to the home page;
    - D-UI-6: no ad-hoc session in the past, and the section must have an instructor;
    - D-TEST-2: end-to-end tests derive their expectations from the SIS at runtime.
