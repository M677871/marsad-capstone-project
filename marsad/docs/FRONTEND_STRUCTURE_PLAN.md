# Mrsad frontend: restructure plan (match the reference repo's frontend)

Written 2026-10-26 before any file moved. It plans how `marsad/frontend` takes the folder shape of
the frontend of [M677871/pharmacy-management-system](https://github.com/M677871/pharmacy-management-system)
(commit `40316b1`, 2026-05-13, read from a shallow clone outside the repo, which was then deleted).
**Nothing in it changes what the app does or how it looks.** Only file locations change, plus the
import lines and path strings that follow them. Where the reference's way would change behaviour,
the plan says so and keeps Mrsad's way.

How the move is verified (after every batch): ESLint, Vitest (same test names, same count), the
production build, both Playwright suites against a throwaway stack, and at the end a crawl of every
route as every role compared with the one taken before the move.

---

## 1. The reference's conventions, as rules

Read from the code (every file under `frontend/`), not from its README.

| # | Rule | Where it shows |
|---|---|---|
| R1 | `src/main.tsx` only mounts the providers and the router; `src/App.tsx` is the route map and the protected-route composition; `src/App.css` is the one global stylesheet. All three sit at the **root of `src/`**. | `main.tsx`, `App.tsx`, `App.css`; `docs/project-structure.md` says the same |
| R2 | `src/app/` holds the app-wide state container and nothing else: `store.ts` (Redux) and `hooks.ts` (typed `useAppDispatch`/`useAppSelector`). | `app/store.ts`, `app/hooks.ts` |
| R3 | One folder per feature: `src/features/<feature>/`, with **typed subfolders**, each present only when needed: `pages/`, `components/`, `hooks/`, `services/`, `types/`, `utils/`, `context/`, `state/`. | e.g. `features/inventory/{components,hooks,pages,services,types,utils}`, `features/auth/{components,context,hooks,pages,services,state,types,utils}` |
| R4 | `pages/` holds the routed screens, **one component per file**, named `<Name>Page` (`LoginPage.tsx`, `DashboardPage.tsx`). | every `pages/` folder |
| R5 | `components/` holds one exported component per file, PascalCase. A small private child component used only by that file may stay beside it. | `features/messaging/components/MessagesSidebar.tsx` (2 functions, 1 exported) |
| R6 | `hooks/` holds one hook per file, `use<Name>.ts`. | `features/realtime/hooks/useRealtime.ts`, `useRealtimeEvent.ts`, `features/inventory/hooks/useInventoryWorkspace.ts` |
| R7 | `services/<feature>.service.ts` is the feature's data access (one per feature). | `features/*/services/*.service.ts` |
| R8 | `utils/` holds pure helpers in **kebab-case** files. | `features/inventory/utils/inventory-format.ts`, `features/notifications/utils/notification-ui.ts` |
| R9 | `src/shared/` holds what several features use: `api/` (`config.ts` with the URLs, `http.ts` with the request function, `graphql.ts`), `components/` (the shell, `ProtectedRoute`, small UI pieces, `charts/`), `navigation/` (`app-navigation.tsx`, the nav items), `utils/` (`format.ts`). | `shared/` |
| R10 | Imports are **relative**; **no path aliases** (no `paths` in `tsconfig.json`, no `resolve.alias` in `vite.config.ts`) and **no barrel/index files**. | whole tree |
| R11 | Components are **named exports** (`export function LoginPage`); only `App` is a default export. | whole tree |
| R12 | Root of `frontend/`: `index.html`, `package.json`, `vite.config.ts`, `tsconfig.json`, `.env.example`, `.gitignore`, `.dockerignore`, `Dockerfile`, `nginx.conf`. | `frontend/` |
| R13 | Protected routes: each route's element is wrapped in `<ProtectedRoute allowedRoles={…}>` (redirects); guest-only routes in a local `GuestRoute`. | `App.tsx`, `shared/components/ProtectedRoute.tsx` |
| R14 | TypeScript, Redux Toolkit, Apollo, socket.io. **No tests, no ESLint, no Prettier config, no Playwright.** | `package.json` |

The reference itself breaks two rules the brief sets for Mrsad: `shared/components/AppShell.tsx`
imports four features' internals (`features/auth/hooks/useAuth`, `features/calls/components/…`,
`features/realtime/hooks/…`, `features/notifications/utils/…`), and features import each other's
internals freely. Where the brief's rule ("shared never imports a feature; a feature imports another
only through its public index or shared") and the reference disagree, **the brief's rule wins**; §5
lists the consequences.

## 2. Mrsad's current tree, and where it differs

```
frontend/
  index.html  package.json  package-lock.json  vite.config.js  eslint.config.js
  playwright.config.js  .env.example  README.md
  deploy/nginx.conf          docs/dashboard_design_reference.png
  e2e/                       env.js support.js full-chain.spec.js security.spec.js make_y4m.py
  src/
    app/                     main.jsx  App.jsx
    shared/
      api/                   client.js (API_URL, ApiError, apiRequest)  ws.js  sections.js
      auth/                  AuthContext.jsx  context.js  session.js  sisLogin.js
      hooks/                 useCamera.js  useCameraStream.js  useDebouncedValue.js  useTheme.js
      layout/                BrandLogo Footer Header LoginLayout NotFound Shell ThemeToggle UserMenu (.jsx)
      ui/                    Pieces.jsx
      styles/                global.css  tokens.css
    features/
      admin/                 AdminConsole.jsx  AdminLogin.jsx  api.js
      attendance/            Attendance.jsx  LiveAttendance.jsx  api.js  TwinSuggestion.test.jsx
      auth/                  AuthCallback.jsx  Home.jsx
      automation/            CourseSettings.jsx  DropPrompts.jsx  Notifications.jsx  api.js
      dashboard/             Dashboard.jsx  api.js
      enrollment/            Enrollment.jsx  api.js  EnrollmentSearch.test.jsx
      help/                  Help.jsx
      proctoring/            Proctoring.jsx  CameraStation.jsx  api.js
        clips/               ClipPlayer.jsx FlagRow.jsx RecordingNotice.jsx clipApi.js clipState.js clips.css (+3 tests)
      reporting/             Reports.jsx ReportsWorkspace.jsx 12 more components, api.js,
                             filters.js present.js table.js reports.css (+4 tests)
      api.characterization.test.jsx  cameraStream.characterization.test.jsx
    pages/  components/  auth/  App.test.jsx      test files only
    test/                    setup.js  utils.jsx
```

**Already organised (kept):** a `shared/` that imports no feature; one folder per feature; data
access per feature in `api.js` (reads are TanStack Query hooks, writes are plain functions); one
camera-stream hook used by all three camera pages; relative imports, no aliases, no barrels.

**Differs from the reference:**

| Where | Today | Rule |
|---|---|---|
| entry and routes | `src/app/main.jsx`, `src/app/App.jsx` | R1, R2 |
| global styles | `src/shared/styles/global.css` + `tokens.css` | R1 |
| features | flat: pages, components, data access and helpers side by side | R3 |
| page files | named `Attendance.jsx`; several hold more than one component (`Enrollment.jsx` 8, `Proctoring.jsx` 4, `Attendance.jsx` 3, `Dashboard.jsx`, `CourseSettings.jsx`, `CameraStation.jsx`, `Help.jsx` 2 each) | R4 |
| data access | `api.js` | R7 |
| helpers | `filters.js`, `present.js`, `table.js`, `clipState.js` beside components | R8 |
| a hook inside a component file | `useStatusFilter` in `StatusFilter.jsx`; `useClipVideo` in `ClipPlayer.jsx` | R6 |
| a component file exporting several components | `ClipPlayer.jsx` (4), `StudentDetail.jsx` (`StudentDetail` + `EventTable`) | R5 |
| a sub-feature folder | `proctoring/clips/` | R3 (no nested features) |
| shared UI | `shared/layout/`, `shared/ui/` | R9 (`shared/components/`) |
| the nav items | a constant inside `Header.jsx` | R9 (`shared/navigation/`) |
| request config | `API_URL` in `client.js`, `WS_URL` in `ws.js` | R9 (`shared/api/config`, `http`) |
| a hook used by one feature | `shared/hooks/useDebouncedValue.js` (enrollment only) | R3/R6 |
| tests | `src/pages/`, `src/components/`, `src/auth/`, beside features | — (the reference has none) |
| hosting config | `deploy/nginx.conf` | R12 (`nginx.conf` at the root) |

## 3. The target tree, and every file's move

Target (`src/`):
```
main.jsx  App.jsx  App.css  tokens.css  App.test.jsx
app/            queryClient.js                      the app-wide store (TanStack Query's client)
shared/
  api/          config.js  http.js  ws.js  sections.js
  auth/         AuthContext.jsx  context.js  session.js  sisLogin.js  sisLogin.test.js
  components/   BrandLogo Footer Header LoginLayout NotFound Pieces Shell ThemeToggle UserMenu (.jsx)  Header.test.jsx
  hooks/        useCamera.js  useCameraStream.js  useTheme.js
  navigation/   app-navigation.js
features/
  admin/        pages/{AdminConsolePage,AdminLoginPage}.jsx  services/admin.service.js
  attendance/   pages/AttendancePage.jsx  components/{ExtraSessions,PendingFinalization,LiveAttendance}.jsx
                services/attendance.service.js
  auth/         AuthCallback.jsx  Home.jsx           (unchanged: see §5)
  automation/   pages/{CourseSettingsPage,NotificationsPage}.jsx  components/{CourseAutomationForm,DropPrompts}.jsx
                services/automation.service.js
  dashboard/    pages/DashboardPage.jsx  components/SessionCard.jsx  services/dashboard.service.js
  enrollment/   pages/EnrollmentPage.jsx  components/<7 sub-components>.jsx  hooks/useDebouncedValue.js
                services/enrollment.service.js
  help/         pages/HelpPage.jsx  components/Topic.jsx
  proctoring/   pages/{ProctoringPage,CameraStationPage}.jsx
                components/{StartExam,LiveExam,PairedCameras,Streaming,Decision,ClipCell,ClipPanel,ReportClip,FlagRow,RecordingNotice}.jsx
                hooks/useClipVideo.js  services/{proctoring,clips}.service.js
                utils/{clip-state,proctoring-format}.js  clips.css
  reporting/    pages/ReportsPage.jsx  components/<14 components incl. EventTable>.jsx
                services/reporting.service.js  utils/{filters,present,table}.js  reports.css
  api.characterization.test.jsx  cameraStream.characterization.test.jsx     (span several features)
test/           setup.js  utils.jsx
```
Tests sit beside the module they test (the reference has none to copy; see §5).

### 3.1 Every file, old → new (paths under `marsad/frontend/`)

**Batch A: entry, routes, styles**
| Old | New | Change inside |
|---|---|---|
| `src/app/main.jsx` | `src/main.jsx` | import lines; the `queryClient` constant moves out (unchanged) to `src/app/queryClient.js` |
| — | `src/app/queryClient.js` | the `new QueryClient({…})` statement, moved whole, plus `export` |
| `src/app/App.jsx` | `src/App.jsx` | import lines |
| `src/shared/styles/global.css` | `src/App.css` | none (its `@import './tokens.css'` still resolves) |
| `src/shared/styles/tokens.css` | `src/tokens.css` | none |
| `index.html` | (same) | `src="/src/app/main.jsx"` → `src="/src/main.jsx"` |
| `src/test/utils.jsx`, `src/App.test.jsx`, `src/features/api.characterization.test.jsx` | (same) | import line for `App` |

**Batch B: `shared/api`**
| Old | New | Change inside |
|---|---|---|
| `src/shared/api/client.js` | `src/shared/api/http.js` | `API_URL` moves to `config.js`; one import line added |
| — | `src/shared/api/config.js` | `API_URL` (from `client.js`) and `WS_URL` (from `ws.js`), moved whole |
| `src/shared/api/ws.js` | (same) | `WS_URL` moves out; one import line added |
| every importer of `client.js` / `WS_URL` | (same) | import lines |

**Batch C: `shared/components`, `shared/navigation`, shared tests**
| Old | New |
|---|---|
| `src/shared/layout/{BrandLogo,Footer,Header,LoginLayout,NotFound,Shell,ThemeToggle,UserMenu}.jsx` | `src/shared/components/` (same names) |
| `src/shared/ui/Pieces.jsx` | `src/shared/components/Pieces.jsx` (a kit of four tiny primitives, like the reference's `AppIcons.tsx`) |
| the `NAV` constant in `Header.jsx` | `src/shared/navigation/app-navigation.js`, moved whole, plus `export` |
| `src/components/Header.test.jsx` | `src/shared/components/Header.test.jsx` |
| `src/auth/sisLogin.test.js` | `src/shared/auth/sisLogin.test.js` |

**Batch D: admin**: `features/admin/AdminConsole.jsx` → `pages/AdminConsolePage.jsx`;
`AdminLogin.jsx` → `pages/AdminLoginPage.jsx`; `api.js` → `services/admin.service.js`.

**Batch E: dashboard**: `Dashboard.jsx` → `pages/DashboardPage.jsx` (with its private helpers
`greeting`, `displayName`); `SessionCard` → `components/SessionCard.jsx`; `api.js` →
`services/dashboard.service.js`.

**Batch F: help**: `Help.jsx` → `pages/HelpPage.jsx` (with its topic data, page-private like the
reference's page helpers); `Topic` → `components/Topic.jsx`; `src/pages/Help.test.jsx` →
`features/help/pages/HelpPage.test.jsx`.

**Batch G: attendance**: `Attendance.jsx` → `pages/AttendancePage.jsx`; `ExtraSessions`,
`PendingFinalization` → `components/`; `LiveAttendance.jsx` → `components/LiveAttendance.jsx`;
`api.js` → `services/attendance.service.js`. Tests: `src/pages/Attendance.test.jsx` →
`pages/AttendancePage.test.jsx`; `src/pages/LiveAttendance.test.jsx` and
`TwinSuggestion.test.jsx` → `components/`.

**Batch H: automation**: `CourseSettings.jsx` → `pages/CourseSettingsPage.jsx` +
`components/CourseAutomationForm.jsx`; `Notifications.jsx` → `pages/NotificationsPage.jsx`;
`DropPrompts.jsx` → `components/DropPrompts.jsx`; `api.js` → `services/automation.service.js`;
`src/pages/Automation.test.jsx` → `features/automation/pages/Automation.test.jsx`.

**Batch I: enrollment**: `Enrollment.jsx` → `pages/EnrollmentPage.jsx` + `components/StudentSearch,
SectionOptions, StudentSelect, SearchResults, StudentEnrollment, DuplicateNotice,
VerificationResult` (.jsx); a module constant used by more than one of them moves to
`utils/` with `export`; `shared/hooks/useDebouncedValue.js` → `hooks/useDebouncedValue.js`;
`api.js` → `services/enrollment.service.js`. Tests: `src/pages/Enrollment.test.jsx` →
`pages/EnrollmentPage.test.jsx`; `EnrollmentSearch.test.jsx` → `pages/`.

**Batch J: proctoring (with clips folded in)**: `Proctoring.jsx` → `pages/ProctoringPage.jsx` +
`components/StartExam, LiveExam, PairedCameras`; its `time` and `EVENT_LABEL` go to a `utils/`
file only if more than one piece uses them; `CameraStation.jsx` → `pages/CameraStationPage.jsx` +
`components/Streaming.jsx`; `api.js` → `services/proctoring.service.js`;
`clips/ClipPlayer.jsx` → `components/Decision, ClipCell, ClipPanel, ReportClip` (.jsx) +
`hooks/useClipVideo.js`; `clips/FlagRow.jsx`, `clips/RecordingNotice.jsx` → `components/`;
`clips/clipApi.js` → `services/clips.service.js`; `clips/clipState.js` → `utils/clip-state.js`;
`clips/clips.css` → `proctoring/clips.css`. Tests: `src/pages/Proctoring.test.jsx` and
`ProctoringClips.test.jsx` → `pages/`; `clips/ClipPlayer.test.jsx` →
`components/ReportClip.test.jsx` (it tests `ReportClip`); `clips/clipApi.test.js` →
`services/clips.service.test.js`; `clips/clipState.test.js` → `utils/clip-state.test.js`.

**Batch K: reporting**: `Reports.jsx` → `pages/ReportsPage.jsx`; the other 13 component files →
`components/`; `EventTable` (exported from `StudentDetail.jsx`, used by `ExamReport.jsx`) →
`components/EventTable.jsx`; `useStatusFilter` was planned for `hooks/useStatusFilter.js` but
stays in `StatusFilter.jsx` (§6); `api.js` →
`services/reporting.service.js`; `filters.js`, `present.js`, `table.js` → `utils/`; `reports.css`
stays at the feature root. Tests: `src/pages/Reports.test.jsx` → `pages/ReportsPage.test.jsx`;
`ReportsWorkspace.test.jsx` → `components/`; the three helper tests → `utils/`.

**Batch L: root**: `deploy/nginx.conf` → `nginx.conf`.

Every moved file stays byte-identical except: import lines; the `export` keyword on a function or
constant that moves into its own file; and the four path strings listed in §4.

## 4. Path strings that move with the files
| Where | String | Batch |
|---|---|---|
| `index.html` | `/src/app/main.jsx` | A |
| `vite.config.js` | `setupFiles: ['./src/test/setup.js']`, `include: ['src/**/*.test.{js,jsx}']` | unchanged (both still true) |
| `eslint.config.js` | `src/**/*.{js,jsx}`, `src/**/*.test.{js,jsx}`, `src/test/**`, `e2e/**` | unchanged |
| `playwright.config.js` | `testDir: 'e2e'` | unchanged (the e2e specs import nothing from `src/`) |
| CSS | `@import './tokens.css'` in `global.css`; `import './clips.css'`, `import './reports.css'` | A (still valid), J, K |
| dynamic imports / lazy routes | none in the app | — |
| asset paths | none in `src/` (the logo is `marsad/public/images/logo.png`, served through `publicDir: '../public'`) | — |
| scripts | `package.json` scripts name no source path | — |
| Dockerfiles | none in Mrsad (deliberately: ARCHITECTURE.md §10.8) | — |
| docs | `frontend/README.md`; `marsad/CLAUDE.md` "Frontend rules"; `docs/ARCHITECTURE.md` §4; `README.md` (root); `docs/ARCHITECTURE_REFACTOR.md` Step 5 table (a dated record: a note is added, the record is not rewritten); `docs/PROGRESS.md` (history: a dated entry is added); `deploy/nginx.conf` mentions in ARCHITECTURE.md §10.4 and the READMEs | Step 4 |

## 5. Where Mrsad keeps a different shape (and why)

**Kept by a rule of the brief:**
- **Auth stays in `shared/auth/`, and `features/auth/` keeps `Home.jsx` and `AuthCallback.jsx` where
  they are.** In the reference auth is a feature (`features/auth/context`, `hooks/useAuth`) and the
  shell imports it. Here the header, the shell and every feature use `useAuth`, so a feature home
  would make `shared/` import a feature. Also, the brief forbids moving the handshake code: the SIS
  redirect (`Home.jsx` → `beginSisLogin`), the state nonce and the fragment (`sisLogin.js`,
  `AuthCallback.jsx`) and the token storage (`session.js`, `AuthContext.jsx`).
- **The camera and socket code stays shared** (`shared/api/ws.js`, `shared/hooks/useCamera.js`,
  `useCameraStream.js`). The reference keeps its socket in `features/realtime/`, imported by other
  features; here attendance, proctoring and the room camera all use it, and a feature may not
  import another's internals.
- **`shared/hooks/` exists** (the reference has no shared hooks): `useCamera`, `useCameraStream` and
  `useTheme` are used by more than one feature or by the shell.
- **JavaScript, not TypeScript** (R14): the brief keeps JS/JSX, so there are no `types/` folders and
  no `tsconfig.json`; import specifiers keep their `.js`/`.jsx` extensions, which plain ESM needs
  (the reference omits them because TypeScript's bundler resolution adds them).
- **Default exports stay** (R11): page components are `export default function Attendance()`.
  Switching to named exports, or renaming `Attendance` to `AttendancePage` inside the file, edits
  file contents; the files are renamed, the functions are not.
- **No new files the reference has but Mrsad does not need**: no `Dockerfile`, `.dockerignore`,
  frontend `.gitignore` or `tsconfig.json` (new configuration is a new feature;
  `marsad/.gitignore` already covers the frontend).

**Kept because adopting the reference would change behaviour or rewrite logic:**
- **Routing and guards.** The reference wraps each route in `<ProtectedRoute allowedRoles>`, which
  *redirects* the wrong role. Mrsad's `Shell` layout route redirects anonymous and admin sessions,
  and each page shows a role-specific message instead of redirecting (a student on `/enrollment`
  sees "only directors…"). Rewriting that is a behaviour change; `App.jsx` keeps its route map and
  layout-route composition.
- **Styles.** The reference has one `App.css`. Mrsad's `global.css` becomes `App.css` and keeps
  importing `tokens.css`; `reports.css` and `clips.css` stay beside their features, because
  merging them into one file would change the order of rules in the built CSS.
- **Read hooks stay in the service files.** The reference keeps hooks in `hooks/`, one per file.
  Mrsad's `api.js` files hold ~35 TanStack Query hooks next to the write functions, sharing private
  helpers (`useGet`, `toQueryString`) and query keys; splitting them needs new exports and turns 9
  files into ~45. They move whole to `services/<feature>.service.js`.
- **Private child components stay in component files** (R5's exception): `DataTable.jsx`,
  `StudentDetail.jsx`, `ExamReport.jsx`, `OverviewTab.jsx`, `MatrixTab.jsx`, `SessionsTab.jsx`
  keep the small components only they render. Only exported components and hooks get their own files.

### Needs your decision
1. **Three feature-to-feature imports** (all there before this work): dashboard → automation
   (`DropPrompts`), attendance → dashboard (`TODAY_KEY`), reporting → proctoring (`ReportClip`, the
   clip hooks). The brief allows only a public index or `shared/`, but the reference uses no
   barrels and the brief says to add them only if it does. Options: (a) leave them (the plan's
   default); (b) a one-file `index.js` per exporting feature; (c) move `DropPrompts` and the clip
   player into `shared/`, but they call their features' services, so `shared/` would import
   a feature.
2. **`AuthCallback.jsx` and `Home.jsx` into `features/auth/pages/` as `AuthCallbackPage.jsx` and
   `HomePage.jsx`**: a pure move with only import lines changed, which the reference's layout wants
   and the brief's handshake rule currently forbids.
3. **Named exports and `<Name>Page` function names** inside the page files (R11).
4. **Splitting the read hooks out of the service files** into `hooks/` (see above).
5. **`frontend/docs/dashboard_design_reference.png`**: the design reference image the docs link to.
   The reference keeps images in the repo's top-level `docs/images/`; moving it would follow that.
6. **`steps_frontend.md` and `authenticationFlow.md` at the repo root** describe the old frontend
   paths (`src/auth/`, `src/pages/`). They are dated documents, so they are not edited here.
7. **`useStatusFilter` into `features/reporting/hooks/useStatusFilter.js`** (R6). Moved out of
   `StatusFilter.jsx`, the `// eslint-disable-next-line react-refresh/only-export-components` line
   above it no longer has anything to silence, and ESLint reports it as an unused directive. The
   move needs that line deleted (a content change), so it was undone and waits for you.
8. **Exported names nothing imports** (a hint, not dead code: each is used inside its own
   module): `SEARCH_PAGE`, `SECTIONS_KEY`, `searchPath` (enrollment service), `CLIP_CHUNK_BYTES`
   (clips service), `EVENT_LABEL` (reporting `utils/present.js`), `SIS_LOGIN_URL` (`sisLogin.js`,
   the handshake). Dropping the `export` keyword is a content change; left as they are.

## 6. How it went (2026-10-26)
Twelve batches, A to L, in the order of §3, each through the full gate of §7, all passed with the
baseline's counts and ids (Vitest 235, e2e 19 + 6). The batch tooling and every gate's output are
kept outside the repo in `C:\Users\zoro\mrsad_snapshots\` (`tools/`, `batches/A` … `batches/L`),
and each batch's originals are in `marsad/_cleanup_trash/frontend/` with a MANIFEST line.

Decided while doing it:
- **Splits** moved whole declarations with the comment above them; `export` was added only to a
  declaration another file imports. A module constant went with the one component that uses it
  (enrollment's `MIN_PHOTOS`, `MAX_PHOTOS` and `DUPLICATE_CODES` with `StudentEnrollment`,
  `MAX_SEARCH_LENGTH` with `StudentSearch`, `DUPLICATE_TITLES` with `DuplicateNotice`; proctoring's
  `EVENT_LABEL` with `LiveExam`). Proctoring's `time` helper, used by the page and by `LiveExam`,
  went to `utils/proctoring-format.js`.
- **`ClipPlayer.jsx`** became `components/ClipPanel.jsx` (it keeps the module comment and the
  `clips.css` import), and its other exports their own files; their importers were re-pointed.
- **`useStatusFilter`** stays where it was (needs your decision, item 7).
- **Step 3 (cleanup)** found nothing to remove: every source file is reached from `main.jsx` or a
  test, every dependency is used (the four that no file imports are the test environment `jsdom`,
  the CLIs `eslint` and `vite`, React Testing Library's peer `@testing-library/dom`, and
  `@testing-library/jest-dom`, which `src/test/setup.js` imports), and no stray file was found.

## 7. Verification for every batch
1. `npm run lint` clean; `npm test`: 235 tests, the same names, every one passing. The test ids
   map old path → new path; a diff of every moved test file shows only import lines changed.
2. `npm run build`: the same set of outputs (HTML, one JS bundle, one CSS file, the fonts, the
   logo). Hashes may change (module order), sizes are compared.
3. Both Playwright suites (Mrsad: full chain + security, 19; SIS: 6) on a fresh throwaway stack,
   outside Mon/Fri 07:00–09:35 and Tue/Thu 10:00–12:35 (the seeded classes overlap the chain).
4. If anything fails: the batch is moved back from `_cleanup_trash/` at once, and the failure is
   reported before any retry.
