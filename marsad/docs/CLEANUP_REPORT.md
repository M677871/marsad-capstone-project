# Cleanup report — Mrsad, after the architecture refactor (2026-10-10)

What was cleaned up in `marsad/` once the refactor was done, with the evidence for each item.
The mock SIS is out of scope and unchanged.

**The rules this followed:**
- **Nothing was deleted.** Every removal is a move into `marsad/_cleanup_trash/`, keeping its
  path relative to `marsad/`, with a line in `_cleanup_trash/MANIFEST.md`: the path, the
  category, the reason, how it was verified, and the batch. The folder is gitignored. The team
  reviews it and says when to empty it.
- **A snapshot** of `marsad/` from before any change is at `C:\senior_project_backup_2026-10-10\marsad`.
- **Protected:**
  - test files and fixtures, except the import lines and patch-target strings of batch (d);
  - the Alembic migrations, the ML checkpoint, `senior.ipynb`, and the evaluation scripts and
    results;
  - `project idea/`, every CLAUDE.md, the plan and progress docs, the `.env.example` files,
    and `keys/`.
- **One batch at a time.** Only high-confidence items were moved. After each batch, the full
  baseline suite ran, with the same tests and ids as before the refactor:
  - backend 517, Mrsad UI 183, SIS UI 39;
  - both Playwright suites (Mrsad 19, SIS 6);
  - the delivery, drop and ticker checks;
  - the real-browser WebSocket check, and a 36-page crawl.
- **Anything uncertain** is listed under "Needs your decision" and was left where it is.

**How a candidate was checked:**
- **References:** every name or path was searched for in code, tests (including conftest and
  fixtures), Alembic, the ML package, `sys.modules` aliases, dynamic imports and string
  references, docker and compose files, the run scripts, and the docs.
- **The search tools** are in the session's scratchpad:
  - `dead_code.py` (unreferenced top-level names);
  - `dead_js.py` (unused exports and modules);
  - `deps_check.py` (imports against pins);
  - `verify_test_edits.py` (the batch (d) proof).

## Batch (a) — stray files: 4 moved
| Path | What it was | Evidence |
|---|---|---|
| `backend/.gitkeep` | An empty, tracked placeholder from before the folder had content | 0 bytes; PROGRESS.md already called it redundant; no reference in code, scripts or config |
| `frontend/.gitkeep` | The same, for `frontend/` | 0 bytes; no reference |
| `frontend/dist/` | A production build from 2026-10-07, before refactor Step 5; it no longer matched `src/` | Gitignored; `npm run build` recreates it; only `deploy/nginx.conf`'s comment names the folder; the run scripts use the dev server |
| `frontend/test-results/` | Playwright output: only `.last-run.json` (passed, no failures) | Gitignored; Playwright recreates it on every run |

**Looked at and left where they are:**
- **Caches** (`__pycache__/`, `.mypy_cache/`, `.pytest_cache/`, `.ruff_cache/`): gitignored, and
  every test run recreates them, so moving them would only be churn.
- **`backend/var/`:** runtime data (evidence clips). It is not a stray.
- **`.env` and `.env.test`:** local secrets, never touched or copied.
- **`frontend/docs/dashboard_design_reference.png`:** the design reference that CLAUDE.md,
  ARCHITECTURE.md, `tokens.css` and the spec all cite.
- **Under "Needs your decision"** (below): `yolo11n.pt` twice, `uob.webp`,
  `ML/mrsad_ml.egg-info/`, and two of the team's docs.

## Batch (b) — dependencies: nothing removed
No pinned dependency is unused.

**Backend.** Each pin that no Mrsad code imports directly has a runtime role:

| Pin | Why it stays |
|---|---|
| `asyncpg` | The database driver named in `DATABASE_URL` (`postgresql+asyncpg`) |
| `uvicorn[standard]` | The server that runs the API |
| `python-multipart` | FastAPI's form parsing, for the enrollment photo upload |
| `tzdata` | The timezone database `zoneinfo` needs on Windows |
| `alembic` | The migrations tool (used through its command line and `alembic/env.py`) |
| `requests`, `tqdm`, `torchvision` | facenet-pytorch's own needs: it is installed `--no-deps`, so they must be pinned explicitly |
| `scipy` | scikit-learn's dependency, pinned for the LFW evaluation script |
| `pytest-asyncio`, `ruff`, `mypy` | Tools |

Three imports have no pin of their own, but each arrives through one: `cryptography` through
`pyjwt[crypto]`, `python-dotenv` through `pydantic-settings` and `uvicorn[standard]`, and
`starlette` through FastAPI. One import arrives through nothing, `ultralytics` (see "Needs your
decision").

**Frontend.** Every package in `package.json` is used. `@testing-library/dom` has no import of its
own, but React Testing Library 16 requires it as a peer dependency.

## Batch (c) — dead code: 1 removed
- **Removed:** `EXAM_GROUPS = ("all", "present", "absent", "flagged")` in
  `backend/app/features/reporting/workspace/service.py`. Nothing reads it: the routes declare the
  groups in their own `Literal[...]` types, and the service uses the strings directly.
  - The whole original file is kept in the trash.
  - Recompiled, every function and class is instruction-identical. The module body lost only the
    two instructions that stored the constant.
- **Not removed (needs your decision):** `AUTH_TIMEOUT_SECONDS = 15.0` in
  `backend/app/core/realtime/protocol.py`. It is unused, and that is the finding: nothing times
  out a socket that never sends its first (authentication) message. Deleting the constant would
  hide that, and implementing the timeout changes behaviour.
- **Frontend:** no module is unused. Three exports are used only inside their own module
  (`WS_URL`, `CLIP_CHUNK_BYTES`, `SessionCard`). The code is live, only the `export` is spare,
  so they are left as they are.

## Batch (d) — aliases and stubs: 53 + 4 moved
The refactor kept each old module path working as an alias, the very same module object at the
old name, so tests could keep importing it while the features moved. The UI kept four one-line
re-export stubs for the same reason. With the tests switched to the new paths, nothing used them.

- **Backend, 53 alias modules moved:**
  - `api/` (11), `models/` (10), `schemas/` (the whole package), `services/` (15),
    `services/notifications/` (the whole package), `workers/` (2), `ws/` (3).
  - The real modules in those folders stay: `api/router.py`, `ws/routes.py`,
    `workers/ticker.py`, and `models/__init__.py` (the aggregator Alembic reads).
- **Backend, 2 aliases kept, pending the team's review:**
  - `models/enums.py`, because `core/auth.py` imports it;
  - `services/exam_service.py`, because `tests/test_security.py` patches
    `"app.services.exam_service.verify_password"` and the R2 characterization test checks that
    alias.

  Both references were shown for review, with the proof that the change would be
  behaviour-identical. They go as soon as the team approves.
- **Frontend, 4 stubs moved:** `src/api/client.js`, `src/auth/AuthContext.jsx`,
  `src/auth/context.js`, `src/auth/sisLogin.js`.
- **The test edits**, the only changes to tests in this cleanup:
  - **Backend:** 21 of the 80 original test files changed: 17 backend files, plus the 4 UI files
    below. The two characterization tests written in this task changed too.
  - **What changed in them:** only import statements (re-sorted by ruff), one patch-target
    string (`"app.api.admin.verify_password"` → `"app.features.admin.routes.verify_password"`),
    and one dynamic-import string (`"app.services.live_attendance"` →
    `"app.features.attendance.live"`).
  - **The proof** was run while the aliases still existed:
    - each file's syntax tree is identical once the imports and those strings are set aside;
    - every name its imports bind is the same object (`is`) through the old path and the new
      one;
    - each changed string names the same module and attribute.
  - **Frontend:** 4 test files, 5 import lines. Each now imports the same names from the very
    module its stub re-exported.
- **Two comments** in app code said the old paths "stay importable". They now say what remains.
- **Checked:**
  - ruff, ruff format and mypy are clean;
  - OpenAPI and the route table are byte-identical, and the DDL is identical;
  - nothing in code, tests, migrations, the ML package or the scripts imports a moved path;
  - the full suite and e2e: see the results below.

## Organization
- **New READMEs:** `marsad/README.md`, `backend/README.md`, `frontend/README.md` and
  `ML/README.md`. Each says what the part is, how to run and test it from its venv or npm, and
  its folder layout, and points to the root README for the full setup.
- **`docs/README.md`:** an index of the docs.
- **`.gitignore`:** reviewed, and nothing needed. It already covers env files, weights (`*.pth`,
  `*.pt`), caches, `.venv/`, build and test output, `*.egg-info/`, the test videos, clips and
  `backend/var/`, and `_cleanup_trash/`.
- **`.env.example` files completed:**
  - `backend/.env.example` lacked 3 of the 78 settings (`CAMERA_PAIR_MAX_FAILURES`,
    `CAMERA_PAIR_WINDOW_SECONDS`, `TICKER_INTERVAL_SECONDS`). They are now there, with their
    defaults and the config's own explanation.
  - `frontend/.env.example` now points to `e2e/env.js` for the `E2E_*` variables, which the
    Playwright run reads from the environment, not from `.env`.
  - `marsad/.env.example` already matched the compose file.
- **The final structure is described** in `CLAUDE.md` (the backend layout, plus the frontend
  layout and data-access rules) and in `ARCHITECTURE.md` (§0, the code layout, with every moved
  path updated in place).
- **PROGRESS.md** records the cleanup. Its per-phase "Key files" lists keep each phase's own
  paths, with a note pointing to the current layout.
- **Structure that stays as it is:**
  - three entry modules live in folders named for the old layout: `api/router.py`,
    `ws/routes.py` and `workers/ticker.py`. Moving them belongs with the parked CameraBinder and
    TickJob registries (ARCHITECTURE_REFACTOR.md §8);
  - the frontend test files in `src/pages/`, `src/components/` and `src/auth/` stay where they
    were written, so every test id stays the same.

## Results
The full baseline suite after each batch:

| After batch | Backend (pytest) | Mrsad UI (vitest) | SIS UI | Lint, types, build | End to end |
|---|---|---|---|---|---|
| (a) stray files | 517 baseline ids + 44 new, all pass | 183 + 37, all pass | 39 | clean | identical |
| (b) dependencies | (nothing changed, so nothing to run) | | | | |
| (c) dead code | 517 + 44 | 183 + 37 | 39 | clean | identical |
| (d) aliases and stubs | 517 + 44 | 183 + 37 | 39 | clean | identical |

- **"New"** means the four characterization tests the refactor's last phase added (81 cases).
- **"Identical"** means the same in every respect checked:
  - both Playwright suites, with the same tests and outcomes (Mrsad 19, SIS 6);
  - the delivery counts (13 emails sent, 13 WhatsApp failed for want of credentials, 13 in
    Mailpit);
  - the SIS-first drop check and the live ticker check;
  - the real browser's WebSocket frames, by type and count;
  - the 36-page crawl's structure.
- **The one difference flagged in every run:** the dashboard greets "Good afternoon" where the
  morning reference greets "Good morning".
- **Checked after batches (c) and (d):** OpenAPI and the route table byte-identical, and the
  schema's DDL identical.

## Needs your decision
1. **Pin Ultralytics.** `ultralytics` (YOLO, proctoring's object detector) is installed in the
   venv as 8.4.155 but pinned in no requirements file, so a fresh install by the documented steps
   has no proctoring. Suggested fix: add `ultralytics==8.4.155` to `requirements-ml.txt`, then
   check it on a fresh venv. Not done here, because this cleanup only removes.
2. **The first-message timeout.** `AUTH_TIMEOUT_SECONDS` is unused, and no socket is timed out
   for never authenticating. Either implement the timeout (a behaviour change) or delete the
   constant.
3. **`yolo11n.pt` is in both `backend/` and `ML/`.** The two are byte-identical (md5
   `261474e9…`). `backend/` is the one the API loads (`YOLO_WEIGHTS=yolo11n.pt`, relative to
   where it starts). Weights are protected, so neither was moved.
4. **`marsad/uob.webp`.** This is the source image of the development university's logo
   (ARCHITECTURE.md §4.4 describes it). It is untracked and nothing loads it from here. Keep it,
   or move it beside the SIS's seed assets.
5. **The pgAdmin ERD is stale.** `docs/pgadmin/` shows 23 tables, while the schema has had 25
   since the evidence clips (`proctoring_clips`, `proctoring_clip_access_log`). It is the
   team's, with rendered images, so it was not regenerated.
6. **`docs/architecture/system_architecture.md`** (and its PNG) is the team's one-page overview.
   It overlaps ARCHITECTURE.md. Keep it, refresh it, or fold it in.
7. **`ML/mrsad_ml.egg-info/`** was written by the editable install. It is gitignored. It can go
   only together with a reinstall check, so it was left in place.
8. **The two aliases kept above.** They go when the team approves the change to `core/auth.py`
   and to the patch string in `tests/test_security.py`. *Done on 2026-10-13: see the next
   section.*

## The 2026-10-13 pass: the last moves, and the demo folder retired

The same rules as above, with three more: the ML package, its weights and its thresholds were
frozen; no markdown file of the project was moved, renamed or shortened (the demo folder's own
five went into the trash with it, intact); and an accuracy check ran beside the suites. The
snapshot from before any change is `C:\senior_project_backup_2026-10-13\`.

| Batch | What changed | Into the trash |
|---|---|---|
| r1 | `core/auth.py` imports `app.core.enums` (one import line) | the alias `app/models/enums.py` |
| r2 | one import line and two patch-target strings in tests name `app.features.proctoring.service` | the alias `app/services/exam_service.py`, and what was left of `services/` |
| t | nothing in Mrsad | `testing/`, the standalone recognition demo: 175 files, 14 MB |
| r3 | `api/router.py` → `app/router.py` | what was left of `api/` |
| r4 | `models/__init__.py` → `app/models.py` | what was left of `models/` |
| r5 | `ws/routes.py` → `app/ws.py` | what was left of `ws/` |
| r6 | `workers/ticker.py` → `app/ticker.py` | what was left of `workers/` |
| r7 | `src/App.jsx` and `src/main.jsx` → `src/app/` | nothing |
| r8 | `src/styles/` → `src/shared/styles/` | nothing |
| c | nothing | caches: `.mypy_cache`, `.ruff_cache` and the `__pycache__` folders (28 folders, 74 MB) |

- **Every moved file is byte-identical** to its original, except `App.jsx` and `main.jsx`, which
  differ in their import paths.
- **Tests:** 5 backend test files and 2 UI test files changed, in import lines and two
  patch-target strings. Each file's syntax tree is otherwise identical, and each changed name
  binds the same object as before.
- **After every batch,** compared with a baseline taken before the first change:
  - the same test ids and outcomes (backend 561, Mrsad UI 220, SIS UI 39);
  - OpenAPI and the route table byte-identical, the DDL identical, `alembic heads` unchanged;
  - the production build's 22 files byte-identical;
  - the end-to-end run identical (Mrsad 19, SIS 6, the delivery counts, the drop check, the
    browser's WebSocket frames, and the 36-page crawl apart from the dashboard's morning or
    afternoon greeting);
  - **the accuracy golden check identical** (`marsad/_cleanup_trash/golden/`): 25 fixed, public
    images through the real enrollment, recognition and proctoring pipelines, with every
    embedding, score, decision, box, confidence and event compared exactly (19,069 numbers).
- **The demo folder:** nothing in `marsad/` or `SIS/` referred to it. Its `.venv`,
  `node_modules`, `dist` and `__pycache__` were deleted (970 MB, all regenerable). Its PostgreSQL
  database, `recognition_demo`, was **not** dropped. It holds photos of real people and the
  demo's `.env`, so empty the trash with that in mind.
- **Dead code and dependencies** were checked again, and nothing new was found.

### Needs your decision (2026-10-13)
Items 1 to 7 above still stand, and item 8 is done. New:
- **R2's last step,** pairing into `features/proctoring/camera_pairing.py`. It is a split of
  `service.py`, not a path change, so it was left.
- **The four `YOLO_*` settings reach nothing.** `core/config.py` defines them, but `main.py`
  does not pass them to the inference pool, which uses its own defaults (the same values). The
  ML settings were frozen in this pass, so this is only recorded.
- **The `recognition_demo` database** is still on the local PostgreSQL.
- **`backend/.pytest_cache/`** was left in place. It is a cache, but it holds pytest's own
  `README.md`, and the rule for this pass protected every markdown file. It is gitignored, and
  pytest recreates it.
- **The R2 characterization test** (`tests/test_characterization_proctoring_service.py`) was
  written to guard the alias. Its import and its patch string now name the real module, so its
  first test compares that module with itself, and its docstring and one test name still speak of
  the old path. Keep it, reword it, or retire it.
- **`erds.md`, at the repository root,** says the models are in `marsad/backend/app/models/`.
  They are in `app/core/` and each feature's `models.py`, and `app/models.py` gathers them. That
  file is outside `marsad/`, so it was not edited.
