# Marsad: project overview

Marsad is an AI-assisted platform for **classroom attendance** and **exam proctoring**.

- **Attendance.** A classroom camera recognises enrolled students without any action from them, and
  drafts the register.
- **Exams.** A room camera takes the register automatically, then watches each seat for a few
  well-defined conditions.
- **A person decides.** Every result is a draft or a flag for review. Nothing the model produces
  is final until a person confirms it.

This document replaces the original specification (`project idea/MRSAD_PROJECT_DOCUMENTATION.md`,
still readable in git history). It states what the system must do and why. How each part is
built is in [backend.md](backend.md), [frontend.md](frontend.md) and [ml.md](ml.md).

![System design](design/01-system-design.svg)

## 1. Two separate systems

Marsad is built as an **extension** of a university's Student Information System (SIS), not as a
standalone platform. This repository ships a **mock SIS** that plays the university's part.

| | Mock SIS (`SIS/`) | Marsad (`marsad/`) |
|---|---|---|
| Stack | Node, Express, Prisma, React | Python, FastAPI, SQLAlchemy, React |
| Database | its own PostgreSQL | its own PostgreSQL + pgvector |
| Owns | identity, passwords, roles, universities and logos, semesters, courses, sections, weekly timetable, rosters, enrollments | face embeddings, attendance, exams, proctoring events, evidence clips, notifications, absence automation, reports |
| Never stores | photos, embeddings, attendance, proctoring, notifications | passwords of university users |

The rules that keep the boundary real:

- **No shared database and no shared code.** The only link is HTTP.
- **Only one Marsad module calls the SIS:** `marsad/backend/app/core/sis_client/`.
- **Everything Marsad does against the SIS is read-only, except one write.** That write is
  `DELETE /sections/:id/roster/:studentId`, used only when an instructor answers **Yes** to a
  drop decision.
- **A drop happens in the SIS first.** Only if the SIS succeeds is the student dropped in Marsad.

The payoff: swapping the mock SIS for a real one changes a base URL, a key and the
service credential. It changes no Marsad code.

**The SIS API Marsad uses:**

| Purpose | Endpoint |
|---|---|
| Sign-in | `POST /auth/login` |
| Token verification key | `GET /auth/public-key` |
| Current user | `GET /auth/me` |
| University and logo | `GET /universities/:id` |
| People and courses | `GET /universities/:id/{students,instructors,courses}` |
| Sections of a course | `GET /courses/:id/sections` |
| Roster and timetable | `GET /sections/:id/roster`, `GET /sections/:id/schedule` |
| Instructor's sections | `GET /instructors/:id/assigned-sections` |
| Semesters | `GET /semesters?university_id=` |
| **The one write** | `DELETE /sections/:id/roster/:studentId` |

## 2. Roles

| Role | Can see and do | Signs in with |
|---|---|---|
| **Platform Admin** (administrator or partner) | Onboards universities (tenants) and runs their sync; adds partners; manages only their own account. Never sees university data. | Marsad's own local accounts (`platform_admins`), the only local accounts |
| **Director** | Everything in their university: enrollment of faces, course thresholds, every course's reports | SIS account |
| **Instructor** | Only the sections assigned to them: attendance, exams, flags, drop decisions, reports | SIS account |
| **Student** | Only their own attendance and exam record | SIS account |

**Platform accounts (amendment, 2026-11-28, team decision).** Besides the administrators made from
the command line, any platform account can add a **partner** in Settings. Partners have exactly
the same access as administrators. Every account can see the list of accounts and change its own
name, email and password, and no account can change or remove another one. A password change
signs that account out everywhere else.

**Sign-in.** Everyone uses one sign-in form on Marsad's home page.
- **Platform Admin:** the password is checked locally and **never sent to the SIS**.
- **University users:** Marsad's backend forwards the password once, server to server, to the
  SIS's `POST /auth/login`. It is held only for that request and never stored or logged.
- **The token:** the SIS returns an RS256-signed token, and Marsad verifies it with the SIS
  public key.
- **Separation:** an admin token never opens university data, and a SIS token never opens the
  admin area.

![Sign-in](design/03-auth-login.svg)

## 3. What Marsad does

### 3.1 Face enrollment (director)

A student already exists in Marsad, synced from the SIS. A director enrolls them like this:
- takes 3 to 5 photos, each with exactly one face;
- every pair of photos must look like the same person;
- the photos must not match another enrolled student. A near match is a question for the
  director: twins can be confirmed, with a written reason.

What is stored:
- **One 512-number vector per photo.** The photos are discarded and never written anywhere.
- **Only a SHA-256 fingerprint of each photo file,** so the same file can't enroll two people.

### 3.2 Attendance (instructor)

1. **The session is detected, never picked.** The instructor opens **Attendance**. Marsad reads
   the current day and time in the university's timezone and finds the matching regular class
   from the SIS timetable, or an extra session the instructor created. Only that session is
   shown. If nothing matches, nothing is shown.
2. **The camera drafts the register.** It sends frames, and a student is marked present after
   3 confident recognitions within 10 seconds, as *AI, unreviewed*. Borderline matches are
   only **suggestions** for the instructor.
3. **The instructor reviews.** They confirm, change a mark, or answer a suggestion, and then
   click **Finalize**. **Only Finalize creates absences.**

Attendance in a combined session is stored under each student's own section.

![Attendance flow](design/06-attendance-flow.svg)

### 3.3 Exam proctoring (instructor)

1. **Start.** The instructor starts an exam for one section, all sections of a course, or
   several courses in one hall.
2. **Automatic pre-attendance.** During the grace window (default 15 minutes) the camera
   recognises arriving students and anchors each one to a seat zone. When the window closes:
   - recognised students are **Present**;
   - everyone else is **Absent**, and they and their own instructor are notified by email and
     WhatsApp.
3. **Monitoring.** Each seat is checked for three conditions, each of which must last several
   seconds:
   - **face not visible** (25 s);
   - **more than one person** (6 s);
   - **phone** (3 s).
4. **Flags, not verdicts.** A condition becomes a *flagged for review* event with a short
   evidence clip, pushed live to the instructor. Only the instructor can confirm or dismiss it.
   The platform never declares cheating.

![Proctoring flow](design/07-proctoring-flow.svg)

### 3.4 Absence automation (spec §4.6)

Each course has three numbers, set by its instructor or a director:

| Setting | Meaning | Example |
|---|---|---|
| `warning_threshold` | absences at which a warning letter is sent | 3 |
| `drop_threshold` | absences at which the instructor is asked whether to drop | 6 |
| `re_ask_interval` | after a "No", how many more absences before asking again | 1 |

**When it runs:** for every absence that becomes **final**:
- an instructor finalizes a session;
- an exam's grace window closes;
- an instructor sets a record to absent.

The count is always computed from the attendance records and never stored as a counter.

1. **Warning.** At `warning_threshold`, the student and their instructor receive email and
   WhatsApp. This happens **once ever** for that student, course and semester.
2. **Drop prompt.** At `drop_threshold`, the instructor gets a Yes/No prompt **inside the
   platform only**: a live alert plus a dashboard item. It is never emailed.
3. **Yes.** Marsad calls the SIS `DELETE` first.
   - Only on success is the student dropped locally and the decision logged.
   - If the SIS fails, nothing changes locally and the instructor sees the error and can retry.
4. **No.** The student gets a reminder by email and WhatsApp. The prompt returns after
   `re_ask_interval` more absences.

> **Worked example.** warning = 3, drop = 6, re-ask = 1.
> - **3rd absence:** Sara and her instructor are warned.
> - **6th absence:** the instructor is asked whether to drop her.
>   - **No:** Sara is reminded, and the question returns at the 7th absence.
>   - **Yes:** Sara is dropped in the SIS first, then in Marsad.

### 3.5 What is pushed and what is pulled

| Trigger | Who | How |
|---|---|---|
| Warning threshold reached | student + instructor | **pushed**: email and WhatsApp |
| Drop threshold reached | instructor | in the platform only |
| Instructor answers No | student | **pushed**: email and WhatsApp |
| Absent from an exam | student + instructor | **pushed**: email and WhatsApp |
| Proctoring flag | instructor | live in the platform only |
| Evidence clip | instructor of the flagged student, directors | watched inside Marsad only; never emailed, never shown to a student |
| Reports | instructor, director, student (own record) | **pulled**, never pushed |

**Every send is recorded,** as sent or failed. If a channel is not configured, the attempt is
logged as **failed** with the reason. Nothing is ever reported as sent when it wasn't.

### 3.6 Reports (always pulled)

- **Post-exam report.** Three lists:
  - present, with arrival time;
  - absent;
  - flagged for review, with the type, time, confidence and review state.
- **Daily absence digest:** absences per course for one day.
- **Semester summary:** every student with at least one absence, their count, and their
  attendance rate.
- **History:** Semester → Course, to reopen any past session or exam.
- **A student's own record.**

A report is always a live query over the records. There is no reports table, so a correction
shows up in every later view.

### 3.7 Dashboard, scheduling and help

- **Dashboard:** shows **today's** sessions that haven't finished yet. A session disappears as
  soon as it ends. A day with nothing on it shows nothing.
- **Extra sessions:** instructors create them in Marsad, only for the sections they teach.
- **Help:** a per-role guide inside the app.

## 4. Principles

1. **Separation at the boundary.** The SIS owns identity and rosters, and Marsad owns everything
   about attendance and proctoring.
2. **Federated trust, not federated data.** Marsad verifies signed tokens. The Platform Admin is
   its only local account.
3. **Human in the loop.** Every AI result stores its confidence, a timestamp and a review state,
   and only a person makes it final.
4. **One database, extended.** pgvector is a column type in Marsad's PostgreSQL, not a separate
   vector store.
5. **Training and inference are separate.** Models are trained offline on a GPU (Colab), and the
   platform runs inference on the CPU.
6. **Biometric data belongs to Marsad alone.** No SIS is ever expected to store it.
7. **All database access goes through the ORM:** SQLAlchemy with Alembic in Marsad, Prisma in the
   SIS.
8. **Nothing user-facing is hard-coded.** The logo, schedules, dashboard and rosters are always
   live data.
9. **External services fail loudly.** A missing credential is a recorded failure, never a
   silent success.

## 5. Design

- **Header:** the university logo, fetched live from the SIS; five items (Dashboard, Attendance,
  Proctoring, Reports, Help); a user menu with an avatar, a light/dark toggle and sign out.
- **Footer:** on every page.
- **Look:** clean and uncluttered, following the reference in
  [ui-ux/dashboard-design-reference.png](ui-ux/dashboard-design-reference.png).
- **Where they differ:** when the spec and the image disagree, the spec wins. For example, an
  empty dashboard was once truly empty.
  **Amendment (2026-11-28, team decision):** a day with nothing left to teach now says
  **No classes scheduled today**, with links to Attendance and Reports. It lists no session and
  invents none.
- **Severity at a glance:** one visual language on every page. Critical is red with an icon,
  warning is amber, info is blue, success is green, and colour is always paired with words and an
  icon or dot. In a live exam each flag waiting for review is a red alert that stays until the
  instructor acts on it, the flagged student's rows stay tinted until the flag is reviewed, and the
  Proctoring menu item shows how many flags are waiting. All of it is presentation of the existing
  data; the review itself is unchanged and still the instructor's alone.
- **One page container:** the header and every page share one width and gutter, so their edges
  line up at every screen size (details in [frontend.md](frontend.md) §2 and §6).
- **The mock SIS UI** is deliberately plain. Marsad's design does not apply to it.

## 6. Diagrams

All diagrams are in [design/](design/), as Mermaid sources (`.mmd`) with SVG exports:

| # | Diagram |
|---|---|
| 01 | [System design](design/01-system-design.svg) |
| 02 | ERDs: [Marsad](design/02-erd-mrsad.svg), [SIS](design/02-erd-sis.svg); the SQL schema is in [design/schema.sql](design/schema.sql) |
| 03 | [Sign-in](design/03-auth-login.svg) |
| 04 | [Backend architecture](design/04-backend-architecture.svg) |
| 05 | [ML pipeline](design/05-ml-pipeline.svg) |
| 06 | [Attendance flow](design/06-attendance-flow.svg) |
| 07 | [Proctoring flow](design/07-proctoring-flow.svg) |
| 08 | [Frontend architecture](design/08-frontend-architecture.svg) |
| 09 | [Deployment](design/09-deployment.svg) |
