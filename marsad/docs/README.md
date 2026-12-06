# Marsad diagrams

Marsad is an AI-assisted platform for **classroom attendance** and **exam proctoring**, built as an
extension of a university's Student Information System (SIS). A camera drafts the register and flags
exam situations; a person always makes the result final. This folder documents it as diagrams, one
per `.svg` file, rendered from Mermaid and checked against the code. Each SVG opens on its own in a
browser, VS Code or GitHub, and its clickable nodes link to the related diagrams.

## Opening the diagrams

Open any `.svg` in a browser, in VS Code or on GitHub. In a browser, clicking a linked node opens the
related diagram (for example, the database in the system architecture opens the ERD overview).

The Mermaid sources were moved to `marsad/_cleanup_trash/mmd-sources/` (not in git) on 2026-11-29.
The database schema as SQL is in `marsad/database/schema.sql`.

## Legend

| Element | Shape | Colour |
|---|---|---|
| Users / roles | stadium or circle | purple |
| Frontend (React) | rounded rectangle | blue |
| Backend (FastAPI) | rectangle | green |
| AI/ML models (MTCNN, InceptionResnetV1, YOLO11n) | hexagon | orange |
| Databases (PostgreSQL, pgvector) | cylinder | teal |
| External services (SIS, SMTP, Twilio, AWS, GitHub) | box with double sides | grey |
| Real-time: WebSockets, events | parallelogram | yellow |
| Decisions | rhombus | pink |
| Errors, alerts, proctoring flags | red border | red |
| Start / end (activity diagrams) | circle | dark slate |
| ERD tables carrying the tenant key `university_id` | purple border | teal |

## Diagrams

| Folder | Subfolder | Contents |
|---|---|---|
| `context/` | `system-context/` | context diagram |
| | `data-flow/` | DFD level 0, DFD level 1 |
| `use-cases/` | `overview/` | all roles |
| | `by-role/` | Platform Admin, Director, Instructor, Student |
| | `navigation/` | navigation by role |
| `architecture/` | `system/` | system architecture |
| | `backend/` | backend components, backend feature dependencies |
| | `frontend/` | frontend architecture |
| | `security/` | request scoping and tenancy |
| | `deployment/` | local Docker, AWS |
| | `testing/` | testing layers |
| `behavior/` | `activity/` | attendance, face enrollment, proctored exam, absence threshold, reports, sign-in, camera pairing, SIS sync, notifications, SIS-hosted sign-in |
| | `sequence/` | login, attendance, cheating alert, absence notification, WebSocket protocol |
| | `state/` | attendance session, attendance record, exam, proctoring flag, evidence clip, drop prompt, student enrollment |
| `database/` | `overview/` | ERD overview (all 27 tables, keys, 52 foreign keys) |
| | `domains/` | one ERD per domain: users and tenancy, courses and timetable, attendance, biometrics, proctoring, notifications |
| | `sis/` | the mock SIS's schema and what Marsad mirrors from it |
| `ai-ml/` | `face-recognition/` | face recognition pipeline, attendance evaluation metrics |
| | `proctoring/` | proctoring detection pipeline, proctoring evaluation metrics |
| `classes/` | `tenancy/`, `attendance/`, `proctoring/` | model classes for each domain |
| `screenshots/` | `sign-in/`, `platform-admin/`, `director/`, `instructor/`, `student/` | UI screenshots, by role (to be updated) |

<a id="ai-evaluation-results"></a>

## AI evaluation results

Both models were run at the platform's live thresholds on public data they were never trained or
tuned on. These two charts are generated, not drawn: `marsad/ML/evaluation/metrics_charts/make_metrics_charts.py`
wrote them, and every number traces to its `results/` folder (one row per image in
`*_predictions.csv`, counts and fractions in `*_metrics.json`).

[![Attendance: confusion matrix and accuracy, precision, recall and F1](ai-ml/face-recognition/attendance-metrics.svg)](ai-ml/face-recognition/attendance-metrics.svg)

[![Proctoring: confusion matrix and accuracy, precision, recall and F1](ai-ml/proctoring/proctoring-metrics.svg)](ai-ml/proctoring/proctoring-metrics.svg)

| Model | Dataset | n (positives / negatives) | TP | FP | FN | TN | Accuracy | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|---|---|---|
| Attendance: MTCNN + InceptionResnetV1 (stock VGGFace2), live matching rule | VGGFace2 test split, 100-student roster | 900 (500 / 400) | 307 | 0 | 193 | 400 | 78.6% | 100.0% | 61.4% | 76.1% |
| Proctoring: YOLO11n phone detector, confidence ≥ 0.25 at 640 px | COCO val2017 | 5,000 (214 / 4,786) | 80 | 27 | 134 | 4,759 | 96.8% | 74.8% | 37.4% | 49.8% |

**How it was measured.**
- **Attendance**, one decision per face image. A positive is a photo of an enrolled student, and it
  is a TP only when that student is marked present. A negative is a photo of a stranger. The
  decision is the live rule: accept ≥ 0.47 with a 0.05 margin, two-photo agreement, auto-mark
  ≥ 0.70; a review is only a suggestion, so it counts as not marked (126 of the 193 FN were
  suggestions, 58 had no detectable face). 100 students were enrolled with 3 photos each; a refused
  photo or batch was retaken with the person's next photos, as a director would (60 students needed
  a retake; 10 people never gave 3 consistent photos in 10 tries and became strangers). Each student
  has 5 unseen probe photos; each of the 400 strangers has 1. Seed 20261129.
- **Held out.** VGGFace2's own metadata flags these 500 identities as test, disjoint from the 8,631
  training identities the stock model was trained on, and the thresholds were tuned on LFW, never on
  VGGFace2. 28 test identities share a name with an LFW person; without them the result is the same
  shape (precision 100.0%, recall 61.7%).
- **Proctoring**, one decision per image. A positive is an image in which COCO annotates at least
  one cell phone; the prediction is the platform's YOLO detector keeping a phone at ≥ 0.25. No
  val2017 image is in train2017, but Ultralytics uses val2017 to validate during training.

**Rerun** (from the repo root; about 15 minutes on CPU):

```bash
marsad/backend/.venv/Scripts/python.exe -I marsad/ML/evaluation/metrics_charts/make_metrics_charts.py \
  --vggface2 <folder with test/ and meta/> --coco <folder with val2017/ and annotations/> \
  --lfw <lfw_funneled folder>
```

The VGGFace2 test split came from the Hugging Face mirror `RichardErkhov/VGGFace2`
(`data/vggface2_test.tar.gz`, sha256 `6ddf619f…6b44`, plus `meta/`); COCO from cocodataset.org
(`val2017.zip`, `annotations_trainval2017.zip`). `--render-only` redraws the charts from the saved
results; the script refuses to run if a threshold differs from the backend's default.

**Limitations.**
1. **Benchmarks, not our rooms.** Web photos vary in pose, age and resolution far more than a
   lecture camera and director-taken enrollment photos, and COCO is not exam footage. These numbers
   describe the models on these datasets, not attendance or proctoring in a real classroom.
2. **Per image, not per session or event.** Live attendance needs 3 accepts within 10 s and gives a
   student many frames; a phone flag needs the phone in a seat zone for 3 s. Neither is simulated,
   and the face-not-visible and extra-person checks cannot be measured on still images.
3. **Sample size and phone size.** Zero false marks is not proof of none: 0 of 400 strangers still
   allows a rate up to about 0.75% (95%, rule of three). Phone recall depends on the phone's size in
   the image (COCO's area bands on the largest phone: small < 32², large ≥ 96² pixels): 14.8%
   for small (17 / 115), 58.8% medium (40 / 68), 74.2% large (23 / 31).

## RBAC matrix

✅ allowed, scope in brackets · — not allowed.

| Permission | Platform Admin | Director | Instructor | Student | Paired camera |
|---|---|---|---|---|---|
| Sign in on Marsad's page | ✅ local account | ✅ SIS | ✅ SIS | ✅ SIS | — |
| Onboard, activate, deactivate universities; set timezone | ✅ | — | — | — | — |
| Sync from the SIS | ✅ any university | ✅ own university | — | — | — |
| List platform accounts, add a partner, change own account | ✅ | — | — | — | — |
| Change or remove another platform account | — | — | — | — | — |
| See university data | — | ✅ university | ✅ own sections | ✅ own record | — |
| Enroll, verify, remove faces | — | ✅ | — | — | — |
| Read course absence thresholds | — | ✅ | ✅ | ✅ | — |
| Change course absence thresholds | — | ✅ | — | — | — |
| Take attendance, Finalize, extra sessions | — | ✅ university | ✅ own sections | — | — |
| Start, settle, end exams; flag incidents; issue camera codes | — | ✅ university | ✅ exams covering an own section | — | — |
| Stream frames into an exam | — | ✅ | ✅ | — | ✅ that exam only |
| Confirm or dismiss flags | — | ✅ university | ✅ exams covering an own section | — | — |
| Watch evidence clips | — | ✅ university | ✅ own students | — | — |
| Answer drop prompts, live events, notification log, Retry a failed notice | — | ✅ university | ✅ own sections | — | — |
| Reports and exports | — | ✅ university | ✅ own sections | own record only | — |

## Key facts

- **Two systems, HTTP only.** Marsad never shares a database or code with the SIS; only
  `backend/app/features/sis/` calls it, read-only except `DELETE /sections/:id/roster/:studentId`
  after a Yes, always SIS first.
- **Backend layout** (since 2026-12-05): `backend/app/shared/` is infrastructure only (config,
  database, errors, the middleware: CORS, security headers, error handler, authentication,
  authorization); everything else is a feature in `backend/app/features/<f>/`: routes → controllers
  → services → repositories, with the checks in validators. `scripts/check_structure.py` enforces it.
- **Only Finalize creates attendance absences;** an exam's absences become final when its register
  settles. Each final absence runs the absence state machine (warn once, then in-platform drop prompts).
  A meeting is finalized once. Starting it again is refused (409 `already_finalized`), and its card
  shows "Attendance finalized". At most one open session per meeting (index
  `uq_attendance_sessions_open_meeting`).
- **Recognition:** accept ≥ 0.47 and 0.05 ahead, review ≥ 0.39, auto-mark level 0.70, 3 accepts in
  10 s; photos are never stored, only `vector(512)` embeddings per `model_version`.
- **Notifications** are logged `pending`, then `sent` or `failed` with the reason; a failed one is
  never resent by itself. A director or instructor can **Retry** it on the Notifications page: the
  same row and the same words (`subject`/`body`, kept since 2026-11-30), to the address on file now,
  only while the channel is set up; each retry is audited as `notification_retry`.
- **Proctoring:** per seat, face not visible 25 s, more than one person 6 s, phone 3 s; flags are
  reviewed by a person; clips kept 7 days after a dismissal, otherwise 90.
- **One uvicorn worker**; 76 HTTP operations and 2 WebSockets (`/ws/camera`, `/ws/events`); OpenAPI at
  `/docs` on the API.
- **Local ports:** Marsad API 8000, UI 5174, DB 5434; SIS API 4000, UI 5173, DB 5433.
  `bash start.sh` starts everything.
- **Code and spec differ** (the diagrams follow the code): thresholds are director-only; a manual
  "absent" counts only at Finalize; directors can review flags and answer drop prompts; an exam shorter
  than its grace window settles without exam-absence notices.
- The schema's source of truth is the Alembic migrations (`backend/alembic/versions/`);
  `marsad/database/schema.sql` is a generated copy for reading. Older code
  comments citing `docs/ml.md`, `docs/backend.md` or `docs/deployment.md` refer to documents now
  replaced by these diagrams (still readable in git history).
