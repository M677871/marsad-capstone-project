# Mrsad frontend rebuild guide

This guide is a reconstruction plan for a **new** project at
`marsad-frontend-rebuild/`. It is based on a read-only inspection of
`marsad/frontend`; it does not ask you to copy, edit, rename, or delete anything in the
original project.

The goal is not merely to reproduce the screens. The order below is deliberate: each step
introduces the smallest useful React concept, gives it a testable boundary, and then composes
it into the next feature. Implement the steps in order, but keep the original reference files
open while writing the new files.

## 1. Scope and inspection record

### Source of truth

The inspected application is a React 19 + Vite 8 dashboard. It uses React Router 7,
TanStack Query 5, plain CSS, Vitest + React Testing Library, ESLint, and Playwright.
The frontend calls the Mrsad API; it does **not** call the SIS directly. SIS login is a
browser redirect to the SIS hosted login page followed by a callback fragment.

The application is complete according to `marsad/docs/PROGRESS.md`, with the exception that
evidence-clip retention defaults still await university sign-off. That is a product uncertainty,
not a missing frontend implementation: the UI reads the policy from the API.

### Inspection ledger

| Area | Status | What was inspected |
|---|---|---|
| Root configuration | Fully inspected | `package.json`, `index.html`, `vite.config.js`, `eslint.config.js`, `playwright.config.js`, `.env.example`, `README.md` |
| Application entry and routes | Fully inspected | `src/app/main.jsx`, `src/app/App.jsx` |
| Shared API, auth, sockets, hooks, layout, UI | Fully inspected | Every production module in `src/shared/` |
| Auth, dashboard, attendance, enrollment, admin, automation, help, proctoring | Fully inspected | Every production module in those feature folders |
| Reporting and clips | Fully inspected | Every production module in `src/features/reporting/` and `src/features/proctoring/clips/` |
| CSS | Fully inspected | `tokens.css`, `global.css`, `reports.css`, `clips.css` |
| Unit/integration tests | Inventoried and contract-relevant tests inspected | Test names, fixtures, characterization tests, reporting pure-function tests, clip tests, camera-stream tests |
| Browser E2E support | Fully inspected | `e2e/env.js`, `e2e/support.js`, Playwright configuration, deployment nginx configuration |

The test suite contains additional page-specific tests under `src/pages/` and
`src/components/`, even though production pages live under `src/features/`. Preserve those
test locations in the rebuild if you want the same test organization. Any exact fixture shape
that is not stated below should be taken from the corresponding reference test or API response;
do not invent a response contract.

## 2. Proposed destination and architecture

Create a new sibling folder:

```text
marsad-frontend-rebuild/
├── package.json
├── index.html
├── vite.config.js
├── eslint.config.js
├── playwright.config.js
├── .env.example
├── public/                  # configure Vite to use ../marsad/public if you intentionally share it
├── src/
│   ├── app/
│   ├── shared/
│   │   ├── api/
│   │   ├── auth/
│   │   ├── hooks/
│   │   ├── layout/
│   │   ├── styles/
│   │   └── ui/
│   ├── features/
│   │   ├── auth/
│   │   ├── admin/
│   │   ├── dashboard/
│   │   ├── attendance/
│   │   ├── enrollment/
│   │   ├── automation/
│   │   ├── proctoring/
│   │   │   └── clips/
│   │   ├── reporting/
│   │   └── help/
│   └── test/
├── e2e/
└── deploy/
```

The dependency rule is important:

* `src/app/` imports shared modules and feature pages.
* `src/shared/` imports no feature.
* Each feature keeps its page and `api.js` together.
* Feature `api.js` files own API reads and plain write functions.
* Pages own `useMutation` calls and mutation callbacks.
* Reporting helpers (`filters.js`, `table.js`, `present.js`) are pure modules with no React
  dependency.

## 3. Execution flow to understand before coding

1. `index.html` creates `#root` and loads `src/app/main.jsx`.
2. `main.jsx` creates one TanStack Query client, then nests:
   `StrictMode → BrowserRouter → QueryClientProvider → AuthProvider → App`.
3. `AuthProvider` restores a tab-local session from `sessionStorage`.
4. `App` selects a route:
   * public home and SIS callback;
   * unauthenticated paired-camera route;
   * separate platform-admin login and console;
   * university routes inside `Shell`.
5. `Shell` redirects anonymous users to `/`, redirects admin sessions to `/admin`, loads a
   verified SIS profile through `/api/me`, and only then renders `Header`, `Outlet`, and `Footer`.
6. A feature page calls a query hook from its `api.js`.
7. The hook obtains the authenticated `request` function from `useAuth`.
8. TanStack Query caches the response under a feature-specific query key.
9. User writes run through a page-owned mutation. On success, the page invalidates the exact
   affected query keys.
10. Attendance and exam pages additionally open `/ws/events` for refresh notifications and
    `/ws/camera` for JPEG frame processing.
11. The backend remains authoritative for role scope, final attendance, SIS writes, and
    proctoring review permissions.

## 4. Dependency map

```text
main.jsx
  ├─ global.css
  ├─ BrowserRouter
  ├─ QueryClientProvider
  └─ AuthProvider
       └─ App.jsx
            ├─ Home / AuthCallback / AdminLogin / CameraStation
            └─ Shell
                 ├─ Header ─ branding query ─ api client ─ AuthContext
                 ├─ feature page
                 └─ Footer

AuthContext
  ├─ session.js
  ├─ sisLogin.js
  └─ client.js

Camera features
  ├─ useCamera
  ├─ useCameraStream
  └─ ws.js

Reporting
  ├─ filters.js + table.js + present.js
  ├─ reporting/api.js
  ├─ DataTable / FilterBar / Tabs
  └─ Overview / Matrix / Students / Exams / Sessions
       ├─ StudentDetail
       ├─ ExamReport
       └─ proctoring/clips
```

## 5. Build and validation phases

Use a small verification loop after every step:

```text
write one module → render or call it → run its focused test → inspect the browser behavior
```

Do not move to the next phase until the previous phase has a working build and its focused
tests pass.

---

# Phase 0 — Create the learning project

## Step 1 — Create the new Vite project and scripts

* **New file:** `marsad-frontend-rebuild/package.json`
* **Reference:** `marsad/frontend/package.json`
* **Implement:** scripts `dev`, `build`, `preview`, `test`, `test:watch`, `lint`, `e2e`;
  dependencies React, React DOM, React Router, TanStack Query, Jost; development dependencies
  Vite, the React plugin, Vitest, Testing Library, ESLint, and Playwright.
* **Prerequisites:** Node `>=22.12`.
* **How it works:** `type: module` enables ESM imports. Keep versions aligned first; only
  upgrade deliberately after parity exists.
* **React lesson:** dependencies are runtime capabilities; a component is not available merely
  because it is installed—you still need to import it.
* **Verify:** `npm install`, `npm run build`, `npm run lint`, and `npm test` (the new project
  may have no tests yet).

## Step 2 — Add HTML, environment, and Vite configuration

* **New files:** `index.html`, `.env.example`, `vite.config.js`, `eslint.config.js`,
  `playwright.config.js`
* **References:** same paths under `marsad/frontend/`
* **Implement:** root element and module entry; `VITE_MRSAD_API_URL`,
  `VITE_SIS_LOGIN_URL`, optional `VITE_AUTH_CALLBACK_URL`; Vite port `5174`, `publicDir`
  behavior, security headers, jsdom setup, and Playwright base URL.
* **Prerequisites:** Step 1.
* **How it works:** Vite substitutes `VITE_*` variables at build time; the browser cannot read
  server-only secrets. Client-side routes need an SPA fallback in production.
* **Verify:** `npm run dev` serves the new folder on `http://localhost:5174`; visit the page
  and confirm the root mounts. Do not point the new app at a secret-bearing environment file.

# Phase 1 — Runtime shell and React providers

## Step 3 — Implement `src/app/main.jsx`

* **Reference:** `marsad/frontend/src/app/main.jsx`
* **Implement:** the `QueryClient` with `retry: false` and `refetchOnWindowFocus: false`;
  `createRoot`; `StrictMode`, `BrowserRouter`, `QueryClientProvider`, `AuthProvider`; import
  `global.css`.
* **Prerequisites:** Step 2; create placeholder `App.jsx` and `AuthProvider`.
* **How it works:** providers expose state through React context. The provider order matters:
  pages need both routing and query/auth context.
* **React lesson:** context avoids passing the client and session through every component;
  `StrictMode` deliberately exposes impure effects during development.
* **Verify:** render a placeholder heading, then confirm a second mount in StrictMode does not
  duplicate side effects.

## Step 4 — Implement the shared UI primitives

* **New file:** `src/shared/ui/Pieces.jsx`
* **Reference:** `marsad/frontend/src/shared/ui/Pieces.jsx`
* **Implement:** `SectionLabel`, `Card`, `StatusPill`, `ErrorMessage`.
* **Prerequisites:** Step 3.
* **How it works:** these components only translate props into accessible markup. `ErrorMessage`
  renders `error.message` and structured `error.details` when details are an array.
* **React lesson:** `children`, prop spreading, conditional rendering, and stable list keys.
* **Verify:** render success/neutral/danger pills and an error with details; assert `role="alert"`
  and that no error renders when `error` is null.

## Step 5 — Implement theme and base styles

* **New files:** `src/shared/styles/tokens.css`, `src/shared/styles/global.css`
* **References:** same files under `marsad/frontend/src/shared/styles/`
* **Implement:** CSS variables for light/dark themes, typography, controls, cards, header,
  footer, forms, camera, tables, responsive breakpoints, admin surface, help, and enrollment
  styles. Preserve the design-token names used by the components.
* **Prerequisites:** Steps 2–4.
* **How it works:** `data-theme` on `<html>` changes variables without remounting React.
  Responsive rules put the five-item nav on its own horizontal row below 900px.
* **React lesson:** styling is a separate rendering concern; class names are the contract between
  JSX and CSS.
* **Verify:** inspect light/dark mode, 360px, 760px, and 900px widths. Check focus outlines,
  table overflow, and that status meaning is not conveyed by color alone.

## Step 6 — Implement `useTheme` and `ThemeToggle`

* **New files:** `src/shared/hooks/useTheme.js`, `src/shared/layout/ThemeToggle.jsx`
* **References:** same paths under `marsad/frontend/src/`
* **Implement:** `initialTheme`, the `useTheme` return value `{ theme, toggle }`, and the
  button that announces the mode it will switch to.
* **Prerequisites:** Step 5.
* **How it works:** read `localStorage` first, then `matchMedia`; use `useLayoutEffect` to set
  `document.documentElement.dataset.theme` before paint; remember the selection when possible.
* **React lesson:** `useState` stores UI state, `useLayoutEffect` is for pre-paint DOM
  synchronization, and `useCallback` keeps the toggle identity stable.
* **Verify:** toggle twice, reload, test OS fallback with missing storage, and assert the ARIA
  label changes.

# Phase 2 — Authentication and navigation boundary

## Step 7 — Implement `src/shared/api/client.js`

* **Reference:** `marsad/frontend/src/shared/api/client.js`
* **Implement:** `API_URL`, `ApiError`, `apiRequest`.
* **Prerequisites:** Step 2.
* **How it works:** send JSON only when `body` exists; send `FormData` without setting
  `Content-Type`; attach `Authorization: Bearer <token>`; preserve abort errors; convert network
  errors and the API's `{ error: { code, message, details } }` contract into `ApiError`; handle
  204 and non-JSON responses.
* **React lesson:** keep transport policy below components so pages can focus on state and UI.
* **Verify:** mock `fetch` for JSON, FormData, 204, 401, malformed JSON, network failure, and
  `AbortError`. Assert the token is in a header, never a URL.

## Step 8 — Implement session storage and SIS login handshake

* **New files:** `src/shared/auth/session.js`, `src/shared/auth/sisLogin.js`
* **References:** same paths under `marsad/frontend/src/shared/auth/`
* **Implement:** `loadSession`, `saveSession`, `clearSession`, `SIS_LOGIN_URL`, `callbackUrl`,
  `newState`, `beginSisLogin`, `completeSisLogin`, `evaluateCallback`, `stripFragment`.
* **Prerequisites:** Step 7.
* **How it works:** only `kind: 'sis'` or `kind: 'admin'` sessions are accepted. A random
  nonce is stored in `sessionStorage`, sent as a query parameter, and checked against the
  callback fragment. The nonce is consumed even on failure, and the fragment is removed.
  `lastVerdict` makes repeated evaluation of one hash idempotent under StrictMode.
* **React lesson:** browser navigation is an external side effect; keep it in a small module
  rather than hiding it inside a component.
* **Verify:** test valid, missing, replayed, and mismatched state; assert the token is not in
  the final address bar or history.

## Step 9 — Implement auth context and provider

* **New files:** `src/shared/auth/context.js`, `src/shared/auth/AuthContext.jsx`
* **References:** same paths under `marsad/frontend/src/shared/auth/`
* **Implement:** `AuthContext`, `useAuth`, and `AuthProvider` including `signOut`,
  `/api/me` loading for SIS sessions, `signInWithSisToken`, `signInAsAdmin`, authenticated
  `request`, and the derived `status`, `kind`, `token`, `me`, and `loadError`.
* **Prerequisites:** Steps 7–8.
* **How it works:** `/api/me` is the authority for SIS role/profile. A 401 clears the session;
  other failures remain visible as `loadError`. The admin token never requests `/api/me`.
* **React lesson:** effects synchronize session changes to the API; `useMemo` exposes one
  coherent context value; `useCallback` prevents consumers from seeing a new function every
  render.
* **Verify:** anonymous, SIS loading/ready/error/401, admin, sign-in, sign-out, and request
  error cases. Confirm an admin session cannot render a university page.

## Step 10 — Implement layout components

* **New files:** `BrandLogo.jsx`, `Footer.jsx`, `Header.jsx`, `LoginLayout.jsx`, `NotFound.jsx`,
  `Shell.jsx`, `UserMenu.jsx`
* **Reference:** same files under `marsad/frontend/src/shared/layout/`
* **Implement exact functions/components:** `BrandLogo`, `Footer`, `Header`, `LoginLayout`,
  `NotFound`, `Shell`, `UserMenu`, and private `initials`.
* **Prerequisites:** Steps 5–9.
* **How it works:** `Header` fetches `/api/branding`, always renders exactly five nav links,
  and places director/instructor tools in the user menu. `Shell` gates routes and renders the
  loading/error states. `UserMenu` closes on outside pointer, Escape, and focus leaving.
* **React lesson:** `Outlet` composes nested routes; `NavLink` derives active navigation;
  refs connect DOM focus and outside-click behavior without storing DOM nodes in state.
* **Verify:** test five nav items, live logo, role-specific menu, student identity-only view,
  keyboard Escape, outside click, loading, API failure, anonymous redirect, and admin redirect.

## Step 11 — Implement `src/app/App.jsx`

* **Reference:** `marsad/frontend/src/app/App.jsx`
* **Implement:** `App` and its routes: `/`, `/auth/callback`, `/camera`, `/admin/login`,
  `/admin`, nested `/dashboard`, `/attendance`, `/enrollment`, `/course-settings`,
  `/notifications`, `/proctoring`, `/reports`, `/help`, redirect `/home`, and wildcard 404.
* **Prerequisites:** Step 10; placeholder pages can be used temporarily.
* **How it works:** camera and admin surfaces intentionally sit outside `Shell`; university
  pages use the shell.
* **React lesson:** route elements are declarative component composition; redirects preserve
  navigation policy without putting route logic in every page.
* **Verify:** use a `MemoryRouter` to render every path and assert the expected boundary.

# Phase 3 — Public and admin surfaces

## Step 12 — Implement SIS home and callback

* **New files:** `src/features/auth/Home.jsx`, `src/features/auth/AuthCallback.jsx`
* **References:** same paths under `marsad/frontend/src/features/auth/`
* **Implement:** `Home`, `AuthCallback`.
* **Prerequisites:** Steps 8–11.
* **How it works:** home exposes exactly two login actions (theme toggle is not a login).
  Callback calls `completeSisLogin` once, strips the fragment, stores a valid SIS token, and
  navigates to `/dashboard`.
* **React lesson:** `useMemo` prevents repeated parsing, `useEffect` performs the post-render
  session/navigation side effect, and `Navigate` handles already-authenticated users.
* **Verify:** exact two login buttons, redirect URL/state, valid callback, forged callback, and
  token removal.

## Step 13 — Implement platform-admin login and API

* **New files:** `src/features/admin/api.js`, `src/features/admin/AdminLogin.jsx`
* **References:** same paths under `marsad/frontend/src/features/admin/`
* **Implement:** `UNIVERSITIES_KEY`, `useUniversities` later; for now implement
  `AdminLogin.submit`, controlled email/password fields, error reset, pending state, and
  `signInAsAdmin`.
* **Prerequisites:** Steps 7–12.
* **How it works:** POST `/api/admin/auth/login`, clear the password on failure, and navigate
  only after success.
* **React lesson:** controlled inputs make React the source of truth; mutation pending state
  prevents duplicate submissions.
* **Verify:** required fields, disabled submit while pending, password clearing after error, and
  no university navigation.

## Step 14 — Implement admin console and API functions

* **New files:** `src/features/admin/api.js`, `src/features/admin/AdminConsole.jsx`
* **Reference:** same files under `marsad/frontend/src/features/admin/`
* **Implement:** `useUniversities`, `onboardUniversity`, `syncUniversity`,
  `setUniversityActive`, `when`, `AdminConsole`, and its three mutations.
* **Prerequisites:** Step 13.
* **How it works:** list `/api/admin/universities`; POST onboarding with
  `sis_university_id` and IANA timezone; POST sync; PATCH active status; invalidate
  `UNIVERSITIES_KEY` after writes.
* **React lesson:** a mutation is a state machine (`isPending`, success, error); query
  invalidation is safer than manually guessing the updated row.
* **Verify:** render a separate admin header with no Main nav, onboard, sync, activate/deactivate,
  error display, and sign-out redirect.

# Phase 4 — Dashboard, sections, and attendance

## Step 15 — Implement visible sections and dashboard

* **New files:** `src/shared/api/sections.js`, `src/features/dashboard/api.js`,
  `src/features/dashboard/Dashboard.jsx`
* **Reference:** same files under `marsad/frontend/src/`
* **Implement:** `useVisibleSections`, `TODAY_KEY`, `useToday`, `greeting`, `displayName`,
  `SessionCard`, and `Dashboard`.
* **Prerequisites:** Steps 7–10; `DropPrompts` may initially be a placeholder.
* **How it works:** `/api/dashboard/today` refetches every minute and shows only not-yet-ended
  sessions. `SessionCard` formats course, sections, rooms, instructor, and ad-hoc source.
* **React lesson:** derived display values should be calculated during render; avoid effects for
  values that can be derived from props/query data.
* **Verify:** morning/afternoon/evening greeting, empty dashboard, session card, query error,
  and refetch interval.

## Step 16 — Implement attendance API hooks and pure attendance page

* **New files:** `src/features/attendance/api.js`, `src/features/attendance/Attendance.jsx`
* **Reference:** same files under `marsad/frontend/src/features/attendance/`
* **Implement:** keys; `useCurrentSession`, `useAdhocSessions`, `usePendingFinalization`,
  `useAttendanceSession`; `startAttendanceSession`, `createAdhocSession`,
  `deleteAdhocSession`, `endAttendanceSession`, `finalizeAttendanceSession`, `overrideRecord`,
  `confirmRecord`, `answerSuggestion`; `Attendance`, `ExtraSessions`, `PendingFinalization`.
* **Prerequisites:** Step 15; a temporary `LiveAttendance` placeholder is acceptable.
* **How it works:** current session is detected by backend time/schedule; there is no course
  picker. Ad-hoc sessions invalidate attendance and dashboard keys. Ended sessions remain
  pending until explicitly finalized.
* **React lesson:** keep server reads in hooks, local form fields in state, and writes in page
  mutations. `enabled` prevents student pages from requesting teaching-only data.
* **Verify:** student explanation, no current session, current session card, start mutation,
  ad-hoc create/delete, pending finalization, and exact invalidations.

## Step 17 — Implement camera capture primitives

* **New file:** `src/shared/hooks/useCamera.js`
* **Reference:** same file under `marsad/frontend/src/shared/hooks/`
* **Implement:** `useCamera` with `videoRef`, `streamRef`, state/error, `start`, `stop`,
  `capture`, cleanup effect.
* **Prerequisites:** Step 5.
* **How it works:** call `getUserMedia` with ideal dimensions and no audio; attach the stream to
  the video; capture the current frame into a canvas JPEG Blob; stop every track on stop/unmount.
* **React lesson:** `useRef` holds mutable non-render state; effects own resource cleanup;
  asynchronous browser APIs need explicit error states.
* **Verify:** unsupported browser, permission denied, successful start, JPEG capture, stop, and
  unmount track cleanup.

## Step 18 — Implement WebSocket transport

* **New file:** `src/shared/api/ws.js`
* **Reference:** same file under `marsad/frontend/src/shared/api/`
* **Implement:** `WS_URL`, `openEventStream`, `openCameraStream`.
* **Prerequisites:** Step 7 and Step 17.
* **How it works:** event socket authenticates in the first message and reconnects with capped
  exponential backoff. Camera socket authenticates/binds or sends a camera code, sends one JPEG
  only after the prior `ack`, and stops on server close/error.
* **React lesson:** this is an imperative subscription API; return an unsubscribe function so an
  effect can clean it up.
* **Verify:** fake sockets for auth order, bind order, ack-gated frames, reconnect delays,
  camera-code mode, status callbacks, close cleanup, and “token never in URL”.

## Step 19 — Implement the shared camera-stream hook

* **New file:** `src/shared/hooks/useCameraStream.js`
* **Reference:** same file under `marsad/frontend/src/shared/hooks/`
* **Implement:** `useCameraStream`, `startStreaming`, `stopStreaming`.
* **Prerequisites:** Steps 17–18.
* **How it works:** compose `useCamera` with `openCameraStream`; start the webcam, open the
  socket, pass `capture`, forward acknowledgements, and stop both resources together.
* **React lesson:** custom hooks compose lifecycle and stateful behavior without duplicating it
  in three pages.
* **Verify:** use the existing camera-stream characterization scenarios: attendance, exam, and
  paired station must handshake before any frame, react to ack, pause cleanly, stop on session
  close, and clean up on unmount.

## Step 20 — Implement live attendance

* **New file:** `src/features/attendance/LiveAttendance.jsx`
* **Reference:** same path under `marsad/frontend/src/features/attendance/`
* **Implement:** `LiveAttendance` and its refresh callback/mutations for end, finalize, override,
  confirm, and suggestion decisions.
* **Prerequisites:** Steps 16 and 19.
* **How it works:** query `/api/attendance/sessions/:id`; subscribe to event updates; start the
  shared camera stream; show present, review suggestions, not-seen roster, and finalization.
  AI marks remain drafts until instructor confirmation/finalization.
* **React lesson:** multiple independent effects can share one query cache; callbacks should
  invalidate rather than duplicate server state locally.
* **Verify:** loading/error, camera status, ack text, AI unreviewed/confirmed display, twin
  suggestion wording, manual present/absent overrides, end, finalize, and cleanup.

# Phase 5 — Director enrollment and automation

## Step 21 — Implement enrollment data access and search

* **New file:** `src/features/enrollment/api.js`
* **Reference:** same path under `marsad/frontend/src/features/enrollment/`
* **Implement:** keys/constants; `useEnrollmentStudents`, `searchPath`, `useStudentSearch`,
  `useEnrollmentSections`, `enrollFaces`, `verifyFace`, `deleteFaces`.
* **Prerequisites:** Steps 7 and 9.
* **How it works:** search uses `URLSearchParams`, 50-row pages, React Query abort signals,
  `keepPreviousData`, and `getNextPageParam`; photos use multipart FormData.
* **React lesson:** query keys must include every input that changes the response; an AbortSignal
  prevents stale search work from winning.
* **Verify:** exact query strings, paging, abort behavior, multipart filenames/fields, and
  invalidation key placement.

## Step 22 — Implement enrollment page

* **New file:** `src/features/enrollment/Enrollment.jsx`
* **Reference:** same path under `marsad/frontend/src/features/enrollment/`
* **Implement:** `Enrollment`, `StudentSearch`, `SectionOptions`, `StudentSelect`,
  `SearchResults`, `StudentEnrollment`, `DuplicateNotice`, `VerificationResult`; constants
  `MIN_PHOTOS`, `MAX_PHOTOS`, `SEARCH_DELAY_MS`, `MAX_SEARCH_LENGTH`, `DUPLICATE_CODES`.
* **Prerequisites:** Steps 17 and 21.
* **How it works:** director-only page; debounced server search; pinned selected student;
  camera/file photos with object URLs; revoke URLs on removal/unmount; enroll 3–5 photos;
  handle duplicate tiers and twin confirmation; verify and delete enrollment.
* **React lesson:** keying `StudentEnrollment` by student ID intentionally resets a per-student
  workflow; object URLs are resources and must be revoked.
* **Verify:** role gate, search debounce/clear, selection preservation, 3-photo minimum,
  max-photo limit, file/camera thumbnails, duplicate branches, reason validation, verification
  outcomes, deletion, and cleanup.

## Step 23 — Implement automation API and course settings

* **New files:** `src/features/automation/api.js`, `src/features/automation/CourseSettings.jsx`
* **Reference:** same paths under `marsad/frontend/src/features/automation/`
* **Implement:** `automationConfigKey`, `DROP_PROMPTS_KEY`, `NOTIFICATIONS_KEY`,
  `useAutomationConfig`, `saveAutomationConfig`, `useDropPrompts`,
  `answerDropPrompt`, `useNotifications`, `useNotificationChannels`, `CourseSettings`,
  `CourseAutomationForm`.
* **Prerequisites:** Steps 9 and 15.
* **How it works:** directors select a unique course derived from visible sections, edit warning,
  drop, and re-ask thresholds, and save with a PUT. The form derives initial values from query
  data instead of synchronizing them with an effect.
* **React lesson:** derived state avoids effect loops; controlled number inputs convert strings
  to numbers before mutation.
* **Verify:** director-only query enabling, course deduplication, defaults, save success/error,
  cache invalidation, and threshold explanation.

## Step 24 — Implement drop prompts and notifications

* **New files:** `src/features/automation/DropPrompts.jsx`,
  `src/features/automation/Notifications.jsx`
* **Reference:** same paths under `marsad/frontend/src/features/automation/`
* **Implement:** `byCourse`, `DropPrompts`, `LABEL`, `when`, `Notifications`.
* **Prerequisites:** Step 23.
* **How it works:** prompts are grouped by course, remain in-platform, and send decisions to
  the server. The server performs SIS-first dropping. Notifications display sent/failed status
  and channel configuration; no success-shaped fallback is allowed.
* **React lesson:** mutation callbacks can invalidate several related queries; conditionally
  enabled hooks protect roles from unnecessary API calls.
* **Verify:** grouped prompt rendering, Yes/No pending state, SIS failure message, notification
  channel warning, sent/failed rows, and student-facing explanation.

# Phase 6 — Proctoring and evidence clips

## Step 25 — Implement proctoring API

* **New file:** `src/features/proctoring/api.js`
* **Reference:** same path under `marsad/frontend/src/features/proctoring/`
* **Implement:** keys, `useRunningExams`, `useExamsAwaitingReview`, `useExam`,
  `useCameraCodes`, `startExam`, `closeGraceWindow`, `endExam`, `reviewEvent`,
  `issueCameraCode`, `pairCamera`.
* **Prerequisites:** Steps 7, 9, and 18.
* **How it works:** signed-in reads use `request`; pairing is the deliberate public
  `/api/exams/pair` call with the code as credential.
* **React lesson:** keep the public pairing exception explicit rather than weakening global auth.
* **Verify:** query enablement, polling intervals, exact endpoints and method/body shapes.

## Step 26 — Implement live proctoring and paired camera station

* **New files:** `src/features/proctoring/Proctoring.jsx`,
  `src/features/proctoring/CameraStation.jsx`
* **Reference:** same paths under `marsad/frontend/src/features/proctoring/`
* **Implement:** `EVENT_LABEL`, `time`, `Proctoring`, `StartExam`, `LiveExam`, `PairedCameras`,
  `CameraStation`, `Streaming`.
* **Prerequisites:** Steps 19 and 25.
* **How it works:** instructors/directors start multi-section exams, set duration/grace, monitor
  pre-attendance and seat flags, settle/end, review events, issue one-use camera codes, and
  pair a room camera. The station exposes no roster, names, or events.
* **React lesson:** split a long feature into stateful subcomponents at lifecycle boundaries;
  `Set` is useful for membership checks such as seated student IDs.
* **Verify:** student read-only message; start validation; event refresh; pre-attendance vs
  monitoring labels; grace close/end; review; camera code shown once; station pairing,
  streaming, unpairing, and exam-closed behavior.

## Step 27 — Implement clip state and clip API

* **New files:** `src/features/proctoring/clips/clipState.js`,
  `src/features/proctoring/clips/clipApi.js`
* **References:** same paths under `marsad/frontend/src/features/proctoring/clips/`
* **Implement:** `secondsLabel`, `clipView`, `markerPercent`, `keptUntil`, `streamPath`,
  `totalFromContentRange`, `recordingNotice`; `errorFrom`, `fetchClipBlob`,
  `useClipPolicy`, `useClip`, `useReviewFlag`, `useFlagIncident`.
* **Prerequisites:** Steps 7 and 9.
* **How it works:** clip metadata is fetched only on demand. Video bytes use authenticated
  byte-range requests, are joined into an in-memory Blob, and are never put in a shareable URL.
  Clip states include none, withheld, processing, failed, expired, and ready.
* **React lesson:** pure functions make product wording/arithmetic easy to test; Blob URLs need
  explicit lifecycle cleanup.
* **Verify:** all clip states, marker clamping, date/seconds formatting, policy wording, range
  requests, `Content-Range`, token header, error conversion, and no token in URL.

## Step 28 — Implement clip UI and CSS

* **New files:** `ClipPlayer.jsx`, `FlagRow.jsx`, `RecordingNotice.jsx`, `clips.css`
* **References:** same paths under `marsad/frontend/src/features/proctoring/clips/`
* **Implement:** `Decision`, `ClipCell`, private `useClipVideo`, `ClipPanel`, `ReportClip`,
  `FlagRow`, `RecordingNotice`.
* **Prerequisites:** Step 27.
* **How it works:** a row shows clip availability; opening fetches metadata/video lazily;
  `ClipPanel` marks the flagged moment and offers a jump button; decisions remain beside the
  evidence. `URL.revokeObjectURL` runs on cleanup.
* **React lesson:** lazy queries reduce data exposure and network work; `useRef` controls a
  media element; conditional children can own their own resource lifecycle.
* **Verify:** no request before opening, ready playback, withheld access, no-clip/error state,
  confirm/dismiss permissions, marker/progress, keyboard focus, and responsive clip layout.

# Phase 7 — Reporting foundation and workspace

## Step 29 — Implement reporting pure helpers

* **New files:** `src/features/reporting/filters.js`, `table.js`, `present.js`,
  `StatusFilter.jsx`
* **References:** same paths under `marsad/frontend/src/features/reporting/`
* **Implement:** all exported constants/functions:
  `TABS`, `readFilters`, `readTab`, `withChanges`, `apiFilters`, `hasScope`,
  `dateRangeProblem`, `toQueryString`; `PAGE_SIZES`, `initialTable`, `nextSort`, `ariaSort`,
  `withSearch`, `withPageSize`, `withPage`, `toggleColumn`, `visibleColumns`, `tableQuery`,
  `exportQuery`, `pageCount`, `rangeLabel`; all presentation maps and functions including
  `percent`, `when`, `onlyTime`, `shortDate`, `cellView`, `markedBy`, `cellDetails`,
  `eventLabel`, `eventConfidence`; `useStatusFilter` and `StatusFilter`.
* **Prerequisites:** Step 7.
* **How it works:** URL filters are hierarchical (semester → course → section); date values are
  ISO validated; table state is server-side; symbols and words accompany color in matrix cells.
* **React lesson:** pure functions are the best place to learn deterministic transformations
  before adding rendering and effects.
* **Verify:** port the existing `filters.test.js`, `table.test.js`, and `present.test.js`
  assertions before building the workspace.

## Step 30 — Implement reporting API

* **New file:** `src/features/reporting/api.js`
* **Reference:** same path under `marsad/frontend/src/features/reporting/`
* **Implement:** private `useGet`, all history/sections/overview/matrix/students/student detail/
  exams/exam students/sessions/session students/semester/daily/my-record hooks,
  `filenameFrom`, and `downloadExport`.
* **Prerequisites:** Step 29.
* **How it works:** every read is a query keyed by its complete filter/table inputs; scope gates
  requests; exports use the token header, `Content-Disposition`, Blob, object URL, and download
  link.
* **React lesson:** query keys are a declarative dependency list; `keepPreviousData` prevents
  table flicker while a new server page loads.
* **Verify:** assert query enablement and paths for every hook, export filename fallback, failed
  export error, and object URL cleanup.

## Step 31 — Implement reusable report table controls

* **New files:** `DataTable.jsx`, `FilterBar.jsx`, `Tabs.jsx`
* **References:** same paths under `marsad/frontend/src/features/reporting/`
* **Implement:** `DataTable`, `SearchBox`, `ColumnMenu`, `ExportButtons`, `Pager`, `FilterBar`,
  `Tabs`.
* **Prerequisites:** Steps 29–30.
* **How it works:** `DataTable` renders one server page, debounces search, cycles sorting,
  toggles optional columns, exports, expands rows, and paginates. `Tabs` implements ARIA tabs and
  arrow-key navigation. `FilterBar` reads/writes hierarchical URL state.
* **React lesson:** controlled state passed through `state`/`onState` makes one table component
  reusable across different datasets; `useId` prevents label collisions.
* **Verify:** loading, empty, error, fetching opacity, sort ARIA, search debounce, column menu,
  export failure, row expansion, pager boundaries, tab keyboard behavior, and filter resets.

## Step 32 — Implement overview and matrix reports

* **New files:** `OverviewTab.jsx`, `MatrixTab.jsx`
* **References:** same paths under `marsad/frontend/src/features/reporting/`
* **Implement:** `OverviewTab`, `Tiles`, `Tile`, `SemesterSummary`, `DailyDigest`,
  `MatrixTab`, `MatrixCell`, `Legend`.
* **Prerequisites:** Steps 29–31.
* **How it works:** overview combines tiles, semester absences, and a date-specific digest.
  Matrix uses server paging/search/status, sticky student column, draft session styling,
  accessible tooltips, and exports.
* **React lesson:** a report is a read-only composition of queries; local UI state (date,
  tooltip, table) should not be mistaken for server state.
* **Verify:** thresholds, default thresholds, pending finalization banner, empty states, matrix
  symbols/labels/tooltips, draft columns, status filter, and export query.

## Step 33 — Implement students and student detail

* **New files:** `StudentsTab.jsx`, `StudentDetail.jsx`
* **References:** same paths under `marsad/frontend/src/features/reporting/`
* **Implement:** `StudentsTab`, `StudentDetail`, `Summary`, `Figure`, `Timeline`, `Automation`,
  `Exams`, exported `EventTable`, and `Overrides`.
* **Prerequisites:** Steps 27 and 32.
* **How it works:** student table is server-side and threshold-filterable. Clicking a student
  opens a focusable Escape-close drawer with timeline, automation notices, exams, clips, and
  manual audit entries.
* **React lesson:** dialogs need focus management, `aria-modal`, keyboard dismissal, and a
  visible close action; event detail can reuse clip permissions and mutation logic.
* **Verify:** table filters/exports, drawer loading/error, initial focus, Escape, summary
  counts, draft timeline entries, notification statuses, event clip lazy loading, and overrides.

## Step 34 — Implement sessions and exam reports

* **New files:** `SessionsTab.jsx`, `ExamsTab.jsx`, `ExamReport.jsx`
* **References:** same paths under `marsad/frontend/src/features/reporting/`
* **Implement:** `SessionsTab`, private `SessionReport`, `ExamsTab`, `ExamReport`, `Groups`,
  `EventLines`, `ReviewableClip`, `Register`, and `GROUPS`.
* **Prerequisites:** Steps 27 and 31.
* **How it works:** sessions and exams are server-paged; session detail explains draft vs
  finalized records. Exam reports switch between grouped Present/Absent/Flagged tables and an
  expandable all-student register, with clip review.
* **React lesson:** compose multiple independent table states rather than one global table state;
  preserve the server's provisional/final semantics in the UI.
* **Verify:** group counts, provisional warning, all-student group filter, event expansion,
  clip decision invalidation, session status labels, and export parameters.

## Step 35 — Implement reports page and student self-view

* **New files:** `Reports.jsx`, `ReportsWorkspace.jsx`, `MyRecord.jsx`
* **References:** same paths under `marsad/frontend/src/features/reporting/`
* **Implement:** `Reports`, `ReportsWorkspace`, `MyRecord`.
* **Prerequisites:** Steps 29–34.
* **How it works:** students request only `/api/me/records`; instructors/directors get the
  course-wide workspace. Workspace filters, tab, open student/exam/session, and defaults live in
  the URL.
* **React lesson:** URL state is useful when a view must survive refresh, back/forward, and
  bookmarking; role gating should be explicit at the page boundary.
* **Verify:** student cannot trigger workspace requests, default semester/course URL selection,
  tab persistence, open detail persistence, backward date range error, and self-record empties.

# Phase 8 — Help, tests, and deployment

## Step 36 — Implement role-specific Help

* **New file:** `src/features/help/Help.jsx`
* **Reference:** same path under `marsad/frontend/src/features/help/`
* **Implement:** `Topic`, all topic constants (`SIGNING_IN`, `DASHBOARD`, `ATTENDANCE`,
  `EXTRA_SESSIONS`, `EXAMS`, `ROOM_CAMERAS`, `AUTOMATION`, `NOTIFICATIONS`, `REPORTS`,
  `DIRECTOR_TOOLS`, `STUDENT_ATTENDANCE`, `PRIVACY`, troubleshooting topics), `TEACHING_TOPICS`,
  `topicsFor`, `ROLE_NAME`, and `Help`.
* **Prerequisites:** all feature phases, because the copy describes actual behavior.
* **How it works:** topics are data, selected by verified role; the contents list anchors to each
  topic. The copy must keep “flagged for review”, not accusation language, and explain finalization,
  SIS-first dropping, privacy, and clip access.
* **React lesson:** content-as-data makes role-specific rendering predictable and testable.
* **Verify:** each role gets only its intended topics and every contents link reaches a matching
  heading.

## Step 37 — Port test harness and unit tests

* **New files:** `src/test/setup.js`, `src/test/utils.jsx`, plus the test files in
  `src/**/*.test.{js,jsx}`
* **References:** `marsad/frontend/src/test/` and all original test files
* **Implement:** jsdom setup, `mockApi`, `renderApp`, session fixtures, fake WebSocket/media
  setup, then port tests by feature:
  `App.test.jsx`; auth, header, page tests; `api.characterization.test.jsx`;
  camera-stream characterization; enrollment search; twin suggestion; reporting pure helpers
  and workspace; clip API/state/player.
* **Prerequisites:** the corresponding production module for each test.
* **How it works:** unit tests replace fetch with an in-memory route table and use MemoryRouter.
  Characterization tests preserve externally visible behavior while you rebuild internals.
* **React lesson:** test user-observable behavior and network contracts, not implementation
  details. Test hooks indirectly through components when possible.
* **Verify:** run focused files after each feature, then `npm test`. Keep tests offline and ensure
  real WebSockets are never opened by jsdom tests.

## Step 38 — Add E2E support and production hosting

* **New files:** `e2e/env.js`, `e2e/support.js`, `e2e/full-chain.spec.js`,
  `e2e/security.spec.js`, `e2e/make_y4m.py`, `deploy/nginx.conf`
* **References:** same paths under `marsad/frontend/`
* **Implement:** environment helpers, SIS login flow, Mailpit polling, fake-camera flags,
  read-only security checks, mutation gates, SPA fallback, security headers, and cache rules.
* **Prerequisites:** working full app and running Mrsad/SIS services.
* **How it works:** E2E tests exercise real services. Mutation tests require disposable databases
  and explicit `E2E_ALLOW_MUTATIONS=1` and, for the SIS drop, `E2E_ALLOW_SIS_MUTATIONS=1`.
  Nginx serves `index.html` for client routes and sends headers that Vite cannot attach to built
  static files.
* **React lesson:** unit tests isolate components; E2E proves the browser, redirects, camera,
  API, WebSocket, notification, and authorization seams work together.
* **Verify:** `npm run lint`, `npm run build`, then read-only Playwright security tests. Run the
  mutation chain only against disposable services.

## 6. Complete file inventory and implementation order

Implement production files in this order:

1. `src/app/main.jsx`, `src/app/App.jsx`
2. `src/shared/styles/tokens.css`, `src/shared/styles/global.css`
3. `src/shared/ui/Pieces.jsx`
4. `src/shared/api/client.js`, `src/shared/auth/session.js`, `src/shared/auth/sisLogin.js`,
   `src/shared/auth/context.js`, `src/shared/auth/AuthContext.jsx`
5. `src/shared/hooks/useTheme.js`, `useDebouncedValue.js`, `useCamera.js`,
   `useCameraStream.js`
6. `src/shared/api/sections.js`, `ws.js`
7. `src/shared/layout/BrandLogo.jsx`, `Footer.jsx`, `Header.jsx`, `LoginLayout.jsx`,
   `NotFound.jsx`, `Shell.jsx`, `ThemeToggle.jsx`, `UserMenu.jsx`
8. `src/features/auth/Home.jsx`, `AuthCallback.jsx`
9. `src/features/admin/api.js`, `AdminLogin.jsx`, `AdminConsole.jsx`
10. `src/features/dashboard/api.js`, `Dashboard.jsx`
11. `src/features/attendance/api.js`, `Attendance.jsx`, `LiveAttendance.jsx`
12. `src/features/enrollment/api.js`, `Enrollment.jsx`
13. `src/features/automation/api.js`, `CourseSettings.jsx`, `DropPrompts.jsx`,
    `Notifications.jsx`
14. `src/features/proctoring/api.js`, `Proctoring.jsx`, `CameraStation.jsx`
15. `src/features/proctoring/clips/clipState.js`, `clipApi.js`, `ClipPlayer.jsx`,
    `FlagRow.jsx`, `RecordingNotice.jsx`, `clips.css`
16. `src/features/reporting/filters.js`, `table.js`, `present.js`, `api.js`,
    `DataTable.jsx`, `FilterBar.jsx`, `Tabs.jsx`, `StatusFilter.jsx`
17. `OverviewTab.jsx`, `MatrixTab.jsx`, `StudentsTab.jsx`, `StudentDetail.jsx`,
    `SessionsTab.jsx`, `ExamsTab.jsx`, `ExamReport.jsx`, `ReportsWorkspace.jsx`,
    `Reports.jsx`, `MyRecord.jsx`, `reports.css`
18. `src/features/help/Help.jsx`

Do not move tests into production folders simply because the new project is cleaner. The
original convention explicitly retains `src/pages/`, `src/components/`, `src/auth/`, and
`src/App.test.jsx` as test locations.

## 7. Feature checklist

- [ ] Vite app starts on port 5174 and builds.
- [ ] Home has exactly SIS and Admin login actions.
- [ ] SIS state nonce is stored, checked once, and removed from the URL.
- [ ] Admin and SIS sessions cannot cross authorization boundaries.
- [ ] Header has live SIS branding, exactly five nav items, theme toggle, user menu, sign out.
- [ ] Footer appears on every relevant page.
- [ ] Dashboard is today-only and truly empty when there are no sessions.
- [ ] Attendance auto-detects the current session; no manual course picker exists.
- [ ] Ad-hoc sessions and pending finalization work.
- [ ] Camera access reports permission and secure-context errors.
- [ ] Camera WebSocket authenticates in the first message and is ack-gated.
- [ ] AI attendance remains reviewable and non-final until human action/finalization.
- [ ] Enrollment supports camera/files, 3–5 photos, duplicate/twin review, verification,
  deletion, object URL cleanup, and director-only access.
- [ ] Warning/drop/re-ask settings, prompts, SIS failure, and notification failures are visible.
- [ ] Exams support grace-window attendance, monitoring, event review, room-camera pairing, and
  instructor incident flags.
- [ ] Evidence clips are authenticated, lazy, access-controlled, byte-range capable, and never
  emailed or shown to students.
- [ ] Reporting is read-only, role-scoped, server-paged, URL-addressable, exportable, and
  explicit about draft/provisional data.
- [ ] Help content is role-specific and behaviorally accurate.
- [ ] Unit, characterization, and security tests pass.
- [ ] Production hosting has SPA fallback and required security headers.

## 8. Known uncertainties and boundaries

1. **Clip retention values:** the UI must not hardcode them. Fetch `/api/proctoring/clip-policy`;
   the project documentation says defaults await sign-off.
2. **API response shapes:** this guide names only shapes directly visible in the inspected UI
   and tests. If the backend changes, update the new client against the verified API contract;
   do not infer missing fields.
3. **Logo asset location:** the original Vite config points `publicDir` at `../public` because
   the original frontend has no own `public/` directory. Decide whether the rebuild should use a
   copied asset in its own `public/` or an explicitly documented read-only shared asset path.
4. **Browser support:** camera capture requires localhost or HTTPS; production TLS is outside
   this frontend code and must be supplied by deployment.
5. **Time zones:** the backend returns schedule decisions and display timestamps. Do not replace
   its university-time-zone decisions with the browser's local time.
6. **Tests not copied automatically:** the rebuild is separate. Copy test source manually only
   after the production behavior for its referenced module exists.

## 9. Final verification and read-only safety check

From the new folder:

```text
npm install
npm run lint
npm test
npm run build
npm run e2e                 # only with the required real services
```

Then, from the repository root, perform read-only checks:

```text
git status --short
git diff -- marsad/frontend
```

The rebuild work should add or modify only `steps_frontend.md` and files under the new
`marsad-frontend-rebuild/` folder. For this task, do not create that rebuild folder: this
document is the only deliverable. The original `marsad/frontend` must remain byte-for-byte
unchanged.
