# Mrsad dashboard (`marsad/frontend`)

The React app instructors, directors and students use (React 19, Vite, React Router, TanStack
Query). It signs in through the SIS's hosted login, or as the Platform Admin, and shows only what
the API returns for that person. It streams the webcam to the API for live attendance and exams.
What each page does is in [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) §4; how the code is
organised, and how to add to it, is in [docs/FRONTEND.md](../docs/FRONTEND.md).

## Set up and run
Node 22, from this folder:
```bash
npm install
cp .env.example .env    # only if the defaults (API on :8000, SIS login on :5173) do not fit
npm run dev             # http://localhost:5174
```
The API's `CORS_ORIGINS` must include this origin, and the SIS's `ALLOWED_REDIRECT_URIS` must
list `<this origin>/auth/callback`. For production, `npm run build` writes `dist/`, which
`nginx.conf` serves with the security headers the app needs.

## Test
```bash
npm test          # Vitest + Testing Library, in jsdom; no network, no server
npm run lint
npm run build
npm run e2e       # Playwright: the cross-system end-to-end suite
```
The end-to-end suite runs against every real service and **writes to both systems**. It needs
throwaway databases and the `E2E_*` variables described in `e2e/env.js`. How to run it is in
the [root README](../../README.md#the-end-to-end-suite).

## Layout
The folder shape follows the frontend of the team's reference repository (rules and every file's
move: [docs/FRONTEND_STRUCTURE_PLAN.md](../docs/FRONTEND_STRUCTURE_PLAN.md)).
```
index.html  vite.config.js  eslint.config.js  playwright.config.js  package.json  .env.example
nginx.conf                  production hosting (security headers, SPA fallback)
e2e/                        the Playwright specs, env.js, and make_y4m.py (the fake webcam video)
docs/                       dashboard_design_reference.png (the design reference)
src/
  main.jsx                  mounts the providers (router, query client, auth) and the app
  App.jsx                   the route map: the public pages, the admin console, and the
                            signed-in pages inside the Shell layout route
  App.css  tokens.css       the global stylesheet and the design tokens (light and dark)
  app/queryClient.js        the app-wide store: TanStack Query's client
  shared/                   used by more than one feature; imports no feature
    api/                    config.js (API and socket URLs), http.js (apiRequest, ApiError),
                            ws.js (the two sockets), sections.js (the sections the caller can see)
    auth/                   the session, the SIS login handshake, AuthContext and useAuth
    components/             Shell, Header (with the university's logo), Footer, UserMenu,
                            ThemeToggle, BrandLogo, LoginLayout, NotFound, Pieces (cards, pills…)
    hooks/                  useCamera, useCameraStream, useTheme
    navigation/             app-navigation.js: the five header items
  features/<area>/          one folder per area, each with what it needs of:
    pages/                  the routed screens, one component per file (<Name>Page.jsx)
    components/             the pieces those pages render, one per file
    hooks/                  hooks only this area uses
    services/               <area>.service.js: this area's API calls
    utils/                  pure helpers (kebab-case file names)
    areas: admin, auth, dashboard, attendance, enrollment, proctoring, automation, reporting, help
  test/                     setup.js and utils.jsx (renderApp, mockApi)
```
Tests sit beside the module they test (`pages/AttendancePage.test.jsx` beside
`pages/AttendancePage.jsx`); the two characterization suites that span several features sit in
`src/features/`.

In every feature, **reads are TanStack Query hooks** in its service file. **Writes are plain
functions** there, which the page calls inside its own `useMutation`. The rules for the header,
the logo, the theme and sign-in are in [CLAUDE.md](../CLAUDE.md), "Frontend rules".
