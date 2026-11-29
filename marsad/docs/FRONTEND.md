# Marsad frontend

The Marsad dashboard lives in `marsad/frontend/`.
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
                    branding.js, sections.js, clips.js, query-keys.js,
                    flags.js (the count of proctoring flags waiting for review)
    auth/           AuthContext, session (kept in sessionStorage)
    data/           navigation.js (the five header items)
    hooks/          useCamera, useCameraStream, useClipVideo, useTheme
    layout/         Shell, Header, Footer, UserMenu, ThemeToggle, LoginLayout, NotFound
    ui/             BrandLogo, Pieces (PageHeader, Card, StatusBadge/StatusPill, AlertCard,
                    Note, EmptyState, Loading with skeletons, ErrorMessage), Icon,
                    SessionCard, ClipPanel, Decision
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
| `/admin` | Platform Admin (administrator or partner) | Universities: onboard, sync, activate or deactivate |
| `/admin/settings` | Platform Admin (administrator or partner) | your account (name, email, password), the list of accounts, Add a partner |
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

**One page container (2026-11-28).** Every signed-in page renders inside `main.content`, which is
`--page-max` (80rem) wide at most, centred, with `--gutter` inside it. The header's row uses the
same width and gutter, so the logo's left edge, every page's title and content, and the user
menu's right edge share one line at every width. Reports uses the same container (it used to be
wider); a wide table scrolls inside its own box. The blocks of a page are spaced by one rule
(`--section-gap`); a live exam or attendance session uses `.live-view` for an even gap between
its card, alerts, camera and tables.

**Layout.** One `Header` (`shared/layout/Header.jsx`) serves every page through `Shell`. From
1024px wide it is a three-column grid (`minmax(0, 1fr) auto minmax(0, 1fr)`) inside the
container:
- the logo is at the left edge of the content;
- the five links are centred;
- the controls are at the right edge of the content: theme toggle, avatar, name, menu arrow,
  Sign out.

The outer columns are always equal, so the links stay centred whatever the logo or name measures.
When room is short, the name shortens with an ellipsis. The current page has a 3px rule on the
header's bottom border (hover shows a faint one); the weight never changes, so nothing shifts.
Signed-in pages always show the scrollbar (`html:has(.shell:not(.login)) { overflow-y: scroll }`),
so the header does not move between short and long pages; the sign-in page is left alone. Below
1024px the links move to a second row. Below 768px they move behind a Menu button and open as a
panel over the page; a tap outside, Escape, or choosing a page closes it.

**The Platform Admin console (2026-11-28)** uses the same header, colours, type and container as
the university pages. `shared/layout/HeaderBar.jsx` is the one header bar; `Header` (university
pages: the university's logo, the five spec items, the person's tools in their menu) and
`features/admin/components/AdminShell.jsx` (Marsad's own logo with a "Platform" tag, and two items:
**Universities** and **Settings**) both build on it. The console reads `GET /api/admin/account` for
the name in the header (and shows no avatar until it has one). If the API is older than the page
and lacks the account routes, Settings says so and how to fix it (restart the API) instead of a
bare "Not Found". Below 480px the "Platform" tag beside the logo is hidden. A partner still on the first password someone else chose sees a warning
note on every console page until they change it. After a password change the tab carries on with
the fresh token (`renewToken` in `AuthContext`): requests read the session from a ref that changes
in the same moment, and a 401 for a token that has already been replaced does not sign anyone out.

**The flag counter.** For instructors and directors, the Proctoring item carries a red count of the
proctoring flags still waiting for review, across every exam they can see
(`shared/api/flags.js`). No endpoint returns that number, so it is assembled from existing reads:
an ended exam's `unreviewed_count` (`GET /api/exams/awaiting-review`) plus the unreviewed events of
each running exam (`GET /api/exams`, then `GET /api/exams/:id`). These are the Proctoring page's
own cache entries, so a review made there updates the count at once. The header listens on
`/ws/events` for `proctoring.*` and `exam.*` events and refetches every 60 seconds as a
fallback. That is a second event socket per signed-in tab and a few extra reads on every page;
`src/features/api.characterization.test.jsx` pins them in its proctoring tests and leaves them
out of the other pages' pins. The link's
accessible name says the count in words.

## 4. Sign-in and session

1. **Sign-in.** `LoginForm` posts the identifier and password to `POST /api/auth/login`. The
   backend decides whether they belong to the Platform Admin or a university user.
2. **Session.** The token and its kind (`admin` or `sis`) go into `sessionStorage`. They are
   cleared on sign-out or a 401.
3. **Requests.** Every request sends `Authorization: Bearer <token>`. WebSockets send it as
   their first message, never in the URL.

**The page** (`shared/layout/LoginLayout.jsx`, styles under "sign-in page" in
`shared/styles/global.css`) keeps its palette: a plain white page on the light theme, plain black on the dark one. Since
2026-11-28 there is no card and no side panel: one open column holds the Marsad logo, the title
and the form, over a faint square grid that fades out towards the edges (a soft glow behind the
column on the dark theme). The grid, the fade and the glow are background layers of the page
itself, never a layer of their own, so the logo's blend (multiply on white, invert + screen on
black) always has the page behind it. Boxed fields with a focus ring; a rounded full-width button
that lifts on hover and shows a spinner while signing in; the pieces fade up in turn on load
(none under `prefers-reduced-motion`). The page has no sign-up or
password-reset links, because Marsad has neither: accounts belong to the university's SIS.

## 5. Cameras

- **One hook streams for every camera page:** `shared/hooks/useCameraStream.js`.
- **One frame at a time.** It captures a JPEG from the webcam, sends it over `/ws/camera`, and
  sends the next frame only after the server's acknowledgement.
- **Live updates** arrive over `/ws/events`: marks, suggestions, exam state, flags and clips.
  TanStack Query caches are refreshed from them.
- **Evidence clips** are fetched with the token in the header and played from a `blob:` URL.
  There is never a public link.

## 6. Look and feel

- **Tokens:** every colour, space, radius, shadow and type size is a CSS variable in
  `shared/styles/tokens.css`, redefined for the dark theme. The identity is fixed: the warm
  off-white ground, near-black primary buttons, Jost.
  - **Spacing:** a 4px-based scale, `--space-1` … `--space-8` (4, 8, 12, 16, 24, 32, 48, 64px).
    The older names (`--space-xs`, `--space-sm`, `--space`, `--space-lg`) are aliases of it.
  - **Type:** `--title` (page title), `--text-h2`, `--text-card-title`, `--text-body`,
    `--text-meta`, `--text-label` (the uppercase section labels).
  - **Severity:** four sets, `critical`, `warning`, `info`, `success`, each with `-bg`,
    `-text`, `-border`, `-solid` and `-on`. `danger` is the older name for critical. Every text
    pair is WCAG AA (4.5:1 or better) in both themes; the lowest is 4.94.
- **Severity, one language everywhere.** Colour is never the only signal: a badge always has
  words and a dot or an icon. Colour marks only what needs attention.
  - **Critical** (red, bold, icon): a proctoring flag waiting for review, a student at the drop
    threshold, dropped students.
  - **Warning** (amber): a student past the warning threshold, sessions not finalized, ended
    exams with flags to review, a class starting in five minutes or less.
  - **Info** (blue): an extra session, explanatory notes.
  - **Success** (green): in progress, present, all flags reviewed, attendance finalized.
- **Components** (`shared/ui/Pieces.jsx`): `PageHeader` (title, subtitle, an aside such as a
  counter), `StatusBadge severity=… icon=…` (`StatusPill tone=…` is the older dot-only form),
  `AlertCard` (stays until someone acts; never dismisses itself), `Note`, `EmptyState` (full,
  or `compact` inside a card or table), and `Loading shape="lines|table|cards|tiles|chart"`,
  a skeleton of what is coming whose text stays for screen readers. `SessionCard`
  (`shared/ui/SessionCard.jsx`) draws a class the same on Dashboard and Attendance.
- **Live proctoring alerts.** In a live exam, each unreviewed flag is a red `AlertCard` at the
  top: the student in bold, what was seen ("Phone detected"), the time and the confidence.
  **Review** jumps to its row; **Acknowledge** hides the card in this tab only (sessionStorage)
  and leaves the flag unreviewed. The student's register row and the flag row stay tinted red
  with a dot until an instructor confirms or dismisses it; a confirmed flag keeps a red
  "Confirmed" badge, a dismissed one goes grey.
- **Empty and loading states.** Every list, table and chart has a skeleton while it loads and an
  `EmptyState` when there is nothing to show. The Dashboard on a day with nothing left says
  **No classes scheduled today**, with links to Attendance and Reports (team decision,
  2026-11-28; it used to stay blank). It shows no "next session": the dashboard endpoint returns
  only today's, so a class on a later day would need a new endpoint.
- **Motion:** 160–200ms transitions; the pulsing dot and skeleton shimmer stop under
  `prefers-reduced-motion`.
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
