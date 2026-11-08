# Mrsad frontend: how it is built

The guide to `marsad/frontend` for whoever changes it next. What each page *does* is in
[ARCHITECTURE.md](ARCHITECTURE.md) §4 (and §6, §8, §9 for attendance, proctoring and reports); the
rules the UI must keep are in [../CLAUDE.md](../CLAUDE.md), "Frontend rules". The folder shape
follows the frontend of the team's reference repository; why, and where Mrsad deliberately differs,
is in [FRONTEND_STRUCTURE_PLAN.md](FRONTEND_STRUCTURE_PLAN.md).

**Stack:** React 19, Vite 8, React Router 7, TanStack Query 5, plain CSS with design tokens. Tests:
Vitest + React Testing Library (jsdom), ESLint, Playwright. JavaScript and JSX, no TypeScript.

## 1. Architecture

```
browser ── main.jsx ── BrowserRouter ── QueryClientProvider ── AuthProvider ── App (routes)
                                                                      │
              ┌──────────────────────── public ───────────────────────┼──── signed in ───────────┐
              /  /auth/callback  /camera  /admin/login  /admin         Shell (Header + Footer)
                                                                         /dashboard /attendance
                                                                         /proctoring /reports /help
                                                                         /enrollment /course-settings
                                                                         /notifications
```
- **`src/main.jsx`** only mounts the providers and the app, and imports the global stylesheet.
- **`src/App.jsx`** is the route map (below).
- **`src/app/queryClient.js`** is the app-wide store: every server read is cached by TanStack
  Query under a key; nothing else holds app-wide state. The session lives in `AuthProvider`.
- **`src/shared/`** is what more than one feature uses, and it **never imports a feature**.
- **`src/features/<area>/`** is one area of the product: its pages, their components, its hooks,
  its API calls and its helpers.

## 2. Folder rules

```
src/
  main.jsx  App.jsx  App.css  tokens.css  App.test.jsx
  app/          queryClient.js
  shared/
    api/        config.js  http.js  ws.js  sections.js
    auth/       AuthContext.jsx  context.js  session.js  sisLogin.js
    components/ Shell  Header  Footer  UserMenu  ThemeToggle  BrandLogo  LoginLayout  NotFound  Pieces
    hooks/      useCamera  useCameraStream  useTheme
    navigation/ app-navigation.js
  features/<area>/
    pages/      <Name>Page.jsx           the routed screens
    components/ <Name>.jsx               what those screens render
    hooks/      use<Name>.js             hooks only this area uses
    services/   <area>.service.js        this area's API calls
    utils/      <kebab-name>.js          pure helpers
    <area>.css                           the area's own stylesheet, when it has one
  test/         setup.js  utils.jsx
```
1. **One component per page file**, named `<Name>Page.jsx`. A page renders its components; it does
   not define them.
2. **One exported component per component file**, PascalCase. A small child that only that
   component renders may stay beside it.
3. **One hook per hook file**, `use<Name>.js`, in the area that uses it; a hook used by several
   areas or by the shell goes to `shared/hooks/`.
4. **An area's API calls live in its service file**, never inline in a page or component (§5).
5. **Helpers that render nothing** go to `utils/`, in kebab-case files.
6. **Relative imports, with the file extension**, no path aliases, no `index.js` barrels.
7. **`shared/` imports no feature.** A feature imports `shared/` and its own files. Three older
   cross-feature imports remain and are listed in FRONTEND_STRUCTURE_PLAN.md §5 ("needs your
   decision"): dashboard → automation (`DropPrompts`), attendance → dashboard (`TODAY_KEY`),
   reporting → proctoring (`ReportClip`, the clip hooks).
8. **Tests sit beside the module they test**, `<Module>.test.jsx`. The two characterization suites
   that span several features (`api.characterization`, `cameraStream.characterization`) sit in
   `src/features/`.
9. Pages keep `export default`; components, hooks and helpers are named exports.

## 3. Adding a feature
1. Create `src/features/<area>/` with only the folders it needs.
2. Put the API calls in `services/<area>.service.js`: read hooks built on `useQuery` with the
   caller's `request` from `useAuth()`, and write functions that take `request` (§5).
3. Write the screen as `pages/<Name>Page.jsx`, its parts in `components/`.
4. Add the route in `src/App.jsx`: inside `<Route element={<Shell />}>` for a signed-in page
   (it then gets the header, the logo, the footer and the sign-in guard), outside it for a public
   or admin page.
5. If it belongs in the header, it does not: spec §7 fixes the header at exactly five items
   (`shared/navigation/app-navigation.js`). Director and instructor tools go in the user menu
   (`shared/components/UserMenu.jsx`), as Face enrollment and Absence automation do.
6. Write its tests beside it, rendering through `renderApp(path, { session })` and `mockApi(routes)`
   from `src/test/utils.jsx`.

## 4. Routing and guards
Routes are composed in `src/App.jsx` and guarded by the session's `status` from `useAuth()`
(`anonymous`, `loading`, `ready`, `error`, or `admin`):
- **The `Shell` layout route** (`shared/components/Shell.jsx`) wraps every signed-in page: an
  anonymous visitor goes to `/`, an admin session to `/admin`; while `/api/me` loads it shows
  "Loading…", and on an error it shows the error with a Sign out button. Otherwise it renders the
  header, the page and the footer.
- **Role checks are inside the pages**, not in the router: a student opening `/enrollment` sees
  that the page is for directors rather than being redirected, and Attendance, Proctoring and
  Reports show each role its own view.
- **The admin console** (`/admin`) sends anything but an admin session to `/`; `/admin/login`
  sends an admin session on to `/admin`. A SIS session never reaches the console, and an admin
  session never reaches the university pages.
- **The home page** (`/`, `features/auth/Home.jsx`) sends a signed-in user to `/dashboard` and an
  admin to `/admin`; otherwise it offers the two sign-in buttons.
- **`/camera`** (the paired room camera) is outside the shell on purpose: the device has no
  account and must not see the university's pages.
- **`/auth/callback`** completes the SIS login (§6).
- **Since 2026-11-07** the home page shows one sign-in form instead of the two buttons, and
  `/auth/callback` and `/admin/login` only lead back to it (ARCHITECTURE.md §3.2a).

## 5. The API and WebSocket layer
- **`shared/api/config.js`**: `API_URL` (from `VITE_MRSAD_API_URL`, default
  `http://localhost:8000`) and `WS_URL` (the same origin with `ws`).
- **`shared/api/http.js`**: `apiRequest(path, { method, body, form, token, signal })` and
  `ApiError(status, code, message, details)`. Every API error arrives as
  `{ error: { code, message, details? } }` and is thrown as an `ApiError`.
- **`useAuth().request`** is `apiRequest` with the session's token; a 401 signs the user out.
  Pages and services use it rather than `apiRequest`, except the two public calls (the admin
  sign-in in `AuthContext`, and pairing a room camera).
- **Service files**: reads are TanStack Query hooks with the options the page needs; writes are
  plain functions `(request, …) => request(path, { method, body })` that the page calls inside its
  own `useMutation`, so the page keeps its callbacks and the order of what happens around a write.
  A query key is exported only where something outside its hook invalidates it.
- **`shared/api/ws.js`**: `openEventStream` (live events for the sections the user can see,
  reconnecting with backoff) and `openCameraStream` (JPEG frames to `/ws/camera`, one frame per
  acknowledgement). **The token goes in the first message, never in the URL.**
- **`shared/hooks/useCameraStream.js`**: the webcam plus `openCameraStream`, started and stopped
  together; all three camera pages (live attendance, the live exam, the room camera) use it.
- **Evidence clips** are fetched with the token in the `Authorization` header, in byte ranges, and
  played from a `blob:` URL (`features/proctoring/services/clips.service.js`).

## 6. Sign-in and the session
- **SIS login** (`shared/auth/sisLogin.js`): `beginSisLogin()` stores a random `state` in
  `sessionStorage` and returns the SIS hosted-login URL; the SIS sends the browser back to
  `/auth/callback#token=…&state=…`, where `features/auth/AuthCallback.jsx` checks the state,
  removes the fragment from the address bar, and hands the token to `AuthProvider`, which verifies
  it through `GET /api/me`. These files are the handshake: move or change them only on purpose.
- **Since 2026-11-07, one sign-in form** (`features/auth/components/LoginForm.jsx`):
  `AuthProvider.signIn(identifier, password)` calls `POST /api/auth/login` and starts the same
  session the redirect and the admin form used to start. The handshake files above are in
  `marsad/_cleanup_trash/` (ARCHITECTURE.md §3.2a).
- **The session** (`shared/auth/session.js`) is kept in `sessionStorage` (`mrsad.session`), one of
  two kinds: `sis` or `admin`, never both.

## 7. State
- **Server state** is TanStack Query's cache (`app/queryClient.js`: no retries, no refetch on
  window focus). After a write, a page invalidates the keys it changed.
- **Session state** is `AuthProvider`'s (`status`, `me`, `request`, `signOut`).
- **Live state** arrives over `openEventStream`; a page reacts by invalidating its query.
- Everything else is component state.

## 8. Styling
- **`src/App.css`** is the global stylesheet (layout, shell, components); it imports the Jost font
  and **`src/tokens.css`**, the design tokens (colours, radii, spacing), with the dark palette
  behind `[data-theme="dark"]`. `shared/hooks/useTheme.js` sets the theme before first paint.
- An area with many styles of its own keeps them in `<area>.css` beside its folders
  (`features/reporting/reports.css`, `features/proctoring/clips.css`), imported by the component
  that needs them.
- Class names and `aria-label`s are what the tests and the e2e specs select on: rename one only
  with its tests.

## 9. Testing
- **Unit and page tests** (`npm test`): Vitest in jsdom. `src/test/setup.js` adds jest-dom,
  stubs object URLs and makes `WebSocket` inert, so no test touches the network.
  `src/test/utils.jsx` gives `renderApp(path, { session })` (the whole app in a memory router)
  and `mockApi(routes)` (an in-memory API keyed `"METHOD /path"`, recording every call).
- **Lint** (`npm run lint`): ESLint with the React hooks and react-refresh rules.
- **End to end** (`npm run e2e`): Playwright drives both UIs against both real APIs, a real
  Mailpit and the real face model, with a video standing in for the webcam (`e2e/env.js`,
  `e2e/make_y4m.py`). It writes to both systems, so it runs only against throwaway databases.
  The root README has the recipe. Run the chain outside the hours when the seeded instructor
  teaches (Mon/Fri 08:00–09:30, Tue/Thu 11:00–12:30): its extra session would overlap the seeded
  class, and attendance auto-detection would rightly show that class instead.
