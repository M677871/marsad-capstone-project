# Mrsad frontend

The Mrsad dashboard lives in `marsad/frontend/`.
- **Stack:** React 19, Vite 8, React Router 7 and TanStack Query 5.
- **Styling:** plain CSS with design tokens and the Jost font.
- **Tests:** Vitest with React Testing Library, ESLint, and Playwright for end-to-end runs.

![Frontend architecture](design/08-frontend-architecture.svg)

## 1. Run it locally

```bash
cd marsad/frontend
npm install
npm run dev        # http://localhost:5174 (the API must be on :8000)
npm test           # Vitest
npm run lint       # ESLint
npm run build      # production build into dist/
node scripts/check-structure.mjs   # folder and import rules
```

**Configuration:** one build-time variable, `VITE_MRSAD_API_URL`. It defaults to
`http://localhost:8000` and is read only in `src/config/env.js`. Copy `.env.example` to `.env`
only if the API runs elsewhere. A production build bakes the value in, so set it before
`npm run build`.

**Camera:** the camera pages need a secure context, either `localhost` or HTTPS.

## 2. Layout

```
src/
  main.jsx          providers: QueryClient, AuthProvider, BrowserRouter
  App.jsx           the route map
  app/queryClient.js
  config/env.js     API_URL and WS_URL
  shared/           imports no feature
    api/            http.js (fetch + Bearer token), ws.js (camera and event sockets),
                    branding.js, sections.js, clips.js, query-keys.js
    auth/           AuthContext, session (kept in sessionStorage)
    data/           navigation.js (the five header items)
    hooks/          useCamera, useCameraStream, useClipVideo, useTheme
    layout/         Shell, Header, Footer, UserMenu, ThemeToggle, LoginLayout, NotFound
    ui/             BrandLogo, Pieces (cards, pills, errors), ClipPanel, Decision
    styles/         global.css, tokens.css, clips.css
    utils/          clip-state.js
  features/<area>/  pages/ components/ hooks/ services/ utils/ styles/ as each needs
    admin  attendance  auth  automation  dashboard  enrollment  help  proctoring  reporting
```

**The rules,** checked by `scripts/check-structure.mjs`:
- `shared` never imports a feature, and features don't import each other.
- **Data access lives in `services/<area>.service.js`.**
  - **Reads** are TanStack Query hooks.
  - **Writes** are plain functions that take the page's `request`, called inside the page's own
    `useMutation`.
- One component per file. Pages are named `<Name>Page.jsx`.

## 3. Routes

| Path | Who | What |
|---|---|---|
| `/` | everyone | the one sign-in form (`features/auth/components/LoginForm.jsx`) |
| `/admin` | Platform Admin | onboard universities, run a sync |
| `/camera` | a paired room camera | enters a pairing code and streams; it never sees names or rosters |
| `/dashboard` | signed-in users | today's sessions that haven't finished, drop decisions |
| `/attendance` | instructor, director | the auto-detected session, live marks, suggestions, Finalize |
| `/proctoring` | instructor, director | start an exam, pair cameras, the register, flags with clips |
| `/enrollment` | director | enroll faces, check one, handle duplicate and twin questions |
| `/course-settings` | director | absence thresholds per course |
| `/notifications` | instructor, director | the send log and channel status |
| `/reports` | everyone | course reports; a student sees only their own record |
| `/reports/exams/:id` | instructor, director | one exam report on its own page ("Open report"), with Back to Reports |
| `/reports/sessions/:id` | instructor, director | one session register on its own page ("View register"), with Back to Reports |
| `/help` | everyone | a guide written for the signed-in role |

`/auth/callback` and `/admin/login` are old addresses that now lead to `/`. So do older report
addresses, `/reports?…&exam=<id>` and `…&session=<id>`, which lead to the matching page. A report
page carries the Reports filters in its query. Back returns to the Reports page with its tab,
tables, search and scroll position as they were left. A report page opened from a link instead
goes to that course's Reports page.

**The header** follows spec §7:
- the university logo, fetched live from `/api/branding`;
- exactly five items: **Dashboard, Attendance, Proctoring, Reports, Help**;
- a user menu with an avatar, a light/dark toggle and sign out.

The pages only directors use are in that menu. The footer is on every page.

**Layout.** One `Header` (`shared/layout/Header.jsx`) serves every page through `Shell`. From
1024px wide it is a three-column grid (`minmax(0, 1fr) auto minmax(0, 1fr)`) across the whole
window:
- the logo is at the far left;
- the five links are centred on the window;
- the controls are at the far right: theme toggle, avatar, name, menu arrow, Sign out.

The logo and Sign out sit the same small distance from their edges (`clamp(0.75rem, 1vw,
1.25rem)`, narrower than the page's gutter). The outer columns are always equal, so the links stay
centred whatever the logo or name measures. When room is short, the name shortens with an ellipsis.
Signed-in pages always show the scrollbar (`html:has(.shell:not(.login)) { overflow-y: scroll }`),
so the header does not move between short and long pages; the sign-in page is left alone. Below
1024px the links move to a second row, and below 768px they move behind a Menu button.

## 4. Sign-in and session

1. **Sign-in.** `LoginForm` posts the identifier and password to `POST /api/auth/login`. The
   backend decides whether they belong to the Platform Admin or a university user.
2. **Session.** The token and its kind (`admin` or `sis`) go into `sessionStorage`. They are
   cleared on sign-out or a 401.
3. **Requests.** Every request sends `Authorization: Bearer <token>`. WebSockets send it as
   their first message, never in the URL.

**The page** (`shared/layout/LoginLayout.jsx`, styles under "sign-in page" in
`shared/styles/global.css`) is one colour from edge to edge: pure white on the light theme, pure
black on the dark one. A single centred column holds the logo, the title, a hairline, and the
form, which has underlined fields and one full-width button. The page has no sign-up or
password-reset links, because Mrsad has neither: accounts belong to the university's SIS.

## 5. Cameras

- **One hook streams for every camera page:** `shared/hooks/useCameraStream.js`.
- **One frame at a time.** It captures a JPEG from the webcam, sends it over `/ws/camera`, and
  sends the next frame only after the server's acknowledgement.
- **Live updates** arrive over `/ws/events`: marks, suggestions, exam state, flags and clips.
  TanStack Query caches are refreshed from them.
- **Evidence clips** are fetched with the token in the header and played from a `blob:` URL.
  There is never a public link.

## 6. Look and feel

- **Tokens:** colours, spacing and radii are CSS variables in `shared/styles/tokens.css`, with
  a dark theme.
- **Reference:** [ui-ux/dashboard-design-reference.png](ui-ux/dashboard-design-reference.png).
- **Wording:** the UI never accuses. A proctoring event is *Flagged for review*, never
  "cheating", and a test checks for those words.

## 7. Tests

- **Unit and component tests** sit beside the module they test (`*.test.jsx`). `npm test` runs
  them.
- **End-to-end tests** in `e2e/`:
  - `full-chain.spec.js` drives both systems with a fake webcam video;
  - `security.spec.js` checks headers, CORS and rate limits.

  They need the whole stack running. The recipe is in the root README.
