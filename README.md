<a id="readme-top"></a>

<p align="center">
  <img src=".github/assets/uob-logo.png" alt="University of Balamand" height="130">
  &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/marsad-logo-dark.png">
    <img src=".github/assets/marsad-logo-light.png" alt="Marsad" height="130">
  </picture>
</p>

<h1 align="center">Marsad</h1>

<p align="center">
  <b>AI-assisted classroom attendance and in-person exam proctoring for universities,<br>
  built as an extension of the university's Student Information System.</b>
</p>

<p align="center">
  <b>BS Project Report: Final Report</b><br>
  A report submitted in part fulfilment of the degree of <b>BSc in Computer Science</b>
</p>

<p align="center">
  <b>Supervisor:</b> Dr. Charbel Fakhri (<a href="https://github.com/charbelfakhry">@charbelfakhry</a>)<br>
  <b>Team:</b>
  Miled Issa (<a href="https://github.com/M677871">@M677871</a>)
  · George Frangieh (<a href="https://github.com/Franovski">@Franovski</a>)
  · Abdallah El Mawas (<a href="https://github.com/abdallahelmawas-hub">@abdallahelmawas-hub</a>)<br>
</p>

<p align="center">
  Department of Computer Science · Faculty of Arts and Sciences · University of Balamand<br>
  December 2026 <!-- TODO: confirm the submission date -->
</p>

<p align="center">
  <a href="https://youtu.be/L3FaATmxPUI"><img src="https://img.shields.io/badge/%E2%96%B6%20Live%20demo-YouTube-FF0000?logo=youtube&logoColor=white" alt="Live demo on YouTube" height="28"></a><br>
  <b><a href="https://youtu.be/L3FaATmxPUI">Watch the live demo</a></b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white" alt="Python 3.13">
  <img src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/PostgreSQL-17%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL 17 + pgvector">
  <img src="https://img.shields.io/badge/PyTorch-CPU%20inference-EE4C2C?logo=pytorch&logoColor=white" alt="PyTorch CPU inference">
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black" alt="React 19">
  <img src="https://img.shields.io/badge/Vite-8-646CFF?logo=vite&logoColor=white" alt="Vite 8">
  <img src="https://img.shields.io/badge/Node.js-22-5FA04E?logo=nodedotjs&logoColor=white" alt="Node.js 22">
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white" alt="Docker Compose">
  <br>
  <img src="https://img.shields.io/badge/Swagger-OpenAPI%203.1-85EA2D?logo=swagger&logoColor=black" alt="Swagger OpenAPI 3.1">
  <img src="https://img.shields.io/badge/Postman-API%20testing-FF6C37?logo=postman&logoColor=white" alt="Postman API testing">
  <img src="https://img.shields.io/badge/Figma-UI%20design-F24E1E?logo=figma&logoColor=white" alt="Figma UI design">
  <img src="https://img.shields.io/badge/Git-version%20control-F05032?logo=git&logoColor=white" alt="Git version control">
  <img src="https://img.shields.io/badge/GitHub-PRs%20%26%20reviews-181717?logo=github&logoColor=white" alt="GitHub pull requests and reviews">
  <a href="marsad/ML/senior.ipynb"><img src="https://img.shields.io/badge/Google%20Colab-GPU%20training-F9AB00?logo=googlecolab&logoColor=white" alt="Google Colab GPU training"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow" alt="License: MIT"></a>
</p>

---

## Table of contents

1. [Abstract](#abstract)
2. [Screenshots](#screenshots)
3. [System background](#system-background)
4. [Features by role](#features-by-role)
5. [System requirements](#system-requirements)
6. [System specifications and design](#system-specifications-and-design)
7. [AI evaluation results](#ai-evaluation-results)
8. [Tech stack](#tech-stack)
9. [API documentation](#api-documentation)
10. [Getting started](#getting-started)
11. [Project structure](#project-structure)
12. [SDLC and project management](#sdlc-and-project-management)
13. [Capstone project: courses that helped us](#courses-that-helped-us)
14. [Tutorials and learning resources](#tutorials-and-learning-resources)
15. [Problems encountered](#problems-encountered)
16. [Known issues and future works](#known-issues-and-future-works)
17. [References](#references)
18. [Glossary](#glossary)
19. [Team, acknowledgments and license](#team-acknowledgments-and-license)

---

<a id="abstract"></a>

## 1. 📄 Abstract

Universities still take attendance by roll call and proctor exams with one invigilator for a whole
hall. **Marsad** is a web platform that automates classroom attendance and assists in-person exam
proctoring with computer vision, while keeping a person in charge of every decision. A browser camera
streams frames to a FastAPI backend: MTCNN finds faces, InceptionResnetV1 turns each one into a
512-number embedding, and PostgreSQL with pgvector matches it against the class roster to **draft**
the register, which the instructor reviews and finalizes. During exams, YOLO11n and per-seat rules
**flag** a missing face, a second person or a phone, each with a short evidence clip that the
instructor confirms or dismisses. Repeated absences send email and WhatsApp warnings and then raise
an in-platform drop decision, which is written back to the university's Student Information System,
simulated here by a separate mock SIS. We followed the Waterfall model, from proposal and
specification through design, implementation, testing and an AWS deployment. The main obstacles were
CPU-only inference, a fine-tuned model that lost to stock VGGFace2 weights, and false accepts in live
recognition. Future work includes liveness detection, dedicated classroom cameras and validation on
labelled exam footage.

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="screenshots"></a>

## 2. 🖼️ Screenshots

▶️ **Live demo:** [watch Marsad in use on YouTube](https://youtu.be/L3FaATmxPUI).

| | |
|:---:|:---:|
| <a href=".github/assets/screenshots/instructor-dashboard.png"><img src=".github/assets/screenshots/instructor-dashboard.png" alt="Instructor dashboard" width="420"></a><br>**Instructor dashboard:** today's session and a pending drop decision | <a href=".github/assets/screenshots/attendance.png"><img src=".github/assets/screenshots/attendance.png" alt="Attendance" width="420"></a><br>**Attendance:** the session detected for right now, and extra sessions |
| <a href=".github/assets/screenshots/proctoring.png"><img src=".github/assets/screenshots/proctoring.png" alt="Proctoring" width="420"></a><br>**Proctoring:** starting an exam over one or more sections | <a href=".github/assets/screenshots/reports.png"><img src=".github/assets/screenshots/reports.png" alt="Reports" width="420"></a><br>**Reports:** a course's semester overview against its thresholds |

> All screenshots, by role, are in [marsad/docs/screenshots/](marsad/docs/screenshots/).

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="system-background"></a>

## 3. 🎯 System background

**The problem.** Roll calls take class time and are open to proxy attendance, and a single
proctor cannot watch every student in a large exam hall. Both tasks are recurring burdens on
instructors.

**The motivation.** Practically, to give that time back to teaching. Technically, to apply
embedding-based face recognition and object detection to a concrete problem with a measurable
evaluation (verification accuracy, false accept and false reject rates) rather than a subjective one.

**The proposal in brief.** Marsad uses passive, camera-based AI: enrolled students are recognized
without any action from them, and exams get an automatic pre-attendance check followed by per-seat
monitoring for three well-defined conditions. Every AI result is a draft or a flag for review; the
platform never declares that a student cheated. Marsad does not reimplement university
administration: people, courses, sections, timetables and rosters come from the university's
**Student Information System (SIS)** through an API. A mock SIS, built as a completely separate system
with its own stack and database, plays that role in this project.

**Objectives** (from the project proposal):

- Recognize students from a classroom camera and mark them present for the current session, with
  duplicate handling and combined sections.
- Run exams with automatic pre-attendance and continuous monitoring for three event types, each
  routed to the instructor as a flag, never an accusation.
- Automate the per-course absence policy: warning letters and a drop-decision workflow over email
  and WhatsApp.
- Provide in-platform reports (post-exam, daily, semester), filterable by semester and course.
- Enforce role-based access across four roles.
- Integrate with a working mock SIS through its API, demonstrating the separation of concerns.

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="features-by-role"></a>

## 4. 👥 Features by role

<table>
<tr>
<td valign="top" width="50%">

**🛠️ Platform Admin** (administrator or partner)
- Signs in with a local Marsad account (the only local accounts).
- Onboards a university by its SIS id and timezone; the first sync runs at once.
- Activates or deactivates a university, changes its timezone, runs **Sync now**.
- Lists platform accounts, adds partners, manages only their own account.
- Never sees university data.

</td>
<td valign="top" width="50%">

**🏛️ University Admin / Director**
- Signs in with the SIS account; sees every course and section of the university.
- Enrolls students' faces (3–5 photos, duplicate and twin checks), verifies or removes an enrollment.
- Sets each course's warning, drop and re-ask thresholds.
- Requests a sync of their own university.
- Everything an instructor can do, university-wide, including reviewing flags and clips.

</td>
</tr>
<tr>
<td valign="top">

**👩‍🏫 Instructor**
- Sees only the sections assigned to them in the SIS.
- **Attendance:** the current session is detected automatically; reviews AI marks and suggestions, then **Finalize**s.
- Adds or removes extra (make-up) sessions.
- **Exams:** starts an exam over one or more sections, pairs extra room cameras, settles the register.
- Confirms or dismisses proctoring flags after watching the evidence clip.
- Answers drop decisions (Yes drops in the SIS first), reads the notification log, reports and exports.

</td>
<td valign="top">

**🎓 Student**
- Signs in with the SIS account; nothing to do for attendance.
- Sees only their own attendance and exam record.
- Receives absence warnings, reminders and exam-absence notices by email and WhatsApp.
- Never sees other students, flags or video clips.

</td>
</tr>
</table>

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="system-requirements"></a>

## 5. 📋 System requirements

<details open>
<summary><b>Key functional requirements</b></summary>

| Area | Requirement |
|---|---|
| Sign-in | One sign-in form for every role; platform accounts checked locally, university users by the SIS (RS256 tokens verified by Marsad). |
| Synchronisation | Mirror the SIS's semesters, people, courses, sections, timetable and rosters, read-only, every 15 minutes and on demand. |
| Enrollment | 3–5 photos with exactly one face each; store only embeddings and photo fingerprints, never photos. |
| Attendance | Detect the current session from the timetable in the university's timezone; mark a student after 3 confident recognitions in 10 s; only **Finalize** creates absences. |
| Proctoring | Pre-attendance during a grace window (default 15 min); per-seat flags for face not visible (25 s), more than one person (6 s) and phone (3 s), each with an evidence clip. |
| Absence automation | Warn once at the warning threshold; ask the instructor at the drop threshold; Yes drops in the SIS first, No sends a reminder and asks again after the re-ask interval. |
| Reports | Post-exam, daily, semester, history and a student's own record, plus a reports workspace with CSV and Excel exports; always pulled, never pushed. |

</details>

<details>
<summary><b>Key non-functional requirements</b></summary>

| Area | Requirement |
|---|---|
| Human in the loop | Every AI result stores its confidence, time and review state; only a person makes it final (enforced by database constraints). |
| Privacy | No photos stored; no passwords, tokens or personal data in logs; clips watched only inside Marsad and deleted after 7 or 90 days. |
| Isolation | Two systems, two databases, HTTP only; one SIS client module; a single write to the SIS. |
| Multi-tenancy | Every query is limited to the caller's university and visible sections. |
| Reliability | External services fail loudly (a missing credential is a recorded failure); a mail outage never rolls back an absence. |
| Performance | CPU inference of about 165 ms for a one-face frame and 1.1 s for 16 faces, with one frame in flight per camera. |
| Accuracy | Thresholds calibrated on LFW; wrong automatic marks cut to about 1 session in 100 in the false-accept evaluation. |
| Maintainability | ORM only, layered features with checked import rules, strict typing, characterization tests. |

</details>

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="system-specifications-and-design"></a>

## 6. 🧩 System specifications and design

Every diagram was checked against the code; the ERDs were generated from the live database schema.
Click a diagram to open it at full size.

<details open>
<summary><b>System architecture</b></summary>
<br>
<a href="marsad/docs/architecture/system/system-architecture.svg"><img src="marsad/docs/architecture/system/system-architecture.svg" alt="System architecture" width="100%"></a>

*The browser apps, the single-worker FastAPI backend with its WebSockets and background tasks, the inference pool, the data stores, and the SIS and messaging services.*
</details>

<details>
<summary><b>Context diagram</b></summary>
<br>
<a href="marsad/docs/context/system-context/context-diagram.svg"><img src="marsad/docs/context/system-context/context-diagram.svg" alt="Context diagram" width="100%"></a>

*Marsad as one system, with its four roles, the camera and the external systems it exchanges data with.*
</details>

<details>
<summary><b>Use cases (all roles)</b></summary>
<br>
<a href="marsad/docs/use-cases/overview/uc-overview.svg"><img src="marsad/docs/use-cases/overview/uc-overview.svg" alt="Use case overview" width="100%"></a>

*What each role can do; per-role diagrams are in `marsad/docs/use-cases/`.*
</details>

<details>
<summary><b>Entity-relationship diagram (overview)</b></summary>
<br>
<a href="marsad/docs/database/overview/erd-overview.svg"><img src="marsad/docs/database/overview/erd-overview.svg" alt="ERD overview" width="100%"></a>

*All 27 tables with their keys and all 52 foreign keys; tables with a purple border carry the tenant key `university_id`.*
</details>

<details>
<summary><b>Activity: taking attendance</b></summary>
<br>
<a href="marsad/docs/behavior/activity/act-take-attendance.svg"><img src="marsad/docs/behavior/activity/act-take-attendance.svg" alt="Taking attendance activity" width="100%"></a>

*From session detection to Finalize, with one swimlane per actor or system.*
</details>

<details>
<summary><b>Sequence: real-time cheating alert</b></summary>
<br>
<a href="marsad/docs/behavior/sequence/seq-cheating-alert.svg"><img src="marsad/docs/behavior/sequence/seq-cheating-alert.svg" alt="Cheating alert sequence" width="100%"></a>

*A sustained per-seat condition becomes a flag, a live alert and an evidence clip, then a person confirms or dismisses it.*
</details>

<details>
<summary><b>AI/ML pipelines</b></summary>
<br>
<a href="marsad/docs/ai-ml/face-recognition/face-pipeline.svg"><img src="marsad/docs/ai-ml/face-recognition/face-pipeline.svg" alt="Face recognition pipeline" width="100%"></a>

*Face pipeline: detect → crop → embed → pgvector search → match, suggestion or unknown.*

<a href="marsad/docs/ai-ml/proctoring/proctoring-pipeline.svg"><img src="marsad/docs/ai-ml/proctoring/proctoring-pipeline.svg" alt="Proctoring pipeline" width="100%"></a>

*Proctoring pipeline: frame → MTCNN and YOLO11n → seat zones → conditions that must last → flag.*
</details>

**All 51 diagrams** (context and data flow, use cases, architecture and deployment, activities,
sequences, states, ERDs per domain, AI pipelines, classes) and the RBAC matrix are in
[**marsad/docs/**](marsad/docs/README.md).

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="ai-evaluation-results"></a>

## 7. 📊 AI evaluation results

Both models were run at the platform's live thresholds on public data they were never trained or
tuned on. The script, the per-image predictions and the metrics are in
[`marsad/ML/evaluation/metrics_charts/`](marsad/ML/evaluation/metrics_charts/); the method, a
metrics table and the limitations are in [marsad/docs/README.md](marsad/docs/README.md#ai-evaluation-results).

<a href="marsad/docs/ai-ml/face-recognition/attendance-metrics.svg"><img src="marsad/docs/ai-ml/face-recognition/attendance-metrics.svg" alt="Attendance face recognition: confusion matrix and accuracy, precision, recall and F1" width="100%"></a>

*Attendance on 900 held-out VGGFace2 face images and a 100-student roster: no stranger was marked present (precision 100.0%), and 61.4% of enrolled students' photos were marked automatically; most of the rest went to the instructor as suggestions. [Full size](marsad/docs/ai-ml/face-recognition/attendance-metrics.svg)*

<a href="marsad/docs/ai-ml/proctoring/proctoring-metrics.svg"><img src="marsad/docs/ai-ml/proctoring/proctoring-metrics.svg" alt="Proctoring phone detection: confusion matrix and accuracy, precision, recall and F1" width="100%"></a>

*Phone detection on all 5,000 COCO val2017 images: 74.8% of phone flags were right, but only 37.4% of images with a phone were flagged; 98 of the 134 missed images show only a small phone (COCO's “small”: under 32² pixels of area). [Full size](marsad/docs/ai-ml/proctoring/proctoring-metrics.svg)*

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="tech-stack"></a>

## 8. 🧰 Tech stack

| Layer | Technology | Version | Purpose |
|---|---|---|---|
| Frontend | React | 19.3.0 | Marsad web app for all four roles |
| | Vite | 8.3.0 | dev server and production build |
| | React Router · TanStack Query | 7.18.4 · 5.103.1 | routing · server state and caching |
| Backend | Python | 3.13 | language (Docker image `python:3.13.7-slim-bookworm`) |
| | FastAPI · Uvicorn | 0.141.1 · 0.53.0 | REST API, WebSockets, OpenAPI docs |
| | SQLAlchemy (async) · Alembic · asyncpg | 2.0.54 · 1.20.0 · 0.31.0 | ORM, migrations, PostgreSQL driver |
| | Pydantic · PyJWT · bcrypt | 2.13.5 · 2.14.0 · 5.0.0 | validation, RS256/HS256 tokens, password hashing |
| Database | PostgreSQL + pgvector | 17 (`pgvector/pgvector:pg17`) · pgvector-python 0.5.0 | relational data and `vector(512)` face embeddings with an HNSW index |
| AI/ML | PyTorch · torchvision | 2.14.0 (CPU) · 0.29.0 | inference runtime |
| | facenet-pytorch | 2.6.0 | MTCNN face detection, InceptionResnetV1 (stock VGGFace2 weights) |
| | Ultralytics YOLO11n | 8.4.155 | person and phone detection for proctoring |
| | Google Colab | — | offline GPU fine-tuning and evaluation (never on the platform) |
| Real time | WebSockets + in-process event hub | — | camera frames in, live marks, suggestions and flags out |
| Notifications | SMTP (aiosmtplib) · Twilio WhatsApp (twilio) | 5.1.3 · 9.11.1 | warning letters, reminders, exam-absence notices |
| Mock SIS | Node.js · Express · Prisma · PostgreSQL | 22 · 5.2.1 · 7.10.0 · 17 | the university's system of record (separate stack and database) |
| DevOps | Docker Compose | — | local databases; the production stack of seven containers |
| | Caddy · nginx | 2.10 · 1.29 | HTTPS reverse proxy (Let's Encrypt) · static UI hosting |
| | AWS EC2 · GitHub Actions | — | optional production host · CI (lint, tests, image builds) and manual deploy |
| Testing | pytest · Vitest · Playwright | 9.1.1 · 5.0.1 · 1.63.0 | backend, frontend and end-to-end tests |
| Tools | Git · GitHub | — | version control, branches, pull requests and reviews |
| | Swagger UI / ReDoc | OpenAPI 3.1 | interactive API documentation generated by FastAPI |
| | Postman | — | manual API testing |
| | Figma | — | UI design and prototype |

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="api-documentation"></a>

## 9. 📡 API documentation

The Marsad API has **75 HTTP operations and 2 WebSockets** (`/ws/camera`, `/ws/events`). FastAPI
generates the documentation from the code:

| | Local URL |
|---|---|
| **Swagger UI** (try every endpoint in the browser) | <http://localhost:8000/docs> |
| **ReDoc** (reference layout) | <http://localhost:8000/redoc> |
| OpenAPI 3.1 schema | <http://localhost:8000/openapi.json> |

All three are turned off when `ENVIRONMENT=production`. Authorize in Swagger UI with the token
returned by `POST /api/auth/login` (`Bearer <token>`); only four routes are public (`/api/health`,
`/api/auth/login`, `/api/admin/auth/login`, `/api/exams/pair`).

**Postman.** We used Postman to send requests by hand while building and debugging endpoints: signing
in, then calling the protected routes with the bearer token. No Postman collection is committed to the
repository. <!-- TODO: confirm — export the collection to the repo, or remove this paragraph -->

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="getting-started"></a>

## 10. 🚀 Getting started

<details open>
<summary><b>Prerequisites</b></summary>

- **Docker** (Docker Desktop on Windows), **Node.js 22**, **Python 3.13** (`py` on Windows), **Git**.
- **Chrome** (or Edge) and a webcam for the camera pages, which need `localhost` or HTTPS.
- Internet on the first start: Marsad downloads the stock VGGFace2 weights and `yolo11n.pt`.
- The commands below use Git Bash on Windows; on macOS or Linux use `.venv/bin/python` instead of
  `.venv/Scripts/python`.

</details>

**1. Clone**

```bash
git clone https://github.com/M677871/senior_project.git
cd senior_project
```

**2. Environment files.** Copy each `.env.example` next to it; every variable is documented there.
Never commit a `.env`.

```bash
cp SIS/.env.example SIS/.env                              # choose a database password
cp marsad/.env.example marsad/.env                        # choose another
cp SIS/backend_sis/.env.example SIS/backend_sis/.env      # DATABASE_URL, a long random SERVICE_KEY, SEED_PASSWORD
cp marsad/backend/.env.example marsad/backend/.env        # DATABASE_URL, SIS_SERVICE_KEY (= the SIS's SERVICE_KEY), a random ADMIN_JWT_SECRET
```

**3. Start the databases** (PostgreSQL 17 for the SIS on port 5433, PostgreSQL 17 + pgvector for Marsad on 5434)

```bash
docker compose -f SIS/docker-compose.yml up -d
docker compose -f marsad/docker-compose.yml up -d
```

**4. The mock SIS API and its seed data** (from `SIS/backend_sis`)

```bash
npm install
npm run keys:generate     # the RS256 key pair the SIS signs logins with (keys/, git-ignored)
npm run db:migrate
npm run db:seed           # "Demo University"; prints the university id you need in step 7
```

**5. The Marsad API** (from `marsad/backend`)

```bash
py -3.13 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pip install -r requirements-ml.txt
.venv/Scripts/python -m pip install --no-deps -r requirements-nodeps.txt   # facenet-pytorch; --no-deps is deliberate
.venv/Scripts/python -m pip install -e ../ML
.venv/Scripts/python -m pip install ultralytics==8.4.155                   # YOLO11n for proctoring
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m app.cli create-platform-admin --email you@example.org   # asks for a password
```

**6. The two web apps**

```bash
(cd SIS/frontend_sis && npm install)
(cd marsad/frontend && npm install)
```

**7. Run everything and open the URLs** (from the repository root)

```bash
bash start.sh      # starts both databases and the four apps, each in its own window
bash stop.sh       # stops the apps (add --all to stop the databases too)
```

| App | URL |
|---|---|
| **Marsad** web app | <http://localhost:5174> |
| Marsad API health · Swagger UI | <http://localhost:8000/api/health> · <http://localhost:8000/docs> |
| Mock SIS director console | <http://localhost:5173> |
| Mock SIS API | <http://localhost:4000> |

Sign in to Marsad as the Platform Admin and onboard **Demo University** with the id from step 4 and
the timezone `Asia/Beirut`. University users can sign in after that.

<details>
<summary><b>Demo accounts (from the SIS seed)</b></summary>

Every SIS account's password is the `SEED_PASSWORD` you put in `SIS/backend_sis/.env`; the Platform
Admin's is the one you typed in step 5.

| Role | Account | Try |
|---|---|---|
| Platform Admin | the email given to `create-platform-admin` | onboard Demo University, run a sync |
| Director: Amine Bitar | `director@demo-university.example` | face enrollment, absence thresholds, every report |
| Instructor: Dr. Charbel Fakhri | `charbel.fakhri@demo-university.example` | CSIS222 A/B (Mon and Fri 08:00–09:30), CS401 A (Tue and Thu 11:00–12:30) |
| Instructor: Dr. Hamid El Debs | `hamid.eldebs@demo-university.example` | CSIS290 A (Wed 14:00–15:30) |
| Students | `sara.nassar@`, `karim.aoun@`, `maya.fares@`, `omar.chami@`, `lea.mansour@`, `jad.karam@`, `nour.hajj@`, `tarek.salem@` + `demo-university.example` | their own record |

> [!WARNING]
> These are demo accounts for local development. In production, generate fresh secrets
> (`marsad/infra/make-env.sh` does), never reuse the demo password, and seed only demo data unless
> you have real students' consent to enroll their faces.

</details>

<details>
<summary><b>Optional: email, WhatsApp, phone and production</b></summary>

- **Email:** run Mailpit (`docker run -d --name mailpit -p 1025:1025 -p 8025:8025 axllent/mailpit`) and
  set `SMTP_HOST=localhost`, `SMTP_PORT=1025`, `SMTP_STARTTLS=false`, `SMTP_FROM=Marsad <marsad@example.org>`
  in `marsad/backend/.env`; letters appear at <http://localhost:8025>.
- **WhatsApp:** set the `TWILIO_*` variables (the Twilio sandbox is fine). Without credentials every
  attempt is recorded as *failed* with the reason.
- **On a phone on the same Wi-Fi:** `bash scripts/dev-phone.sh` (stop the normal stack first).
- **Production on AWS:** Docker Compose project `mrsad-prod` behind Caddy with automatic HTTPS
  (`marsad/infra/`), drawn in
  [deployment-aws.svg](marsad/docs/architecture/deployment/deployment-aws.svg).
- **Tests:** `pytest` in `marsad/backend` (887 tests; uses the `mrsad_test` database), `npm test` in
  `marsad/frontend` (261 tests), and the Playwright end-to-end suite in `marsad/frontend/e2e/`.

</details>

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="project-structure"></a>

## 11. 🗂️ Project structure

```text
senior_project/
├── marsad/                    # Marsad: the AI attendance and proctoring platform
│   ├── backend/               #   FastAPI API: app/core (shared), app/features (one folder per feature), alembic, tests
│   ├── frontend/              #   React + Vite web app: src/shared, src/features, e2e (Playwright)
│   ├── ML/                    #   mrsad_ml inference package, evaluation scripts, Colab training notebook
│   ├── database/              #   schema.sql: the whole schema as SQL, generated from the migrations
│   ├── docs/                  #   51 SVG diagrams, the RBAC matrix and the legend
│   ├── infra/                 #   production Dockerfiles, docker-compose.prod.yml, Caddyfile, AWS scripts
│   ├── docker/                #   local database init script (creates mrsad_test)
│   ├── public/                #   logo and favicon
│   └── docker-compose.yml     #   local PostgreSQL 17 + pgvector on port 5434
├── SIS/                       # Mock Student Information System (a separate system)
│   ├── backend_sis/           #   Node + Express + Prisma API: auth (RS256), rosters, timetable
│   ├── frontend_sis/          #   React director console and hosted login page
│   ├── docker/                #   local database init script (creates sis_test)
│   ├── docs/                  #   the SIS ERD image
│   └── docker-compose.yml     #   local PostgreSQL 17 on port 5433
├── .github/
│   ├── workflows/             #   ci.yml (lint, tests, image builds), deploy.yml (manual AWS deploy)
│   └── assets/                #   images used by this README
├── scripts/                   # Windows launchers and dev-phone.sh
├── start.sh · stop.sh         # start and stop the whole local stack
└── README.md
```

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="sdlc-and-project-management"></a>

## 12. 🔄 SDLC and project management

We followed the **Waterfall** model: each phase produced a document or artifact that the next phase
built on. The dates come from the repository history. <!-- TODO: confirm the phase boundaries -->

| Phase | When | What we did | What it produced |
|---|---|---|---|
| **1. Requirements** | Sep 10–14, 2026 | Defined the problem, scope, roles and objectives; collected a face dataset for experiments | CSIS 290 project proposal (objectives, scope, Gantt chart) |
| **2. Analysis** | Sep 15–24, 2026 | Fine-tuned and evaluated the face model on Colab (LFW); analysed the SIS boundary, the data and the sign-in flow | Project specification, ERDs (Marsad and mock SIS), federated authentication flow, first AI pipeline evaluation |
| **3. Design** | Oct 7–24, 2026 | System and backend architecture, login flow, containerised databases, migration setup, frontend plan | System design, backend architecture, implementation plan |
| **4. Implementation** | Oct 25 – Nov 20, 2026 | Built the mock SIS, the FastAPI backend, the `mrsad_ml` package and the React app; refactored into layered features; single sign-in proxy; dashboard, attendance, reports and admin features | Working platform: 75 API operations, 2 WebSockets, 27 tables |
| **5. Testing** | Nov 3–20, 2026 | Characterization and API tests, end-to-end chain across both systems, false-accept evaluation (auto-mark level 0.70), security review | 887 backend tests, 261 frontend tests, Playwright end-to-end suite, evaluation results |
| **6. Deployment** | Nov 16–26, 2026 | Production Dockerfiles, Compose stack, Caddy HTTPS, AWS EC2 scripts, CI and a manual deploy workflow | `marsad/infra/`, `.github/workflows/` |
| **Documentation** | Nov 26–29, 2026 | Diagrams checked against the code, ERDs generated from the live schema, this report | `marsad/docs/`, this README |

<details>
<summary><b>Git and GitHub workflow</b></summary>

- **Branches:** each member worked on their own branch (`build/mrsad-implementation`, `george-dev`,
  `abdallah-dev`); `main` only received merged pull requests.
- **Pull requests and review:** **25 pull requests** were merged into `main` (#6 to #59): 16 from
  `build/mrsad-implementation`, 5 from `abdallah-dev` and 4 from `george-dev`. Each one was reviewed
  before it was merged. <!-- TODO: confirm reviewers -->
- **Commits:** 139 commits on `main` from three members.
- **Issues, project board and milestones:** requirements and bugs were tracked in GitHub Issues on a
  GitHub Projects board with milestones. <!-- TODO: confirm — add the issue count, board link and milestones (the GitHub CLI was not available to read them) -->
- **Continuous integration:** every push and pull request runs `.github/workflows/ci.yml` (lint,
  type checks, tests, migration check, image builds, secret scan, dependency audit).

</details>

<details open>
<summary><b>Team contributions</b></summary>

<!-- TODO: confirm — draft from the proposal's task split and the git history; please review before submission -->

| Member | Role | Main parts |
|---|---|---|
| **Miled Issa** ([@M677871](https://github.com/M677871)) | AI / computer vision and full-stack lead | Face-recognition fine-tuning (ArcFace) and LFW evaluation on Colab; the `mrsad_ml` inference package and evaluation harness; the FastAPI backend and its layered architecture; the React frontend; the mock SIS; deployment and CI |
| **George Frangieh** ([@Franovski](https://github.com/Franovski)) | Frontend and design | Federated authentication design; frontend accessibility and responsiveness; Reports layouts; architecture, database and workflow diagrams |
| **Abdallah El Mawas** ([@abdallahelmawas-hub](https://github.com/abdallahelmawas-hub)) | Backend and integration | Mock SIS ERD; backend packages, configuration and async database sessions; routes split into controllers; dashboard, attendance, reports and admin console features; director-only absence automation; login, footer and branding |

</details>

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="courses-that-helped-us"></a>

## 13. 🎓 Capstone project: courses that helped us

| Course | What we applied in Marsad |
|---|---|
| **CSIS 215** Object-Oriented Programming | SQLAlchemy model classes and Pydantic DTOs, a layered design (repositories, services, controllers) and interfaces (`ports.py`) between the backend and the SIS client |
| **CSIS 223** Network Configuration and Programming | REST over HTTP between two systems, WebSockets for camera frames and live events, CORS and origin checks, a reverse proxy with HTTPS (Caddy) and DNS for the AWS deployment |
| **CSIS 260** Introduction to AI and ML | Face embeddings (InceptionResnetV1), ArcFace fine-tuning, evaluation with accuracy, TAR and FAR on LFW, threshold calibration, and object detection with YOLO11n |
| **CSIS 270** Databases | PostgreSQL schema design and normalisation (27 tables, 52 foreign keys), constraints for the human-in-the-loop rules, migrations with Alembic, pgvector with an HNSW index |
| **CSIS 279** Advances in Computer Science | Applying recent models (face recognition and detection) to a real problem, with human review of every AI result and attention to biometric privacy |
| **CSIS 284** Software Analysis and Design | Requirements, use cases, activity, sequence, state and class diagrams, the ERD, and the Waterfall process from proposal to deployment |

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="tutorials-and-learning-resources"></a>

## 14. 📚 Tutorials and learning resources

| Resource | How it helped |
|---|---|
| **Coursera** | Courses on machine learning, deep learning and computer vision that grounded our understanding of embeddings and detection. <!-- TODO: confirm — add the course titles --> |
| **YouTube** | Tutorials on face recognition, object detection, FastAPI, React and Docker. <!-- TODO: confirm — add the video or channel titles --> |
| **Claude** | Explaining concepts and papers, and answering design questions while we learned. |
| **Claude Code** | AI-assisted development in this repository: debugging, refactoring, writing tests and documentation, and reviewing changes. |
| **ChatGPT** | Quick explanations, debugging help and drafting while learning new libraries. |

AI tools assisted us; they did not replace our work. We read, ran and tested every change they
suggested, and the design decisions and their trade-offs are ours.

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="problems-encountered"></a>

## 15. 🧗 Problems encountered

<details open>
<summary><b>Problems and how we solved them</b></summary>

| Problem | Solution |
|---|---|
| **No usable GPU on our machines** for training. | All training and fine-tuning ran in Google Colab; the platform runs inference only, on the CPU, in a separate process pool. |
| **Our fine-tuned model lost to the stock one.** The ArcFace fine-tune on 250 CASIA-WebFace identities reached 92.18% on LFW (53.27% genuine pairs accepted at FAR 0.1%); stock VGGFace2 weights reached 96.93% (93.37%). | We kept the stock VGGFace2 weights (250 identities generalise worse than VGGFace2's 8,631) and calibrated our thresholds on them. |
| **False accepts in live attendance.** A camera compares every face with every photo on every frame, so lucky scores add up: 49% of simulated sessions had a wrong mark. | An auto-mark level of 0.70, 3 recognitions within 10 s and agreement of the student's two best photos: wrong marks fell to about 1% of sessions; borderline faces become suggestions. |
| **The same face could be enrolled for two students.** | "One face, one identity": photo fingerprints and a duplicate search under a lock; look-alikes need a director's written confirmation. |
| **CPU latency:** about 1.1 s for a 16-face frame. | One frame in flight per camera (the next frame waits for the acknowledgement), and proctoring durations in seconds rather than frames. |
| **facenet-pytorch pins old torch and numpy** that cannot install on Python 3.13. | Install it with `--no-deps` and supply torch, torchvision and numpy separately. |
| **The SIS-hosted sign-in redirect** meant two sign-in pages. | A design change (team decision, 7 Nov 2026): Marsad's backend proxies the SIS login once, server to server, and never stores the password. |
| **`node --watch` on Windows restarted the SIS when a file was only read,** in the middle of the first login. | Run the SIS API with `npm start`. |
| **Browsers allow the camera only on HTTPS or `localhost`.** | Localhost for development, Caddy with Let's Encrypt in production, and a documented limit for phones over plain HTTP. |
| **AWS Free Tier instances are too small** for PyTorch (1 GB). | A 4 GB `c7i-flex.large` is recommended; the bootstrap script adds swap for smaller ones. |

</details>

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="known-issues-and-future-works"></a>

## 16. 🔭 Known issues and future works

<details open>
<summary><b>Known issues and unfinished requirements</b></summary>

- **No liveness check:** a photo of an enrolled student can be recognized; the auto-mark level and
  human review are the safeguards.
- **Proctoring durations are not validated on labelled exam footage,** because we had none; the
  proctoring accuracy evaluation is waiting for it.
- **Twins and look-alikes** are not separated by the model; the twin rule turns them into questions.
- **Faces smaller than 40 px** (far across a room) are not recognized, and an empty seat is not flagged.
- **The development requirements files do not pin Ultralytics** (only the production image does),
  so it is installed explicitly in step 5.
- **Differences from the original specification:** thresholds are director-only; a manual "absent"
  counts only at Finalize; directors can also review flags and answer drop prompts; an exam shorter
  than its grace window settles without exam-absence notices.
- **Platform accounts cannot be removed** in the app, and a partner's email can be checked only
  against synced students and instructors.
- **One EC2 instance** with no automatic backups.

</details>

<details>
<summary><b>Future works</b></summary>

- Dedicated classroom cameras instead of a browser webcam, and multi-camera identity fusion.
- Liveness detection against photos and screens.
- Validating the proctoring rules on labelled exam footage; head-pose or gaze analysis, evaluated for
  false positives first.
- A real SIS integration adapter in place of the mock SIS.
- GPU inference for larger rooms; a managed database (Amazon RDS supports pgvector) with backups.
- Attendance analytics dashboards and a mobile companion app.
- A hosted multi-tenant offering for several universities.

</details>

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="references"></a>

## 17. 📖 References

<details>
<summary><b>Papers, datasets, software and documentation (APA)</b></summary>

- Cao, Q., Shen, L., Xie, W., Parkhi, O. M., & Zisserman, A. (2018). VGGFace2: A dataset for recognising faces across pose and age. In *2018 13th IEEE International Conference on Automatic Face & Gesture Recognition (FG 2018)* (pp. 67–74). IEEE.
- Deng, J., Guo, J., Xue, N., & Zafeiriou, S. (2019). ArcFace: Additive angular margin loss for deep face recognition. In *Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition* (pp. 4690–4699).
- Esler, T. (n.d.). *facenet-pytorch* [Computer software]. GitHub. https://github.com/timesler/facenet-pytorch
- FastAPI. (n.d.). *FastAPI documentation*. https://fastapi.tiangolo.com/
- Huang, G. B., Ramesh, M., Berg, T., & Learned-Miller, E. (2007). *Labeled Faces in the Wild: A database for studying face recognition in unconstrained environments* (Technical Report 07-49). University of Massachusetts, Amherst.
- Jocher, G., & Qiu, J. (2024). *Ultralytics YOLO11* (Version 11.0.0) [Computer software]. https://github.com/ultralytics/ultralytics
- Lin, T.-Y., Maire, M., Belongie, S., Hays, J., Perona, P., Ramanan, D., Dollár, P., & Zitnick, C. L. (2014). Microsoft COCO: Common objects in context. In *Computer Vision – ECCV 2014* (pp. 740–755). Springer.
- Malkov, Y. A., & Yashunin, D. A. (2020). Efficient and robust approximate nearest neighbor search using hierarchical navigable small world graphs. *IEEE Transactions on Pattern Analysis and Machine Intelligence, 42*(4), 824–836.
- pgvector. (n.d.). *pgvector: Open-source vector similarity search for Postgres* [Computer software]. GitHub. https://github.com/pgvector/pgvector
- PostgreSQL Global Development Group. (n.d.). *PostgreSQL 17 documentation*. https://www.postgresql.org/docs/17/
- React. (n.d.). *React documentation*. https://react.dev/
- Redmon, J., Divvala, S., Girshick, R., & Farhadi, A. (2016). You only look once: Unified, real-time object detection. In *Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition* (pp. 779–788).
- Schroff, F., Kalenichenko, D., & Philbin, J. (2015). FaceNet: A unified embedding for face recognition and clustering. In *Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition* (pp. 815–823).
- Szegedy, C., Ioffe, S., Vanhoucke, V., & Alemi, A. A. (2017). Inception-v4, Inception-ResNet and the impact of residual connections on learning. In *Proceedings of the AAAI Conference on Artificial Intelligence, 31*(1).
- Twilio. (n.d.). *WhatsApp Business Platform with Twilio*. https://www.twilio.com/docs/whatsapp
- Yi, D., Lei, Z., Liao, S., & Li, S. Z. (2014). *Learning face representation from scratch* (arXiv:1411.7923). arXiv.
- Zhang, K., Zhang, Z., Li, Z., & Qiao, Y. (2016). Joint face detection and alignment using multitask cascaded convolutional networks. *IEEE Signal Processing Letters, 23*(10), 1499–1503.

</details>

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="glossary"></a>

## 18. 🔤 Glossary

| Term | Meaning |
|---|---|
| **SIS** | Student Information System: the university's system of record for people, courses and rosters |
| **RBAC** | Role-based access control: what each role may do, and on which data |
| **Embedding** | A vector of 512 numbers that describes a face; similar faces have similar vectors |
| **pgvector** | A PostgreSQL extension that stores vectors and searches them by similarity |
| **HNSW** | Hierarchical navigable small world: the approximate nearest-neighbour index pgvector uses |
| **MTCNN** | Multi-task cascaded CNN: the face detector |
| **ArcFace** | An angular-margin loss for training face-recognition models |
| **TAR / FAR** | True accept rate / false accept rate: genuine pairs accepted and impostor pairs wrongly accepted at a threshold |
| **LFW** | Labeled Faces in the Wild: the face verification benchmark we evaluated on |
| **YOLO** | "You only look once": a real-time object detector (we use YOLO11n for people and phones) |
| **K of T** | A student is marked only after K confident recognitions within T seconds (3 in 10 s) |
| **WebSocket** | A persistent two-way connection, used for camera frames and live events |
| **Finalize** | The instructor's action that turns a session's draft into final records |
| **Flag** | A proctoring event *flagged for review*, confirmed or dismissed only by a person |
| **Tenant** | One onboarded university; its data is kept apart from every other university's |

<p align="right"><a href="#readme-top">⬆ back to top</a></p>

<a id="team-acknowledgments-and-license"></a>

## 19. 🤝 Team, acknowledgments and license

| | Name | GitHub |
|---|---|---|
| Team member | Miled Issa | [@M677871](https://github.com/M677871) |
| Team member | George Frangieh | [@Franovski](https://github.com/Franovski) |
| Team member | Abdallah El Mawas | [@abdallahelmawas-hub](https://github.com/abdallahelmawas-hub) |
| Supervisor | Dr. Charbel Fakhri | [@charbelfakhry](https://github.com/charbelfakhry) |

**Acknowledgments.** We thank our supervisor, **Dr. Charbel Fakhri**, for guiding us throughout the
project, and the **Department of Computer Science** of the **Faculty of Arts and Sciences** at the
**University of Balamand**.

**Third-party models, data and assets.** Face detection and embeddings use facenet-pytorch's MTCNN and
InceptionResnetV1 with pretrained VGGFace2 weights; proctoring uses Ultralytics YOLO11n trained on
COCO (AGPL-3.0). Our fine-tuning experiment used a CASIA-WebFace subset, and evaluation used LFW. The
University of Balamand logo belongs to the University of Balamand.

**License.** Released under the [MIT License](LICENSE).

<p align="right"><a href="#readme-top">⬆ back to top</a></p>
