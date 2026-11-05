# Mrsad + Mock SIS setup guide

This guide is for a fresh clone on Windows. It sets up both systems in this repository:

| System | URL | Purpose |
|---|---|---|
| Mock SIS API | <http://localhost:4000> | University data and SIS login |
| Mock SIS web UI | <http://localhost:5173> | SIS admin console and hosted login page |
| Mrsad API | <http://localhost:8000> | Attendance, absence automation, proctoring and reports |
| Mrsad web UI | <http://localhost:5174> | The dashboard used by all Mrsad users |

The SIS and Mrsad use separate PostgreSQL databases. Do not point them at the same database.

## 1. Install prerequisites

Install and start:

- Docker Desktop
- Node.js 22 or newer and npm
- Python 3.13
- Git
- Chrome or Edge
- A webcam if you want to test camera attendance or proctoring

Open **PowerShell** and clone the repository:

```powershell
git clone <repository-url> C:\senior_project
Set-Location C:\senior_project
```

The commands below assume the repository is in `C:\senior_project`. If you use another folder,
change the path in the commands.

## 2. Create all local configuration files

The following script creates the six required `.env` files:

- `SIS\.env`
- `SIS\backend_sis\.env`
- `SIS\frontend_sis\.env`
- `marsad\.env`
- `marsad\backend\.env`
- `marsad\frontend\.env`

It generates local-only database/service/JWT secrets. It asks you to choose the shared SIS demo
password and the Mrsad Platform Admin email. The Platform Admin password is entered interactively
when the account is created. The SIS password is written only to the ignored `.env` file, and the
Mrsad admin password is stored as a hash in the database.

Run this script from the repository root. Do not paste real production credentials into this
local setup.

```powershell
Set-Location C:\senior_project
$ErrorActionPreference = 'Stop'

function New-Secret {
    return ([guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N'))
}

function Read-RequiredValue([string]$Prompt, [int]$MinimumLength = 1) {
    do {
        $value = Read-Host $Prompt
        if ($value.Length -lt $MinimumLength) {
            Write-Host "Value must contain at least $MinimumLength characters." -ForegroundColor Yellow
        }
    } while ($value.Length -lt $MinimumLength)
    return $value
}

function Write-NewEnv([string]$Path, [string]$Content) {
    if (Test-Path $Path) {
        throw "$Path already exists. Keep it, or remove it manually and run this section again."
    }
    Set-Content -Path $Path -Value $Content -Encoding utf8NoBOM
    Write-Host "Created $Path"
}

$sisDbPassword = New-Secret
$sisServiceKey = New-Secret
$mrsadDbPassword = New-Secret
$adminJwtSecret = New-Secret
$seedPassword = Read-RequiredValue 'Choose the password for every seeded SIS account (8+ characters)' 8
$adminEmail = Read-RequiredValue 'Choose the Mrsad Platform Admin email'

Write-NewEnv 'SIS\.env' @"
SIS_DB_USER=sis
SIS_DB_PASSWORD=$sisDbPassword
SIS_DB_NAME=sis
SIS_DB_PORT=5433
"@

Write-NewEnv 'SIS\backend_sis\.env' @"
NODE_ENV=development
PORT=4000
DATABASE_URL=postgresql://sis:$sisDbPassword@localhost:5433/sis
PUBLIC_BASE_URL=http://localhost:4000
JWT_PRIVATE_KEY_PATH=keys/private.pem
JWT_PUBLIC_KEY_PATH=keys/public.pem
JWT_ISSUER=mrsad-mock-sis
JWT_EXPIRES_IN_SECONDS=28800
SERVICE_KEY=$sisServiceKey
ALLOWED_REDIRECT_URIS=http://localhost:5174/auth/callback
CORS_ORIGINS=http://localhost:5173
BCRYPT_ROUNDS=12
SEED_PASSWORD=$seedPassword
"@

Write-NewEnv 'SIS\frontend_sis\.env' @"
VITE_SIS_API_URL=http://localhost:4000
"@

Write-NewEnv 'marsad\.env' @"
MRSAD_DB_USER=mrsad
MRSAD_DB_PASSWORD=$mrsadDbPassword
MRSAD_DB_NAME=mrsad
MRSAD_DB_PORT=5434
"@

Write-NewEnv 'marsad\backend\.env' @"
ENVIRONMENT=development
DATABASE_URL=postgresql://mrsad:$mrsadDbPassword@localhost:5434/mrsad
DATABASE_ECHO=false
SIS_BASE_URL=http://localhost:4000
SIS_SERVICE_KEY=$sisServiceKey
SIS_JWT_ISSUER=mrsad-mock-sis
SIS_JWT_AUDIENCE=mrsad
SIS_TIMEOUT_SECONDS=10
SIS_MAX_CONCURRENT_REQUESTS=8
SIS_PUBLIC_KEY_TTL_SECONDS=3600
SIS_PUBLIC_KEY_REFETCH_MIN_SECONDS=30
SIS_SYNC_INTERVAL_MINUTES=15
SIS_LAZY_SYNC_MIN_INTERVAL_SECONDS=30
BRANDING_CACHE_SECONDS=300
ADMIN_JWT_SECRET=$adminJwtSecret
ADMIN_JWT_TTL_SECONDS=28800
ADMIN_LOGIN_MAX_FAILURES=5
ADMIN_LOGIN_WINDOW_SECONDS=300
BCRYPT_ROUNDS=12
CORS_ORIGINS=http://localhost:5174
FACE_CHECKPOINT_PATH=
FACE_CHECKPOINT_SOURCE=vggface2
INFERENCE_WORKERS=1
INFERENCE_TORCH_THREADS=2
INFERENCE_TIMEOUT_SECONDS=120
INFERENCE_WARMUP=true
INFERENCE_MULTI_FACE_CHANNELS_LAST=true
MTCNN_MARGIN=20
MTCNN_MIN_FACE_SIZE=40
MTCNN_MIN_PROBABILITY=0.95
MATCH_ACCEPT=0.47
MATCH_REVIEW=0.39
MATCH_MARGIN=0.05
MATCH_COMBINE=max
MATCH_TWO_PHOTO_AGREEMENT=true
CONFIRM_K=3
CONFIRM_WINDOW_SECONDS=10
ENROLL_MIN_PHOTOS=3
ENROLL_MAX_PHOTOS=5
ENROLL_CONSISTENCY=0.60
ENROLL_MAX_PHOTO_BYTES=8388608
ENROLL_QUALITY_GATE=false
DUPLICATE_SAME_IMAGE_SIMILARITY=0.97
DUPLICATE_LIKELY_SIMILARITY=
DUPLICATE_POSSIBLE_SIMILARITY=
TWIN_REVIEW_MARGIN=0.10
SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM=
SMTP_STARTTLS=true
SMTP_TIMEOUT_SECONDS=20
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_WHATSAPP_FROM=
TWILIO_TIMEOUT_SECONDS=20
YOLO_WEIGHTS=yolo11n.pt
YOLO_IMAGE_SIZE=640
YOLO_PERSON_CONFIDENCE=0.35
YOLO_PHONE_CONFIDENCE=0.25
PROCTOR_FACE_NOT_VISIBLE_SECONDS=25
PROCTOR_MULTIPLE_PERSONS_SECONDS=6
PROCTOR_PHONE_SECONDS=3
PROCTOR_COOLDOWN_SECONDS=60
CAMERA_CODE_MINUTES=180
CAMERA_PAIR_MAX_FAILURES=10
CAMERA_PAIR_WINDOW_SECONDS=600
TICKER_INTERVAL_SECONDS=15
CLIP_ENABLED=true
CLIP_SCOPE=zone
CLIP_PRE_ROLL_SECONDS=5
CLIP_POST_ROLL_SECONDS=5
CLIP_MAX_SECONDS=45
CLIP_BUFFER_MARGIN_SECONDS=3
CLIP_BUFFER_MAX_MEGABYTES=64
CLIP_ZONE_MARGIN=0.5
CLIP_FPS=5
CLIP_STORAGE_DIR=var/clips
CLIP_FFMPEG_PATH=
CLIP_ENCODER_PRESET=veryfast
CLIP_ENCODER_CRF=28
CLIP_ENCODE_TIMEOUT_SECONDS=120
CLIP_RETENTION_DISMISSED_DAYS=7
CLIP_RETENTION_KEPT_DAYS=90
CLIP_PURGE_INTERVAL_SECONDS=3600
"@

Write-NewEnv 'marsad\frontend\.env' @"
VITE_MRSAD_API_URL=http://localhost:8000
VITE_SIS_LOGIN_URL=http://localhost:5173/login
VITE_AUTH_CALLBACK_URL=http://localhost:5174/auth/callback
"@

Write-Host ''
Write-Host 'Configuration created.' -ForegroundColor Green
Write-Host "The shared SIS demo password is stored in SIS\backend_sis\.env."
Write-Host "The Platform Admin email is $adminEmail."
Write-Host "The Platform Admin password will be chosen when you run create-platform-admin."
```

The script deliberately does not save the admin password in a second file. The
`create-platform-admin` command below asks for it interactively.

## 3. Start the two databases

From `C:\senior_project`:

```powershell
docker compose -f SIS\docker-compose.yml up -d
docker compose -f marsad\docker-compose.yml up -d
docker ps
```

Wait until `mock-sis-db` and `mrsad-db` are running.

## 4. Install and seed the Mock SIS

```powershell
Set-Location C:\senior_project\SIS\backend_sis
npm install
npm run keys:generate
npm run db:migrate
npm run db:seed
```

`db:seed` prints the Demo University ID. Copy that ID somewhere safe; the Mrsad Platform Admin
uses it during onboarding. Running the seed again on the same database does not create duplicates.

## 5. Install and migrate Mrsad

Create the Python environment and install the API plus the inference package:

```powershell
Set-Location C:\senior_project\marsad\backend
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pip install -r requirements-ml.txt
.\.venv\Scripts\python -m pip install --no-deps -r requirements-nodeps.txt
.\.venv\Scripts\python -m pip install -e ..\ML
.\.venv\Scripts\python -m alembic upgrade head
```

The `--no-deps` option for `facenet-pytorch` is intentional. Do not downgrade the installed
Torch packages to satisfy its old torchvision metadata.

Create the only local Mrsad account:

```powershell
.\.venv\Scripts\python -m app.cli create-platform-admin --email <the-admin-email-you-chose>
```

When prompted, enter the Platform Admin password you chose in the configuration script.

## 6. Install both web UIs

```powershell
Set-Location C:\senior_project\SIS\frontend_sis
npm install

Set-Location C:\senior_project\marsad\frontend
npm install
```

## 7. Optional local email

Without SMTP or Twilio credentials, notification attempts are recorded as failed rather than
pretended to be sent. For local email testing, start Mailpit:

```powershell
docker run -d --name mailpit -p 1025:1025 -p 8025:8025 axllent/mailpit
```

Add these lines to `marsad\backend\.env`, then restart the Mrsad API:

```text
SMTP_HOST=localhost
SMTP_PORT=1025
SMTP_STARTTLS=false
SMTP_FROM=Mrsad <mrsad@example.org>
```

Open <http://localhost:8025> to read captured messages. WhatsApp requires a real Twilio account,
the Twilio WhatsApp sandbox, and a recipient who has joined that sandbox. Never put those
credentials in Git.

## 8. Run all four applications

Open four PowerShell windows. Start them in this order and leave each window running.

**Window 1 — SIS API**

```powershell
Set-Location C:\senior_project\SIS\backend_sis
npm run dev
```

**Window 2 — SIS web UI**

```powershell
Set-Location C:\senior_project\SIS\frontend_sis
npm run dev
```

**Window 3 — Mrsad API**

```powershell
Set-Location C:\senior_project\marsad\backend
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Use one API worker only. Live camera sessions and the event hub are held in that process.

**Window 4 — Mrsad web UI**

```powershell
Set-Location C:\senior_project\marsad\frontend
npm run dev
```

Check:

- <http://localhost:4000/health>
- <http://localhost:8000/api/health>
- <http://localhost:5174>

The first Mrsad start may download the stock face-recognition weights. The first proctoring
run may download YOLO weights. This is inference only; no training is performed locally.

## 9. Accounts and how to log in

### SIS accounts: director, instructors and students

These are created by `npm run db:seed`. **Every seeded SIS account uses the value of
`SEED_PASSWORD` in `SIS\backend_sis\.env`.** There is no single password printed in this guide,
because each clone should choose its own password.

| Role | Email |
|---|---|
| Director | `director@demo-university.example` |
| Instructor | `ahmad.khalil@demo-university.example` |
| Instructor | `rana.saab@demo-university.example` |
| Student | `sara.nassar@demo-university.example` |
| Student | `karim.aoun@demo-university.example` |
| Student | `maya.fares@demo-university.example` |
| Student | `omar.chami@demo-university.example` |
| Student | `lea.mansour@demo-university.example` |
| Student | `jad.karam@demo-university.example` |
| Student | `nour.hajj@demo-university.example` |
| Student | `tarek.salem@demo-university.example` |

To use one of these roles in Mrsad:

1. Open <http://localhost:5174>.
2. Choose **Login with SIS**.
3. The browser opens the SIS hosted login at <http://localhost:5173/login>.
4. Enter the role's email and the shared `SEED_PASSWORD`.
5. After successful login, the SIS redirects to Mrsad at
   `http://localhost:5174/auth/callback`.

The same SIS credentials can be used directly in the SIS UI. Students, instructors and directors
do not have local Mrsad passwords or local Mrsad accounts.

### Mrsad Platform Admin

The Platform Admin is the only account stored in the Mrsad database. It is the email and password
you entered when running `create-platform-admin`.

To use it:

1. Open <http://localhost:5174>.
2. Choose **Login as Admin**.
3. Enter the Platform Admin email and password.
4. Use the admin console to onboard the Demo University.
5. Enter the university ID printed by `npm run db:seed`.
6. Enter `Asia/Beirut` as the university timezone for the seeded timetable.
7. Run the initial SIS sync when prompted.
8. Sign out before testing a director, instructor or student.

The Platform Admin can manage university onboarding and synchronization, but its token cannot
access university academic data. A SIS token cannot log in as the Platform Admin.

If the Platform Admin password is lost, create another local admin:

```powershell
Set-Location C:\senior_project\marsad\backend
.\.venv\Scripts\python -m app.cli create-platform-admin --email another-admin@example.org
```

## 10. Suggested first run

After onboarding and synchronization:

1. Sign in as the director. Configure absence thresholds for a course and enroll a face for a
   demo student using the camera.
2. Sign in as `ahmad.khalil@demo-university.example` as the instructor. Open Attendance during
   one of that instructor's scheduled times, start the camera, review the AI draft, end the
   session and finalize it.
3. Use Proctoring for a CS401 exam. Start the exam, start the camera, review flags, settle the
   register and end the exam.
4. Answer a drop decision with **No** to keep the student and send a reminder, or **Yes** to
   delete the enrollment in the SIS first and then mark it dropped in Mrsad.
5. Open Reports as the appropriate SIS role.

The seeded schedule is:

- `ahmad.khalil@demo-university.example`: CSIS222 sections A/B and CS401-A
- `rana.saab@demo-university.example`: CSIS290-A

Attendance auto-detects the current day/time and does not offer arbitrary course picking. If no
session is scheduled at the current time, create an extra session from the Attendance page.

## 11. Stop and restart

Stop each app with `Ctrl+C` in its PowerShell window. Stop the databases when needed:

```powershell
docker compose -f SIS\docker-compose.yml stop
docker compose -f marsad\docker-compose.yml stop
```

To start them again:

```powershell
docker compose -f SIS\docker-compose.yml up -d
docker compose -f marsad\docker-compose.yml up -d
```

Do not delete the Docker volumes unless you intentionally want to erase the seeded SIS and Mrsad
data. If you do reset a database, run its migrations and seed/onboarding steps again.

## 12. Common problems

| Problem | Fix |
|---|---|
| Mrsad says the SIS is unavailable | Start the SIS API first and verify <http://localhost:4000/health>. |
| Mrsad cannot sync | Check that `SIS_SERVICE_KEY` in `marsad\backend\.env` exactly matches `SERVICE_KEY` in `SIS\backend_sis\.env`. |
| Login redirects but fails | Check that the callback URL is exactly `http://localhost:5174/auth/callback` in both frontend configuration and SIS `ALLOWED_REDIRECT_URIS`. |
| `ModuleNotFoundError` from the API | Start it with `.\.venv\Scripts\python`, not a global Python installation. |
| Port already in use | Stop the old process, then restart the affected app. The expected ports are 4000, 5173, 5174, 8000, 5433 and 5434. |
| Face recognition is not ready | Allow the first-start model download to finish and check `/api/health`. |
| Email is not visible | Start Mailpit, add the SMTP settings, restart the API, and use <http://localhost:8025>. |

For the complete feature walkthrough and day-to-day start/stop commands, see
[README.md](README.md) and [run.md](run.md).
