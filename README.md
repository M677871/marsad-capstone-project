# Marsad

**AI-assisted classroom attendance and exam proctoring, built as an extension to a university's
Student Information System.**

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-CPU%20inference-EE4C2C?logo=pytorch&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-8-646CFF?logo=vite&logoColor=white)
![Node.js](https://img.shields.io/badge/Node.js-22-5FA04E?logo=nodedotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

A classroom camera recognises students and **drafts** the attendance register. The instructor
reviews it and clicks **Finalize**. Repeated absences send warning letters and eventually ask
the instructor whether to drop the student. In exams, a room camera takes the register and
**flags** situations for review: a phone, a second person in a seat, a face out of view for
too long. Each flag comes with a short evidence clip. **Nothing the model produces is final
until a person confirms it.**

Marsad plugs into a university's Student Information System (SIS). This repository includes a
**mock SIS** that plays that part. The two are completely separate systems: separate code and
separate databases, linked only by HTTP. Marsad reads from the SIS and writes to it exactly
once: dropping a student, after an instructor says Yes.

## Features

- **Passive attendance.** Faces are recognised from the webcam, and a student needs 3 confident
  sightings within 10 seconds before being marked. Borderline matches become suggestions, never
  marks.
- **The right session, automatically.** Marsad reads the SIS timetable in the university's
  timezone, so instructors never pick a course. They can add extra sessions.
- **Exam proctoring per seat.** Automatic pre-attendance with a grace window, seat zones,
  face-not-visible / extra-person / phone checks measured in seconds, and evidence clips
  watched only inside Marsad.
- **Absence automation.** A warning letter (email + WhatsApp) at a threshold, then an
  in-platform drop decision. A Yes drops the student in the SIS first, then in Marsad.
- **Reports, always pulled:**
  - the post-exam report;
  - the daily digest;
  - the semester summary;
  - the course history;
  - a student's own record.
- **Safe enrollment.** 3–5 photos, consistency and duplicate-face checks, and twins confirmed by
  a director. Only vectors are stored, never photos.
- **Accounts.** One sign-in page for every role. University users sign in with their SIS
  account (RS256 tokens), and the Platform Admin has the only local account.

## Architecture

![System design](marsad/docs/design/01-system-design.svg)

More diagrams are in [marsad/docs/design/](marsad/docs/design/):
- ERDs;
- sign-in;
- the backend;
- the ML pipeline, including the twin rule;
- attendance and proctoring sequences;
- the frontend;
- deployment.

## Screenshots

| | |
|---|---|
| ![Sign-in](marsad/docs/screenshots/login.png) **Sign-in:** one form for every role | ![Instructor dashboard](marsad/docs/screenshots/instructor-dashboard.png) **Dashboard:** a pending drop decision and today's session |
| ![Attendance](marsad/docs/screenshots/attendance.png) **Attendance:** the session detected for right now, and extra sessions | ![Proctoring](marsad/docs/screenshots/proctoring.png) **Proctoring:** start an exam over one or more sections |
| ![Reports](marsad/docs/screenshots/reports.png) **Reports:** a course's semester overview against its thresholds | ![Enrollment](marsad/docs/screenshots/enrollment.png) **Enrollment:** director only; photos are discarded |
| ![Student record](marsad/docs/screenshots/student-record.png) **Student:** only their own record | ![Platform Admin](marsad/docs/screenshots/admin-console.png) **Platform Admin:** onboarding universities |

The screenshots were taken after the end-to-end run, on the demo university's seed data.

## Repository layout

| Path | What | Port |
|---|---|---|
| `marsad/backend/` | Marsad API (Python, FastAPI, SQLAlchemy, pgvector) | 8000 |
| `marsad/frontend/` | Marsad dashboard (React) | 5174 |
| `marsad/ML/` | the inference package `mrsad_ml`, evaluation scripts, the Colab training notebook | — |
| `marsad/infra/` | production Dockerfiles, `docker-compose.prod.yml`, Caddy, AWS scripts | — |
| `marsad/docs/` | the documentation, diagrams, UI reference, screenshots, ML results | — |
| `SIS/backend_sis/` | mock SIS API (Node, Express, Prisma) | 4000 |
| `SIS/frontend_sis/` | mock SIS director console | 5173 |
| `start.sh`, `stop.sh`, `scripts/` | start and stop everything locally (Windows, Git Bash) | — |

The development databases run in Docker: the SIS on **5433**, and Marsad (PostgreSQL + pgvector)
on **5434**.

## What you need

- **Docker** (Docker Desktop on Windows).
- **Node 22** and npm.
- **Python 3.13** (on Windows the launcher is `py`).
- **Chrome** (or Edge) for the camera pages, and a webcam for a live demo.
- **Internet on Marsad's first start.** It downloads the stock VGGFace2 weights into torch's cache,
  and YOLO's `yolo11n.pt` if it is missing. Neither is in git.

Nothing here trains a model. Inference runs on the CPU.

## First-time setup

Every `.env` below is created by copying the `.env.example` next to it, and each variable is
documented there. No `.env` is ever committed.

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
npm run keys:generate   # the RS256 key pair the SIS signs logins with (keys/, git-ignored)
npm run db:migrate
npm run db:seed         # "Demo University": a director, two instructors, eight students
```
`db:seed` prints the university's id, which you need once, when Marsad onboards it. Running it
again on a seeded database only prints the id.

**3. The Marsad API** (`marsad/backend`):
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
pip warns that facenet-pytorch "requires torchvision<0.18". That is expected; don't downgrade
torch.

**4. The two UIs:**
```bash
cd SIS/frontend_sis && npm install
cd marsad/frontend && npm install
```

**5. Email (optional).** For a demo, run Mailpit, a local mail catcher:
```bash
docker run -d --name mailpit -p 1025:1025 -p 8025:8025 axllent/mailpit
```
Then add these lines to `marsad/backend/.env`:
```
SMTP_HOST=localhost
SMTP_PORT=1025
SMTP_STARTTLS=false
SMTP_FROM=Marsad <marsad@example.org>
```
Letters appear at <http://localhost:8025>.

**WhatsApp** needs a Twilio account (`TWILIO_*`; the sandbox is fine). Without one, every
WhatsApp attempt is recorded as *failed* with the reason. Nothing is ever reported as sent when
it wasn't.

> **Seeded the SIS before the demo names changed?** Rename the demo people in place, without
> reseeding, from `SIS/backend_sis`:
> ```bash
> node scripts/rename-demo-people.js --dry-run   # shows what would change
> node scripts/rename-demo-people.js
> ```

## Running it

```bash
bash start.sh          # starts both databases and opens the four apps in their own windows
bash stop.sh           # stops the four apps (add --all to stop the databases too)
```

Or by hand, in four terminals (with the databases already up):
```bash
cd SIS/backend_sis  && npm start                                                # :4000
cd SIS/frontend_sis && npm run dev                                              # :5173
cd marsad/backend   && .venv/Scripts/python -m uvicorn app.main:app --port 8000 # :8000, ONE worker
cd marsad/frontend  && npm run dev                                              # :5174
```

Run the SIS API with `npm start`, not `npm run dev`. On Windows, `node --watch` (what `dev` runs)
also restarts the server when a file is only *read*, because reading changes its last-access time.
The first request with a body (normally your first login) loads a module for the first time, the
watcher restarts the SIS mid-request, and Marsad answers "The SIS is unreachable". Restart the SIS
yourself after changing its code.

Open <http://localhost:5174>. <http://localhost:8000/api/health> shows whether face recognition
is ready and which notification channels are set up.

### On a phone (same Wi-Fi)

```bash
bash scripts/dev-phone.sh        # Ctrl+C stops what it started
```

It runs on Windows (Git Bash), macOS and Linux, after the same first-time setup as `start.sh`.
Nothing in it is machine-specific:
- It finds this computer's Wi-Fi address itself (override with `LAN_IP=…`).
- It starts the Marsad API and UI listening on the network, with the UI pointed at that address.
- It prints the address to type into Safari on the phone, for example `http://192.168.0.196:5174`.

Stop the normal stack first (`bash stop.sh`), because the ports are the same; a running SIS is
reused. Change the ports with `UI_PORT`, `API_PORT` and `SIS_PORT`. Arguments after the script name
go to Vite. `bash scripts/dev-phone.sh --help` explains every step, including what to do on the
phone.

Over plain http the phone cannot use its camera (browsers require https), and passwords cross the
Wi-Fi unencrypted, so use a trusted network and demo accounts. On Windows, allow node.exe and
python.exe through the firewall on a network set to Private.

## Demo accounts and what each role does

Every SIS account's password is the `SEED_PASSWORD` from `SIS/backend_sis/.env`.

| Role | Account | What to try |
|---|---|---|
| Platform Admin | the email you gave `create-platform-admin` | onboard "Demo University" (the id `db:seed` printed, timezone `Asia/Beirut`); run a sync |
| Director: **Amine Bitar** | `director@demo-university.example` | **Face enrollment** (3–5 photos, then *Check it works*); **Absence automation** thresholds per course; every report |
| Instructor: **Dr. Charbel Fakhri** | `charbel.fakhri@demo-university.example` | CSIS222 A/B (Mon and Fri 08:00–09:30), CS401 A (Tue and Thu 11:00–12:30): attendance, exams, drop decisions |
| Instructor: **Dr. Hamid El Debs** | `hamid.eldebs@demo-university.example` | CSIS290 A (Wed 14:00–15:30) |
| Student | `sara.nassar@…`, `karim.aoun@…`, `maya.fares@…`, `omar.chami@…`, `lea.mansour@…`, `jad.karam@…`, `nour.hajj@…`, `tarek.salem@…` (all `@demo-university.example`) | their own attendance and exam record, and Help |

**A 15-minute demo:**
1. **Admin.** Sign in as the Platform Admin and onboard the university. Sign out.
2. **Director.** Set CS401's thresholds to warning 1, drop 2, re-ask 1, so the demo reaches
   every step quickly. Enroll the presenter's face as Sara Nassar.
3. **Instructor (Dr. Charbel Fakhri).** Open **Attendance**. If no class is on right now, add an
   **extra session** that covers now. Then:
   1. **Take attendance → Start camera.** The presenter is marked *AI, unreviewed*.
   2. **End session → Finalize.** Only now do absences exist, and the warning letters go out.
4. **Exam.** On **Proctoring**, start an exam for CS401-A and start the camera. Hold up a phone
   for a few seconds: a flag appears with its clip. **Confirm** or **Dismiss** it.
5. **Drop decision.** The dashboard asks. **No** sends the student a reminder. **Yes** drops them
   in the SIS first, then in Marsad.
6. **Reports, then a student.** Open the reports, then sign in as an absent student: they see
   only themselves.

**Good to know:**
- **The camera needs `localhost` or HTTPS.**
- **"There is no session scheduled right now" is correct behaviour** outside class times.
- **"Face not visible" needs 25 seconds without a face,** because students look down to write.
- **A finalized session can't be edited,** so review it before clicking Finalize.

## Tests

| What | Where | Command |
|---|---|---|
| Marsad API | `marsad/backend` | `.venv/Scripts/python -m pytest` (uses `mrsad_test`; `tests/live` runs only when the SIS is up and freshly seeded), `ruff check .`, `mypy` |
| Marsad UI | `marsad/frontend` | `npm test`, `npm run lint`, `npm run build` |
| SIS API | `SIS/backend_sis` | `npm test` (uses `sis_test`), `npm run lint` |
| SIS UI | `SIS/frontend_sis` | `npm test`, `npm run lint`, `npm run build` |
| End to end | `marsad/frontend`, `SIS/frontend_sis` | `npm run e2e` (below) |

### The end-to-end suite

`marsad/frontend/e2e/full-chain.spec.js` drives the whole platform through both UIs against
every real service and the real face model. A video built from photos of one person in the
public LFW dataset stands in for the webcam. The chain **writes to both systems**, so run it
only against throwaway databases:

```bash
# throwaway databases and mail
docker run -d --name e2e-sis-db   -e POSTGRES_USER=sis   -e POSTGRES_PASSWORD=e2e -e POSTGRES_DB=sis   -p 15433:5432 postgres:17
docker run -d --name e2e-mrsad-db -e POSTGRES_USER=mrsad -e POSTGRES_PASSWORD=e2e -e POSTGRES_DB=mrsad -p 15434:5432 pgvector/pgvector:pg17
docker run -d --name e2e-mail -p 1025:1025 -p 8025:8025 axllent/mailpit

# the SIS on them (environment variables override .env)
cd SIS/backend_sis
export DATABASE_URL=postgresql://sis:e2e@localhost:15433/sis
npx prisma migrate deploy && npm run db:seed && npm start

# Marsad on them
cd marsad/backend
export DATABASE_URL=postgresql+asyncpg://mrsad:e2e@localhost:15434/mrsad
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m app.cli create-platform-admin --email admin@e2e.example.org
SMTP_HOST=localhost SMTP_PORT=1025 SMTP_STARTTLS=false SMTP_FROM="Marsad <marsad@e2e.example.org>" \
  .venv/Scripts/python -m uvicorn app.main:app --port 8000

# both UIs: npm run dev in each

# the two camera videos (from marsad/); <videos> is an absolute folder outside the repo
backend/.venv/Scripts/python -c "from sklearn.datasets import fetch_lfw_pairs; fetch_lfw_pairs(funneled=True)"
backend/.venv/Scripts/python frontend/e2e/make_y4m.py Abdullah_Gul <videos>/enroll.y4m --limit 3 --seconds 6
backend/.venv/Scripts/python frontend/e2e/make_y4m.py Abdullah_Gul <videos>/camera.y4m --skip 3 --seconds 12

# run (from marsad/frontend), then the SIS's own specs (from SIS/frontend_sis)
E2E_PASSWORD=<SEED_PASSWORD> E2E_ADMIN_EMAIL=admin@e2e.example.org E2E_ADMIN_PASSWORD=<it> \
E2E_ENROLL_Y4M=<videos>/enroll.y4m E2E_CAMERA_Y4M=<videos>/camera.y4m \
E2E_ALLOW_MUTATIONS=1 E2E_ALLOW_SIS_MUTATIONS=1 PW_CHANNEL=chrome npm run e2e
E2E_PASSWORD=<SEED_PASSWORD> E2E_ALLOW_MUTATIONS=1 PW_CHANNEL=chrome npm run e2e

# afterwards
docker rm -f e2e-sis-db e2e-mrsad-db e2e-mail
```

**When to run it:**
- **Use a fresh stack each time,** because the chain onboards the university.
- **Avoid the seeded class times:** Mon/Fri 07:00–09:35 and Tue/Thu 10:00–12:35, local time.
  The chain's extra session would overlap them.

`security.spec.js` is read-only and checks headers, CORS, token handling and rate limits.

## Deployment (optional)

Production uses its own Docker Compose stack (`marsad/infra/docker-compose.prod.yml`, project
`mrsad-prod`) behind Caddy with automatic HTTPS, on a single AWS EC2 instance. GitHub Actions
runs CI on every push and pull request, and has a manual deploy workflow. **None of it changes
the local setup above.**

The beginner's guide, from an AWS account to HTTPS, is in
[marsad/docs/deployment.md](marsad/docs/deployment.md).

## Documentation

| Document | What it covers |
|---|---|
| [project-overview.md](marsad/docs/project-overview.md) | what Marsad does and why: roles, workflows, rules |
| [backend.md](marsad/docs/backend.md) | the API: layout, endpoints, auth, runtime, configuration, tests |
| [frontend.md](marsad/docs/frontend.md) | the UI: layout, routes, sign-in, cameras, tests |
| [ml.md](marsad/docs/ml.md) | the models, thresholds, twins, proctoring checks, evaluation, limits |
| [deployment.md](marsad/docs/deployment.md) | optional production deployment on AWS |
| [design/](marsad/docs/design/) | numbered Mermaid diagrams with SVG exports |
| [tutorials/](marsad/docs/tutorials/) | step-by-step walkthroughs of attendance and proctoring |

### Legacy identifiers

The product name is **Marsad**. Some technical references retain the former spelling for compatibility.

| Location | Reason |
|---|---|
| `marsad/backend/app/core/auth/tokens.py`, `marsad/backend/app/core/config/sis.py`, `SIS/backend_sis/src/config.js` | Preserve the JWT issuers and audiences used by both applications and their fixtures. |
| `marsad/frontend/src/shared/auth/session.js`, `marsad/frontend/src/shared/hooks/useTheme.js`, `marsad/frontend/src/features/proctoring/components/LiveExam.jsx` | Preserve existing browser sessions, theme preferences, and exam acknowledgements. |
| `marsad/backend/app/features/absence_automation/services/drop_decision_service.py` | Preserve the drop order value recorded in audit logs. |
| `marsad/ML/pyproject.toml`, `marsad/ML/mrsad_ml/` and their importers | Preserve the installable distribution, Python import paths, and exported exception name. |
| `marsad/ML/evaluation/harness/` and `marsad/ML/senior.ipynb` | Preserve environment settings, cached data, deterministic evaluation splits, and saved checkpoint paths. |
| `.github/workflows/`, `marsad/infra/`, Compose files, env examples, nginx files, launch scripts and deployment docs | Preserve service and image names, volumes, database connection settings, environment keys, hostnames, and operational paths. |
| `marsad/docs/design/02-erd-mrsad.*`, design diagrams, tutorial citations, and the original specification reference | Preserve document links, diagram IDs, and historical branch and file names. |
| `marsad/docs/architecture/Marsad_Federated_Diagram.png` | Preserve the historical federation diagram and its embedded draw.io source. The current design is documented in `marsad/docs/design/03-auth-login.mmd`. |
| Test and end-to-end fixtures | Preserve test identities, hostnames, and expectations for the compatibility values above. |

To list the exact file and line for every remaining tracked text match and find legacy path names, run these read-only commands from the repository root.

```powershell
git grep -I -i -n -o mrsad
git ls-files | rg -i mrsad
```

## Team

**Supervisor:** Dr. Charbel Fakhri

**Contributors:** Miled Issa, George Frangieh, Abdallah Mawass
