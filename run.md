# Running Mrsad + Mock SIS

How to start and stop the whole project for day-to-day work, and what to do when it doesn't start.
First-time installation is in [README.md → First-time setup](README.md#first-time-setup); this page
assumes it is done: `.env` files created, `npm install` run, Mrsad's `.venv` built, both
databases migrated and the SIS seeded.

Commands are for **Git Bash**, run from the repo root (`C:\senior_project`). PowerShell differences
are noted where they matter.

**After pulling a change that adds a migration or a dependency**, update once before starting.
The evidence-clip change (2026-10-07) adds both: migration `f4888564ca02` and `imageio-ffmpeg`.
```bash
cd marsad/backend
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m alembic upgrade head
```

## Quick start: two scripts
Start Docker Desktop, then from Git Bash in the repo root:
```bash
bash start.sh        # start everything
bash stop.sh         # stop the four apps
bash stop.sh --all   # ... and the two databases too
```
**`start.sh` checks first**, and stops with an explanation if something is wrong:
- Docker is running;
- the ports are free, naming whatever holds one;
- `.venv` and `node_modules` exist.

**Then it starts everything in the right order:**
- the two databases;
- **one window per app**, as below. Each window shows that app's log, and Ctrl+C in it stops
  that app (answer `Y` to "Terminate batch job").

It finishes by printing the addresses and Mrsad's health. The windows run
`scripts/run-sis-api.cmd`, `run-sis-ui.cmd`, `run-mrsad-api.cmd` and `run-mrsad-ui.cmd`. Each
of those can also be double-clicked to start one app on its own.

**`stop.sh` closes those windows** together with everything running in them. It also ends a
Node or Python process of ours still listening on one of the four ports. A port held by Docker or
another program is reported, never killed.

The rest of this page is what the scripts do, step by step, for running the apps by hand or
finding out why something didn't start.

## 1. Before you start
1. **Docker Desktop is running.** `docker ps` should list containers, not an error.
2. **Both databases are up.** They come back by themselves when Docker starts. If not:
   ```bash
   docker compose -f SIS/docker-compose.yml up -d       # mock-sis-db, port 5433
   docker compose -f marsad/docker-compose.yml up -d    # mrsad-db,    port 5434
   ```
3. **Ports 4000, 5173, 5174 and 8000 are free.** Another project's container on 8000 is the usual
   culprit (`docker ps` shows it). Stop it with `docker stop <name>`, or see
   [Troubleshooting](#4-troubleshooting).

## 2. Start: four terminals, in this order
| # | What | Command | Ready when |
|---|---|---|---|
| 1 | SIS API | `cd SIS/backend_sis && npm run dev` | <http://localhost:4000/health> answers |
| 2 | SIS UI | `cd SIS/frontend_sis && npm run dev` | Vite prints `localhost:5173` |
| 3 | Mrsad API | `cd marsad/backend && .venv/Scripts/python -m uvicorn app.main:app --port 8000` | the log says `Application startup complete` |
| 4 | Mrsad UI | `cd marsad/frontend && npm run dev` | Vite prints `localhost:5174` |

**The Mrsad API must run with the project's virtual environment.**
- `py -m uvicorn …` or `python -m uvicorn …` runs your global Python, which has none of the
  project's packages. It fails with `ModuleNotFoundError: No module named 'mrsad_ml'`.
- Use `.venv/Scripts/python` as above. In PowerShell that is `.venv\Scripts\python -m uvicorn app.main:app --port 8000`.
- Or activate the environment first, then plain `python` works: `source .venv/Scripts/activate`
  in Git Bash, `.venv\Scripts\Activate.ps1` in PowerShell.
- Run **one** API process, without `--workers`. Live attendance and exam sessions are held in
  that process's memory, and it starts its own face-recognition worker. `--reload` works, but it
  restarts the API on every file save, which ends any live session and reloads the face model.

**Start the SIS API first** and wait until it answers. Mrsad syncs from the SIS at startup; if the
SIS isn't up yet, Mrsad logs `SIS sync failed … SIS is unreachable`. That is harmless: it retries
on its own schedule, or a director can press **Sync now**.

## 3. Check that it works
- <http://localhost:8000/api/health> should return:
  ```json
  {"status":"ok","checks":{"database":"ok","sis":"ok","face_recognition":"ready",
   "email":"not_configured","whatsapp":"not_configured"}}
  ```
  - `face_recognition` goes from `not_started` to `ready` once the model has loaded. The very
    first start downloads the face model's weights, so it needs internet once.
  - `email` and `whatsapp` say `configured` only once their settings are in `marsad/backend/.env`
    (see [Email](#email-optional)). Until then, every letter is recorded as *failed* with the
    reason, which is deliberate.
- Open <http://localhost:5174>. You should see **Login with SIS** and **Login as Admin**.

| Address | What it is |
|---|---|
| <http://localhost:5174> | Mrsad: directors, instructors, students, and the Platform Admin |
| <http://localhost:5173> | Mock SIS admin console, and its hosted sign-in page at `/login` |
| <http://localhost:8000/docs> | Mrsad API reference |
| <http://localhost:8000/api/health> | Mrsad health |
| <http://localhost:4000/health> | SIS health |

**Who to sign in as:**
- **Through "Login with SIS"**, use the seeded accounts:
  - `director@demo-university.example`;
  - instructors `ahmad.khalil@…` and `rana.saab@…`;
  - students such as `sara.nassar@…`, all `@demo-university.example`.

  Their password is `SEED_PASSWORD` in `SIS/backend_sis/.env`.
- **Through "Login as Admin"**, use the Platform Admin created with
  `.venv/Scripts/python -m app.cli create-platform-admin --email …`. If that password is lost,
  create another the same way.

The README's [first demo](README.md#a-first-demo-step-by-step) walks through every feature from
here.

### Email (optional)
To receive the warning letters locally, run Mailpit:
```bash
docker run -d --name mailpit -p 1025:1025 -p 8025:8025 axllent/mailpit
```
Add these to `marsad/backend/.env`, then restart the Mrsad API:
```
SMTP_HOST=localhost
SMTP_PORT=1025
SMTP_STARTTLS=false
SMTP_FROM=Mrsad <mrsad@example.org>
```
Letters then appear at <http://localhost:8025>. Each one takes about a second to send, because
Mailpit looks up the sender's hostname; starting it with `--smtp-disable-rdns` makes it instant.

## Stop
- **Everything at once:** `bash stop.sh`, or `bash stop.sh --all` to stop the databases too.
- **One app:** press Ctrl+C in its window or terminal.
- **The databases** keep running, which is fine. To stop them:
  `docker compose -f SIS/docker-compose.yml stop` and the same for `marsad/docker-compose.yml`.
- **Something started in the background:** find what holds the port, then end it and its children:
  ```bash
  netstat -ano | grep LISTENING | grep ':8000 '   # the last column is the PID
  taskkill //PID <pid> //T //F                    # PowerShell or cmd: taskkill /PID <pid> /T /F
  ```

## 4. Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError: No module named 'mrsad_ml'` (or `fastapi`, `torch`, …) | The API was started with the global Python | Use `.venv/Scripts/python -m uvicorn …`. If `.venv` was rebuilt, reinstall it as in the README, including `pip install -e ../ML` |
| `[WinError 10048]`, or "address already in use" on 8000 | Something else holds the port | Stop it. Or run Mrsad on another port and create `marsad/frontend/.env` with `VITE_MRSAD_API_URL=http://localhost:<port>`, then restart the Mrsad UI |
| `Port 5173 is already in use` or `5174 is already in use`, or `start.sh` says a port is in use by `node.exe` or `python.exe` | A dev server from an earlier session is still running. The UIs refuse to move to another port, because the SIS redirect and CORS settings name these exact ports | `bash stop.sh` |
| `docker` says `Docker Desktop is unable to start`. Docker's log says `WSL update required` | Docker Desktop needs a newer WSL | Run `wsl --update`, then restart Docker Desktop. This stops any running WSL distros |
| Mrsad log: `SIS sync failed … SIS is unreachable` | Mrsad started before the SIS API | Harmless. It retries; or a director presses **Sync now** |
| Health: `"sis":"unreachable"` | The SIS API is not running | Start it (step 1) |
| Health: `"face_recognition"` is not `ready` | The model is still loading, or its first download failed | Wait for `inference ready` in the API log. Check the internet connection on the first start |
| After Login with SIS: "Your university is not onboarded to Mrsad" | Mrsad's database has no university yet | Sign in as Platform Admin and onboard it with the id `npm run db:seed` prints (README, demo step 1) |
| No email arrives | SMTP is not configured | See [Email](#email-optional). WhatsApp needs Twilio settings |
| Browser console: `404` for `favicon.ico` | Neither UI ships a favicon | Harmless |
