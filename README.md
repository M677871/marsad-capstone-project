# Mrsad + Mock SIS

**Mrsad** is an AI attendance and exam-proctoring platform. A classroom camera recognises
students and drafts the attendance register. The instructor reviews it and finalizes it, and
repeated absences trigger warning letters and, eventually, a decision the instructor makes about
dropping the student. In exams, room cameras take the register and flag conditions — a phone, a
second person in a seat, a face that stays out of view — for the instructor to confirm or
dismiss. **Nothing the model produces is final until a person says so.**

Mrsad plugs into a university's Student Information System (SIS). This repository includes a
**mock SIS** to play that part. The two are completely separate systems: separate databases,
separate code, and the only link between them is HTTP. Mrsad reads from the SIS, and writes to
it exactly once — to drop a student, after an instructor says Yes.

| Path | What | Port |
|---|---|---|
| `SIS/backend_sis/` | Mock SIS API (Node, Express, Prisma) | 4000 |
| `SIS/frontend_sis/` | Mock SIS director console and hosted "Login with SIS" page | 5173 |
| `marsad/backend/` | Mrsad API (Python, FastAPI, SQLAlchemy, pgvector) | 8000 |
| `marsad/frontend/` | Mrsad dashboard (React) | 5174 |
| `marsad/ML/` | The inference package `mrsad_ml` and the offline training notebook | — |
| `marsad/docs/` | What is built (`ARCHITECTURE.md`), the plan (`IMPLEMENTATION_PLAN.md`), current state and known limitations (`PROGRESS.md`) | — |

Databases run in Docker: the SIS on 5433, and Mrsad (Postgres + pgvector) on 5434.

---

## What you need
- **Docker** (Docker Desktop on Windows)
- **Node 22** and npm
- **Python 3.13** (on Windows the launcher is `py`)
- **Chrome** (or Edge) for the camera pages
- A webcam, for a live demo
- **Internet once**, on Mrsad's first start: it downloads the stock VGGFace2 face-recognition
  weights into torch's cache (`~/.cache/torch/checkpoints/`), and, if
  `marsad/backend/yolo11n.pt` is missing, Ultralytics downloads YOLO's weights too. Neither is
  in git.

Nothing here trains a model. Inference runs on the CPU.

## First-time setup
Every `.env` below is created by copying the `.env.example` next to it. Each variable is
documented in the example file itself. No `.env` is ever committed.

**1. The databases** (from the repo root):
```bash
cp SIS/.env.example SIS/.env            # choose a database password
cp marsad/.env.example marsad/.env      # choose another
docker compose -f SIS/docker-compose.yml up -d
docker compose -f marsad/docker-compose.yml up -d
```

**2. The SIS API** (`SIS/backend_sis`):
```bash
cp .env.example .env    # DATABASE_URL, a long random SERVICE_KEY, SEED_PASSWORD
npm install
npm run keys:generate   # the RS256 keypair the SIS signs logins with (keys/, gitignored)
npm run db:migrate
npm run db:seed         # "Demo University": a director, two instructors, eight students
```
`db:seed` prints the university's id, which you need once, when Mrsad onboards it. If you lose
it, run `npm run db:seed` again: on a seeded database it only prints the id. Every seeded
account's password is your `SEED_PASSWORD`. The accounts are:
- `director@demo-university.example`
- `ahmad.khalil@demo-university.example` and `rana.saab@demo-university.example`
  (instructors)
- a student per name, such as `sara.nassar@demo-university.example` and
  `karim.aoun@demo-university.example`

**3. The Mrsad API** (`marsad/backend`):
```bash
py -3.13 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pip install -r requirements-ml.txt
.venv/Scripts/python -m pip install --no-deps -r requirements-nodeps.txt   # facenet-pytorch; --no-deps is deliberate
.venv/Scripts/python -m pip install -e ../ML
cp .env.example .env    # DATABASE_URL, SIS_SERVICE_KEY = the SIS's SERVICE_KEY, a random ADMIN_JWT_SECRET
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m app.cli create-platform-admin --email you@example.org   # prompts for a password
```
pip will warn that facenet-pytorch "requires torchvision<0.18". That is expected, so don't
downgrade torch.

**4. The two UIs:**
```bash
cd SIS/frontend_sis && npm install
cd marsad/frontend && npm install
```

**5. Email, so the letters really arrive (optional).** For a demo, run Mailpit, a local mail
catcher, and add `SMTP_HOST=localhost`, `SMTP_PORT=1025`, `SMTP_STARTTLS=false` and
`SMTP_FROM=Mrsad <mrsad@example.org>` to `marsad/backend/.env`:
```bash
docker run -d --name mailpit -p 1025:1025 -p 8025:8025 axllent/mailpit
```
Messages then appear at <http://localhost:8025>. **WhatsApp** needs a Twilio account
(`TWILIO_*` in the same file; the sandbox is fine). Without it, every WhatsApp attempt is
recorded as *failed*, with the reason — on purpose, so a missing setting is never mistaken for a
sent message.

## Running it
Four processes, in this order (the databases are already up):
```bash
cd SIS/backend_sis  && npm run dev                                          # :4000
cd SIS/frontend_sis && npm run dev                                          # :5173
cd marsad/backend   && .venv/Scripts/python -m uvicorn app.main:app --port 8000   # :8000, ONE worker
cd marsad/frontend  && npm run dev                                          # :5174
```
Open <http://localhost:5174>. The API's startup log says whether face recognition is ready, and
names any notification channel that is not set up. <http://localhost:8000/api/health> reports
the same.

## A first demo, step by step
Plan on 15–20 minutes, with the presenter's own face as the student being recognised.

> **Since 2026-11-07** both sign-ins below use the one sign-in form: type the email and password
> and choose **Login** (the Platform Admin and the director alike).

1. **Onboard the university.** On <http://localhost:5174>, choose *Login as Admin* and sign in
   as the Platform Admin. Onboard the university with the id `db:seed` printed and the timezone
   `Asia/Beirut`. Mrsad syncs the students, courses and timetable from the SIS. Sign out.
2. **Set up as the director.** Choose *Login with SIS*, which opens the SIS's own sign-in page,
   and sign in as `director@…`. In the menu under the director's name:
   - **Absence automation:** pick a course, for example CS401, and set warning 1, drop 2,
     ask again 1, so the demo reaches every step quickly.
   - **Face enrollment:** pick a student on that course, for example Sara Nassar, and enroll
     *the presenter's* face. Start the camera and take 3–5 photos, turning slightly between
     them. Then use **Check it works**: it should say *Recognised*.
3. **Take attendance as the instructor** (`ahmad.khalil@…`, who teaches CS401).
   - Mrsad detects the session happening *now* from the SIS timetable, so there is no course to
     pick. If nothing is scheduled at this moment, add an **extra session** covering now on the
     Attendance page.
   - **Take attendance → Start camera.** The presenter is marked present within a few seconds,
     as *AI · unreviewed*. Click Confirm.
   - Everyone else is listed as *Not seen yet*, not absent. **End session**, then **Finalize
     attendance**: only now do the absences exist. The warning letters appear in Mailpit.
4. **Run an exam.** On **Proctoring**, tick CS401-A and **Start exam**, then **Start camera**.
   - The presenter shows as *seen*. Click **Settle the register now**: everyone else is marked
     absent and notified.
   - While it runs, hold a phone up for a few seconds, or have someone lean into the seat. A flag
     appears under *Flagged for review*: **Confirm** or **Dismiss** it. It is a flag, not a
     verdict.
   - To show a second camera: *Get a pairing code*, open `http://localhost:5174/camera` in
     another tab, and enter it.
   - **End exam.**
5. **Decide on a drop.** The dashboard now shows *Needs your decision*, grouped by course.
   - **No** keeps the student and sends them a reminder.
   - **Yes** drops them **in the SIS first**, then in Mrsad. This is a real write to your SIS
     database; re-enroll the student in the SIS console afterwards if you want them back.
6. **Reports.** The semester summary, a single day, and the exam report. They are read when
   opened and never emailed.
7. **A student's view.** Sign in as one of the absent students, such as `karim.aoun@…`. They
   see their own record and no one else's. Help is written for students too.

### What to tell someone before they demo it
- **Use Chrome on `localhost`.** Browsers only allow the camera on localhost or https. Allow the
  camera when asked.
- **Enroll and check the presenter's face beforehand**, in the demo room's light. Recognition
  wants a clear, lit face at a sensible distance; a face far across a room is not what the
  camera path was built for.
- **One CPU handles one camera comfortably.** One face is recognised in a couple of seconds, but
  a sixteen-seat frame runs at about one frame a second. Every rule is measured in seconds, so
  it is slower, not wrong.
- **"There is no session scheduled right now" is correct behaviour, not a bug.** The timetable
  is read in the university's timezone. Add an extra session.
- **Nothing is final until Finalize.** Exam absences become final when the register settles.
- **"Face not visible" needs 25 seconds without a face**, because students look down to write.
  Someone writing steadily for half a minute will be flagged — for review, never as a
  conclusion.
- **WhatsApp shows "failed" without Twilio credentials.** That is the design: nothing is
  reported as sent unless it was.
- **Yes really drops the student in the SIS.** The SIS console can re-enroll them.
- **A finalized session cannot be edited**, so review the list before clicking Finalize.
- For a clean re-run, point both APIs at fresh databases (below) rather than wiping the team's.

## Tests
| What | Where | Command |
|---|---|---|
| SIS API | `SIS/backend_sis` | `npm test` (uses the `sis_test` database), `npm run lint` |
| SIS UI | `SIS/frontend_sis` | `npm test`, `npm run lint`, `npm run build` |
| Mrsad API | `marsad/backend` | `.venv/Scripts/python -m pytest` (uses `mrsad_test`; `tests/live` runs only if the SIS is up, and expects a freshly seeded SIS), `ruff check .`, `mypy` |
| Mrsad UI | `marsad/frontend` | `npm test`, `npm run lint`, `npm run build` |
| End to end | `marsad/frontend`, `SIS/frontend_sis` | `npm run e2e` — see below |

### The end-to-end suite
`marsad/frontend/e2e/full-chain.spec.js` drives the whole platform through both UIs against
every real service and the real face model, as the demo above does:
- onboarding, thresholds, enrollment by camera, and live attendance with Finalize;
- warning letters, an exam with a paired camera, and the notices;
- a No and a Yes, the reports, and a student's view.

Chromium's webcam is replaced by a video built from real photographs of one person in the LFW
dataset. `make_y4m.py` reads them from `~/scikit_learn_data/lfw_home/lfw_funneled/`. To download
them once, run
`backend/.venv/Scripts/python -c "from sklearn.datasets import fetch_lfw_pairs; fetch_lfw_pairs(funneled=True)"`
from `marsad/`. `security.spec.js` checks the running stack's headers,
CORS, token handling and rate limits.

The chain **writes to both systems**, so it only runs with `E2E_ALLOW_MUTATIONS=1` and
`E2E_ALLOW_SIS_MUTATIONS=1`. Run it against throwaway databases, never the team's:
```bash
# throwaway databases and mail (any free ports)
docker run -d --name e2e-sis-db   -e POSTGRES_USER=sis   -e POSTGRES_PASSWORD=e2e -e POSTGRES_DB=sis   -p 15433:5432 postgres:17
docker run -d --name e2e-mrsad-db -e POSTGRES_USER=mrsad -e POSTGRES_PASSWORD=e2e -e POSTGRES_DB=mrsad -p 15434:5432 pgvector/pgvector:pg17
docker run -d --name e2e-mail -p 1025:1025 -p 8025:8025 axllent/mailpit

# the SIS on them (environment variables override .env)
cd SIS/backend_sis
export DATABASE_URL=postgresql://sis:e2e@localhost:15433/sis
npx prisma migrate deploy && npm run db:seed && npm start

# Mrsad on them
cd marsad/backend
export DATABASE_URL=postgresql+asyncpg://mrsad:e2e@localhost:15434/mrsad
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m app.cli create-platform-admin --email admin@e2e.example.org
SMTP_HOST=localhost SMTP_PORT=1025 SMTP_STARTTLS=false SMTP_FROM="Mrsad <mrsad@e2e.example.org>" \
  .venv/Scripts/python -m uvicorn app.main:app --port 8000

# both UIs: npm run dev in each, or the production builds (npm run build) behind their nginx
# configs (marsad/frontend/nginx.conf, SIS/frontend_sis/deploy/nginx.conf)

# the two camera videos (from marsad/). <videos> is an absolute folder outside the repo, written
# the way Chrome expects it on your OS (on Windows, for example C:/temp/mrsad-e2e, not /tmp/...)
backend/.venv/Scripts/python frontend/e2e/make_y4m.py Abdullah_Gul <videos>/enroll.y4m --limit 3 --seconds 6
backend/.venv/Scripts/python frontend/e2e/make_y4m.py Abdullah_Gul <videos>/camera.y4m --skip 3 --seconds 12

# run (from marsad/frontend), then the SIS's own specs (from SIS/frontend_sis)
E2E_PASSWORD=<SEED_PASSWORD> E2E_ADMIN_EMAIL=admin@e2e.example.org E2E_ADMIN_PASSWORD=<it> \
E2E_ENROLL_Y4M=<videos>/enroll.y4m E2E_CAMERA_Y4M=<videos>/camera.y4m \
E2E_ALLOW_MUTATIONS=1 E2E_ALLOW_SIS_MUTATIONS=1 PW_CHANNEL=chrome npm run e2e
E2E_PASSWORD=<SEED_PASSWORD> E2E_ALLOW_MUTATIONS=1 PW_CHANNEL=chrome npm run e2e

# afterwards: stop the processes, then
docker rm -f e2e-sis-db e2e-mrsad-db e2e-mail
```
Run the chain on a fresh stack each time, because it onboards the university. Run the SIS's
specs after Mrsad's: they add a course to the SIS.

## Deploying
There is no production deployment in this repository, but every requirement is written down in
[ARCHITECTURE.md §10.7](marsad/docs/ARCHITECTURE.md): TLS, the nginx configs
(`marsad/frontend/nginx.conf`, `SIS/frontend_sis/deploy/nginx.conf`), exact CORS origins, `ENVIRONMENT=production`, a single API worker, and secrets
from a secret store. There is deliberately no full-stack compose file; §10.8 explains why.

## Where to read more
- [marsad/docs/PROGRESS.md](marsad/docs/PROGRESS.md) — the current state, every check performed,
  and **the known limitations with the decision behind each**
- [marsad/docs/ARCHITECTURE.md](marsad/docs/ARCHITECTURE.md) — what is built and how it works
- [marsad/docs/IMPLEMENTATION_PLAN.md](marsad/docs/IMPLEMENTATION_PLAN.md) — the plan and every
  technical decision (§16)
- [marsad/docs/ML_EVALUATION.md](marsad/docs/ML_EVALUATION.md) — how the face model was chosen
- `marsad/project idea/MRSAD_PROJECT_DOCUMENTATION.md` — the specification (read-only)
