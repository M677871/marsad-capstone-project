# Marsad's AI, end to end: enrollment, live attendance and exam proctoring

*One document that explains the whole AI side of Marsad, from the button an instructor clicks in
the browser to the row written in the database and the alert that comes back. Written 2026-11-17
against the code on `main` (commit `4fc5c44`, which has the teammates' "routes → controllers"
split). Paths are relative to `marsad/`. Search for a name rather than trusting a line number.*

**How to read it.** §1–3 are the big picture and the ideas, without code. §4–6 follow the three
flows step by step (enrollment, attendance, proctoring), each from the frontend to the backend to
the ML package and back. §7–9 cover the parts the flows share (live events, the background
ticker, what is and is not stored). §10–13 are reference material: every setting, what can go
wrong, how it runs in production, and how to trace it yourself. §14 answers the questions people
usually ask.

Related documents, for depth on one part: [ml.md](../ml.md) (the models, thresholds and
measurements), [backend.md](../backend.md) (the API's layout and every setting),
[frontend.md](../frontend.md) (the UI and the camera hook), the
[diagrams](../design/) (the ML pipeline, attendance and proctoring sequences), and
[deployment.md](../deployment.md) (running it on AWS).

---

## Contents

1. [The big picture](#1-the-big-picture)
2. [The pieces and where they live](#2-the-pieces-and-where-they-live)
3. [The ML ideas, in plain words](#3-the-ml-ideas-in-plain-words)
4. [Flow 1: enrolling a student's face](#4-flow-1-enrolling-a-students-face)
5. [Flow 2: live attendance](#5-flow-2-live-attendance)
6. [Flow 3: exam proctoring](#6-flow-3-exam-proctoring)
7. [Live events: how the screen updates](#7-live-events-how-the-screen-updates)
8. [The background ticker](#8-the-background-ticker)
9. [What is stored, and what never is](#9-what-is-stored-and-what-never-is)
10. [Every setting that changes behaviour](#10-every-setting-that-changes-behaviour)
11. [What can go wrong, and what the user sees](#11-what-can-go-wrong-and-what-the-user-sees)
12. [Locally and in production](#12-locally-and-in-production)
13. [Tracing it yourself](#13-tracing-it-yourself)
14. [Questions people ask](#14-questions-people-ask)
15. [File map](#15-file-map)

---

## 1. The big picture

Marsad uses AI for exactly two jobs, and in both the AI **only proposes**. A person decides.

| Job | What the AI does | What a person does |
|---|---|---|
| **Attendance** (a lecture) | Recognises enrolled students on the classroom webcam and writes a *draft* "present" row marked `ai` | The instructor reviews, changes anything, then clicks **Finalize**. Only Finalize creates absences. |
| **Proctoring** (an exam) | Recognises who arrived (pre-attendance), gives each recognised student a **seat zone**, then watches every seat for three conditions: face not visible, more than one person, a phone | The instructor watches each **flag** (with a short evidence clip) and confirms or dismisses it. The system never says anyone cheated. |

Both jobs rest on one earlier step, **enrollment**: a director uploads 3–5 photos of a student. The
photos are turned into numbers (embeddings), checked, stored as numbers, and thrown away.

```
                  ┌──────────────── done once per student ────────────────┐
  Director  ──►   ENROLLMENT: 3–5 photos ─► 512 numbers each ─► database   │
                  └───────────────────────────────────────────────────────┘
                                   │ (the stored numbers are what cameras compare against)
          ┌────────────────────────┴────────────────────────┐
          ▼                                                 ▼
  Instructor: ATTENDANCE                           Instructor: EXAM
  webcam ─► faces ─► compare with this class        room camera(s) ─► faces + people + phones
        ─► 3 sure sightings in 10 s                       ─► pre-attendance: who arrived, seat zones
        ─► draft "present" (AI)                           ─► grace window closes: register settled
        ─► instructor reviews ─► FINALIZE                 ─► monitoring: per-seat checks ─► flags
        ─► absences ─► absence rules (§4.6)               ─► instructor reviews each flag (+ clip)
```

## 2. The pieces and where they live

```
 BROWSER (React, marsad/frontend)                 MARSAD API (FastAPI, marsad/backend)                SIS (separate system)
 ┌──────────────────────────────┐   HTTPS JSON    ┌───────────────────────────────────────┐  HTTP     ┌──────────────┐
 │ pages: Attendance, Proctoring│ ──────────────► │ routes ─► controllers ─► services      │ ───────►  │ rosters,     │
 │ Enrollment, camera station   │                 │          ─► repositories ─► Postgres   │ (read    │ schedules,   │
 │ useCamera: getUserMedia      │   WebSocket     │ /ws/camera  (frames in, acks out)      │  only +  │ the one drop │
 │ openCameraStream: 1 frame,   │ ══════════════► │ /ws/events  (live events out)          │  drop)   └──────────────┘
 │   wait for ack, 400 ms, next │ ◄══════════════ │ EventHub (in memory), ticker (15 s)    │
 └──────────────────────────────┘                 │          │ bytes in / numbers out      │
                                                  │          ▼                             │
                                                  │ INFERENCE WORKER PROCESS (spawned)     │
                                                  │ mrsad_ml: MTCNN, VGGFace2, YOLO11n     │
                                                  └───────────────────────────────────────┘
                                                              │
                                                  POSTGRES + pgvector (marsad DB only)
```

**Three processes matter:**

1. **The browser.** It owns the camera. It never sees anyone else's face data; it only sends JPEG
   frames and shows what the server says.
2. **The API process** (one uvicorn worker, on purpose). It authenticates, decides, writes to the
   database, and pushes live events. It **never imports torch**: every model call goes to:
3. **The inference worker** (`backend/app/core/inference/pool.py`, a `ProcessPoolExecutor` started
   with `spawn`). It loads the models once, then turns bytes into boxes and vectors. It holds no
   state between calls and never touches the database. One worker uses about 530 MiB of RAM.

**The ML package** `ML/mrsad_ml/` is installed into the backend's environment. The backend imports
only `from mrsad_ml import ...`. The package is pure logic plus model adapters: it knows nothing
about FastAPI, the database or the SIS. Its layout:

| Folder | What is in it |
|---|---|
| `recognition/config/` | every threshold and model fact as a typed setting (`MatchingConfig`, `ConfirmationConfig`, `AutoMarkConfig`, …) |
| `recognition/rules/` | the decisions: `decide` (accept/review/reject), `require_agreement`, `require_auto_mark_level`, `review_confirmed_twins`, `duplicate_tier`, `consistency`, `keeps_face` |
| `recognition/tracking/` | `AttendanceTracker`: K-of-T, "3 sure sightings in 10 s" |
| `recognition/infrastructure/` | the only code that touches torch/facenet-pytorch/PIL: `MtcnnFaceDetector`, `FaceEmbedder`, weight loading |
| `recognition/pipelines/` | `RecognitionPipeline.faces`: image in, every face's box + probability + vector out |
| `proctoring/rules/` | `seat_box_for_face`, `seat_observations`, `observations_for_seat` |
| `proctoring/tracking/` | `SeatMap`/`SeatZone`, `PersonTracker`, `ProctoringWatcher` (how long a condition must last) |
| `proctoring/infrastructure/` | `YoloObjectDetector` (people = COCO class 0, phones = class 67) |
| `runtime/model_loader.py` | `ModelLoader`: loads each model once, lazily |

## 3. The ML ideas, in plain words

**A frame is one picture.** The browser takes a still JPEG from the webcam (1280×720, quality
0.92), sends it, and waits. The server analyses it and discards it. A lecture frame is never saved;
an exam frame waits a few seconds in memory in case it becomes part of an evidence clip (§6.6).

**Finding faces: MTCNN.** A face detector returns a box around each face and how sure it is. Marsad
keeps a face only if the detector is at least **95%** sure (`MTCNN_MIN_PROBABILITY`) and the face
is at least **40 px** (`MTCNN_MIN_FACE_SIZE`). Each kept face is cropped with a **20 px** margin
(`MTCNN_MARGIN`) and resized to **160×160**.

**An embedding is 512 numbers that describe a face.** The face network (**stock VGGFace2** weights
for facenet-pytorch's InceptionResnetV1, team decision D-ML-7) turns a 160×160 crop into 512
numbers, scaled so the vector has length 1. Two photos of the same person give vectors that point
in nearly the same direction; different people point elsewhere. Comparing is a **cosine
similarity**: 1.0 is identical, around 0 is unrelated. This works for people the model never saw
in training, which is why Marsad never needs to train anything.

**`model_version` is the SHA-256 of the weights file** (`281cebca8662…`). Every stored vector
carries it, and the search only compares vectors of the same version. Changing the model therefore
makes every enrolled student unrecognisable until they are enrolled again (never *mis*-recognised).
The API warns at startup if any stored vector has a different version.

**Thresholds turn a score into a decision** (`ML/mrsad_ml/recognition/rules/match_rule.py`,
`decide`). For one face, each student on the roster gets one score (their closest photo), and:

| Result | Rule (defaults) | What it means |
|---|---|---|
| **accept** | best ≥ **0.47** (`MATCH_ACCEPT`) **and** at least **0.05** ahead of the next student (`MATCH_MARGIN`) | "this is probably student X" — still not a mark on its own (K-of-T and the other rules follow) |
| **review** | best ≥ **0.39** (`MATCH_REVIEW`), or a high score with the runner-up too close | a **suggestion** for the instructor; never counts towards a mark |
| **reject** | below 0.39 | nobody (usually the instructor, or someone passing) |

**Extra rules after `decide`, in this order** (each can only make the result more cautious):

1. **Twin rule** (`guard_confirmed_twins`, attendance only): two students a director confirmed are
   different people, within `TWIN_REVIEW_MARGIN` (0.10) of each other → a suggestion naming both.
2. **Two-photo agreement** (`guard_photo_agreement`, `MATCH_TWO_PHOTO_AGREEMENT=true`): the mean of
   the student's **two** best photos must also clear the thresholds. A face that resembles only one
   photo is downgraded.
3. **Auto-mark level** (`require_auto_mark_level`, `MATCH_AUTO_MARK_LEVEL=0.70` by default): an
   accept below 0.70 becomes a suggestion. This exists because 0.47 is a per-comparison threshold:
   a class camera compares every face with every photo of every student, and a still picture (a
   painting on the wall marked an absent student on 2026-11-05) repeats the same mistake on every
   frame. [ml.md](../ml.md) §3 has the numbers.

**K-of-T: one frame can be wrong, three in a row rarely are** (`AttendanceTracker`,
`ML/mrsad_ml/recognition/tracking/attendance_tracker.py`). A student is marked only after
**3 accepts** (`CONFIRM_K`) inside **10 seconds** (`CONFIRM_WINDOW_SECONDS`). Reviews never count.
The stored confidence is the **best** score among those accepts.

**YOLO finds people and phones** (stock `yolo11n.pt`, COCO; person ≥ 0.35, phone ≥ 0.25 confidence).
It is never trained here (D-ML-4); the team decided the stock model is the honest baseline.

**A seat zone ties a person box to a student** (decision D1, shared room cameras). When a face is
recognised during pre-attendance, the person box that holds the face becomes that student's seat
on that camera. Every proctoring check then asks about *that seat*, never about the room.

## 4. Flow 1: enrolling a student's face

**Who:** a director. **Where:** the Enrollment page.

| # | What happens | Frontend | Backend | ML |
|---|---|---|---|---|
| 1 | The director searches a student and opens their row | `features/enrollment/pages/EnrollmentPage.jsx`, `components/StudentSearch.jsx`; `services/enrollment.service.js` → `GET /api/students` | `features/enrollment/routes/student_routes.py` → `controllers/student_controller.py` (`list_students`) → `repositories/student_search_repository.py` | — |
| 2 | They add **3–5** photos (camera or files), at most 8 MB each | `components/StudentEnrollment.jsx` | `validators/photo_validators.py` | — |
| 3 | Upload | `enrollFaces` → `POST /api/students/{id}/face-enrollment` (multipart) | `routes/face_enrollment_routes.py` → `controllers/face_enrollment_controller.py` (`create_face_enrollment`) → `services/enrollment_service.py` (`enroll_student`) | — |
| 4 | Each photo goes to the worker, in memory | — | `core/inference/pool.py` `InferencePool.embed_photos` → `_embed_photos` | `RecognitionPipeline.faces`: MTCNN, crop, embed |
| 5 | Each photo must hold **exactly one** usable face; refusals name the photo by **index** | — | `_check_photos` | (optional quality gate, `ENROLL_QUALITY_GATE`, off) |
| 6 | **Batch consistency**: every pair of photos must agree at ≥ **0.60** (`ENROLL_CONSISTENCY`), or the whole batch is refused ("these photos do not appear to show the same person") | — | `_weakest_pair` | `consistency` |
| 7 | **One face, one identity**: under a per-university lock, the new vectors are compared with every other student. The same file (SHA-256) is refused outright; a very close face (≥ 0.97, "same image"), a likely match (≥ 0.47) or a possible match (≥ 0.39) asks the director a question, never decides | `components/DuplicateNotice.jsx` shows the question; a second attempt sends the answer | `services/duplicate_service.py` (`find_duplicates`, `resolve`) | `duplicate_tier`, `most_severe` |
| 8 | Only now are the old vectors replaced, in one transaction: one row per photo in `face_embeddings` (`vector(512)` + `model_version`), one SHA-256 per photo in `face_photo_hashes`, any confirmed-distinct pair, and an audit row | — | `repositories/face_embedding_repository.py` | — |
| 9 | The photos themselves are gone: never written to disk, the database or a log | — | — | — |
| 10 | Optional **verify**: one more photo is compared with the stored vectors and the score shown, nothing saved | `verifyFace` → `POST …/face-enrollment/verify`; `components/VerificationResult.jsx` | `services/verification_service.py` | — |
| 11 | **Delete** removes every vector and hash (re-enrolment, or a deletion request) | `deleteFaces` → `DELETE …/face-enrollment` | `clear_enrollment` | — |

## 5. Flow 2: live attendance

### 5.1 Finding the class: no course picker

The instructor opens **Attendance**. The page asks `GET /api/attendance/current`
(`useCurrentSession` in `features/attendance/services/attendance.service.js`). The server
(`features/scheduling/...`, controller `get_current_session`) takes the current day and time **in
the university's timezone** and looks for a regular `section_schedule` entry of this instructor, or
an ad-hoc ("extra") session, happening **now**. If one matches, only that session is shown. If none
matches, there is nothing to take attendance for (root CLAUDE.md invariant 6).

### 5.2 Starting the session

**Take attendance** → `startAttendanceSession` → `POST /api/attendance/sessions` with the detected
`session_key` (never a course id) → `routes/session_routes.py` → `controllers/session_controller.py`
(`start`) → `services/attendance_service.py` `start_session`. It creates one
`attendance_sessions` row (`status = active`, `section_ids`, `started_by`) or returns the one already
running. The page then shows `components/LiveAttendance.jsx`.

### 5.3 The camera and the WebSocket

**Start camera** runs `useCameraStream` (`shared/hooks/useCameraStream.js`), which combines:

- `useCamera` (`shared/hooks/useCamera.js`): `getUserMedia` (1280×720 ideal, front camera), and
  `capture()`, which draws the video onto a canvas and returns a **JPEG blob at quality 0.92**.
  Browsers allow the camera only on **HTTPS or localhost**.
- `openCameraStream` (`shared/api/ws.js`): opens `wss://…/ws/camera` and speaks this protocol:

```
browser                                         server (features/realtime/controllers/websocket_controller.py)
  ── connect /ws/camera ──────────────────────►  Origin must be in CORS_ORIGINS, else refused before accept
  ── {"type":"auth","token":"<SIS token>"} ──►  first message = sign-in (never in the URL)
  ── {"type":"bind","session_id":…,          ►  must be an ACTIVE session this user can manage
       "session_kind":"attendance"}
  ◄── {"type":"bound","model_version":…} ────   the model is loaded (else "model_unavailable")
  ── <binary JPEG> ──────────────────────────►  stream_frames: process this frame
  ◄── {"type":"ack","faces":1,"marked":[…],  ─   …only now does the browser wait 400 ms and send the next
        "suggested":[…],"unmatched":0}
  …
  ◄── {"type":"session_closed"} ──────────────   the session ended (button or ticker)
```

**Back-pressure** is the reason for the ack: at most one frame is in flight per camera, so a slow
server lowers the frame rate instead of building a queue of stale frames. Real throughput is about
1.9 frames/s with one face and 1.0 with nine. A frame over 4 MiB (`MAX_FRAME_BYTES`) is refused with
`frame_too_large`.

### 5.4 One frame, inside the server

`features/attendance/controllers/camera_stream.py` `stream_frames` → for each binary message:

1. `pool.embed_photos([jpeg])` sends the bytes to the **inference worker**: MTCNN finds faces and
   keeps the sure, large-enough ones; each is cropped to 160×160, normalised to −1…1, and embedded.
   Several faces go through the network in one batch. Back come the vectors.
2. A fresh database session reloads the attendance session; if it is no longer `active`, the
   server answers `session_closed` and stops.
3. `features/attendance/services/live_attendance_service.py` `process_frame`, **for each face**:
   1. `best_per_student` (`features/enrollment/repositories/embedding_repository.py`): a pgvector
      cosine search limited to **this session's roster** (`live.roster_ids()`) and **this
      `model_version`**, one score per student (`MATCH_COMBINE=max`: the closest photo), the best
      two kept (`DECISION_CANDIDATES = 2`). A student can never be marked in a class they are not
      enrolled in.
   2. `decide` → accept / review / reject (§3).
   3. `guard_confirmed_twins` → `guard_photo_agreement` → `require_auto_mark_level` (§3).
   4. `live.tracker.observe_decision` (K-of-T) returns one of: `ignored`, `already_present`,
      `suggested`, `counting`, `marked`.
   5. **`marked`** → `_record_mark` → `attendance_service.mark_present_by_ai`: one `attendance` row,
      `status = present`, `marked_by = "ai"`, `confidence` = the best score of the confirming
      frames, `review_status = unreviewed`. It is **committed first**, then `attendance.marked` is
      published, so anyone reacting to the event already finds the row. If an instructor marked the
      student meanwhile, nothing is written and the tracker stops counting them.
   6. **`suggested`** → `attendance.suggestion` is published (with a twin's name when it applies),
      unless the instructor already dismissed that student for this session
      (`SUGGESTION_DISMISS_FOR_SESSION=true`).
4. The ack goes back with how many faces, who was marked, who was suggested, and how many matched
   nobody.

The live state of the session (who is counting, suggestions, dismissals) lives in memory only:
`features/attendance/services/live_session_registry.py` (`LiveSession`, `LiveSessionRegistry`). It
is created when a camera binds (`open_live_session`), starts with everyone already present so they
are not counted again, and is lost harmlessly on a restart (the students are still in the room).

### 5.5 Review, while the camera runs

`LiveAttendance.jsx` keeps the session fresh (`useAttendanceSession`, refreshed every 15 s and on
every event from `/ws/events`). The instructor can:

| Action | Request | Backend | Effect |
|---|---|---|---|
| Confirm an AI mark | `confirmRecord` → `POST …/records/{student}/confirm` | `controllers/record_controller.py` `confirm` → `confirm_ai_mark` | `review_status = confirmed`, still `marked_by = ai` (what the model saw stays visible) |
| Change a mark (present ↔ absent) | `overrideRecord` → `PATCH …/records/{student}` | `override` → `set_record` | `marked_by = instructor:<id>`, the model's confidence cleared, a `manual_override_log` row with what it replaced |
| Answer a suggestion | `answerSuggestion` → `POST …/suggestions/{student}` | `decide_suggestion` | Accept = a present row by the instructor; Dismiss = no row, and the student is not suggested again this session |

### 5.6 End and Finalize

- **End session** (`POST …/end`, `end_session`) stops the cameras: `status = ended`. Nothing is
  decided. The ticker also ends a session when its scheduled time is over (§8); it **never**
  finalizes.
- **Finalize** (`POST …/finalize`, `finalize_session`) is the only moment absences start to exist:
  every roster student without a record gets an `absent` row **attributed to the instructor**
  (`review_status = confirmed`), and the session becomes `finalized` (`finalized_at`,
  `finalized_by`). The AI only ever observed who it *did* see; it never marks anyone absent.
- In the same transaction, the **absence automation** (spec §4.6, root CLAUDE.md §4) runs for each
  new final absence: the warning letter at the warning threshold (email + WhatsApp, once), the drop
  prompt at the drop threshold (in the platform only), and so on. Letters are queued in
  `notifications_log` inside the transaction and delivered **after** the commit.
- Sessions waiting for Finalize are listed on the Attendance page (`usePendingFinalization`,
  `GET /api/attendance/pending-finalization`, `components/PendingFinalization.jsx`).

## 6. Flow 3: exam proctoring

### 6.1 Starting an exam

On **Proctoring** (`features/proctoring/pages/ProctoringPage.jsx`), `components/StartExam.jsx`
sends `POST /api/exams` with one or more `section_ids`, `duration_minutes` (5–480) and
`grace_minutes` (default 15, 0–120) → `controllers/exam_controller.py` `start` →
`services/exam_lifecycle_service.py` `start_exam`. The exam starts in **`pre_attendance`**, with one
`exam_pre_attendance` row (`pending`) per student on the combined roster.

An exam moves through three states:

```
 pre_attendance ──(grace window closes: ticker, or "Close grace" button)──► monitoring ──(end time, or "End")──► ended
   who arrived?                    register settled: present / absent        per-seat checks → flags
```

### 6.2 Cameras: the instructor's, and paired room cameras

- The instructor's own webcam streams from `components/LiveExam.jsx` (same `useCameraStream`, with
  `session_kind: "exam"` in the bind).
- **Extra room cameras** are paired with a one-time code: the instructor issues one
  (`issueCameraCode` → `POST /api/exams/{id}/camera-codes`, shown once, hashed, expiring after
  `CAMERA_CODE_MINUTES`), and a laptop opens `/camera` (`pages/CameraStationPage.jsx`), types the
  code (`POST /api/exams/pair`, rate-limited), and streams (`components/Streaming.jsx`). Its first
  WebSocket message is `{"type":"camera_code","code":…}` instead of a token. A paired camera can
  stream into that one exam and **learns nothing** else: no roster, no names, no events.

### 6.3 One exam frame, inside the server

`features/proctoring/controllers/camera_stream.py` `stream_exam_frames`:

1. The JPEG first goes into this camera's **in-memory ring buffer** (`clip_hooks.on_frame`), so the
   frame that confirms an event is already there when its clip starts.
2. `pool.detect_scene(jpeg, embed_faces=…)` in the worker: MTCNN faces, and YOLO people and phones,
   from one decode. **Faces are embedded only during `pre_attendance`.** After that the checks need
   to know a face is *there*, not whose it is, and skipping the embedding roughly doubles throughput.
3. `services/live_proctoring_service.py` `process_exam_frame`:
   - the camera's `PersonTracker` follows person boxes from frame to frame;
   - in **pre_attendance** → `_recognise_arrivals` (§6.4);
   - in **monitoring** → `_watch_seats` (§6.5).
4. The ack reports faces, people, phones, arrivals and how many seats are being watched.

### 6.4 Pre-attendance: who arrived, and where they sit

For each face: `best_per_student` over the exam roster → `decide` → `guard_photo_agreement` →
`require_auto_mark_level`. Only an **accept** counts (no K-of-T here; the grace window plays that
role, and a person reviews the register). Then:

- `seat_box_for_face` (`ML/mrsad_ml/proctoring/rules/seat_anchor.py`) picks the person box that holds
  most of the face (more than half of it). That box becomes, or re-confirms, the student's
  **seat zone** on this camera (`SeatMap.anchor`): a student who moves follows; small movements are
  smoothed.
- The first recognition sets the student's arrival (`exam_service.record_recognition`,
  `first_detected_at` + confidence), is committed, and `exam.pre_attendance` is published.

**The grace window closes** after `grace_minutes` (the ticker does it, or the instructor clicks
**Close grace** → `POST /api/exams/{id}/close-grace`): `close_grace_window` marks recognised students
`present` and everyone else `absent`, and the exam moves to `monitoring`. This is the exam's
Finalize: the clock does it because the spec says the grace window decides. Each absent student and
their own instructor get an **exam-absence notice** (email + WhatsApp), and each absence goes into
the same §4.6 state machine as a lecture absence (`services/exam_absence_service.py`
`handle_absences`, `run_automation_for`): there is one count and one state machine.

### 6.5 Monitoring: the three per-seat checks

`seat_observations` (`ML/mrsad_ml/proctoring/rules/seat_checks.py`) looks at **every seat zone** this
camera knows and asks, for this frame:

| Condition | Rule for the seat | Must last (default) | Setting |
|---|---|---|---|
| `face_not_visible` | someone is in the seat, and no detected face sits inside them (more than half of the face inside the person box) | **25 s** | `PROCTOR_FACE_NOT_VISIBLE_SECONDS` |
| `multiple_persons` | more than one person is in the seat | **6 s** | `PROCTOR_MULTIPLE_PERSONS_SECONDS` |
| `phone_detected` | at least 35% of a phone box lies inside the seat | **3 s** | `PROCTOR_PHONE_SECONDS` |

- A person "is in the seat" when at least **35%** of their box lies inside the seat zone
  (`SeatConfig.overlap`, `SeatMap.people_in`). Overlap is measured as *containment* (how much of
  the smaller box is inside), not IoU, because a phone and a seat are very different sizes.
- An **empty seat produces nothing**: someone who left the frame is not "hiding their face".
- A phone that touches **no** seat is still reported, with `student_id = NULL`. It is never pinned
  on the nearest student.

`ProctoringWatcher.observe` (`ML/mrsad_ml/proctoring/tracking/proctoring_watcher.py`) turns these
per-frame findings into events. A condition must hold for its duration, gaps of up to 5 s are
tolerated, and after an event closes the same seat and condition stay quiet for **60 s**
(`PROCTOR_COOLDOWN_SECONDS`). Durations are **seconds, not frames**, because a room camera runs at
0.9–6 frames/s depending on how full the hall is.

When an event **opens**, `_watch_seats` writes a `proctoring_events` row (`event_type`, `confidence`,
`timestamp` = when the condition *began*, `camera_id`, `review_status = unreviewed`), commits, and
publishes `proctoring.event`. **Only then** does its evidence clip start (§6.6): the live alert never
waits for a video. When the condition clears, the row gets `ended_at`.

### 6.6 Evidence clips

`features/proctoring/clips/` ([backend.md](../backend.md) §5):

- Each exam camera keeps the **last few seconds** in memory (`RingFrameBuffer`, bounded by age and by
  `CLIP_BUFFER_MAX_MEGABYTES`). Nothing outside a flagged moment is ever written.
- When an event opens, `ClipRecorder` starts a recording from **5 s before the condition began**
  (`CLIP_PRE_ROLL_SECONDS`) to **5 s after it cleared** (`CLIP_POST_ROLL_SECONDS`), capped at
  **45 s** (`CLIP_MAX_SECONDS`), cropped to the student's seat zone plus a margin
  (`CLIP_SCOPE=zone`). Overlapping events of one student on one camera share one recording.
- The instructor's own **Flag incident** button (`POST /api/exams/{id}/flags`) creates an
  `instructor_flag` event with the same pre- and post-roll.
- A worker thread encodes one clip at a time with ffmpeg (H.264, `yuv420p`, constant `CLIP_FPS`=5)
  into `CLIP_STORAGE_DIR` under a random 128-bit key. The database stores the key, never the video.
- **Watching**: only the flagged student's own section instructor and the university's directors
  (any instructor of the exam for a flag with no student); **never a student**. The player fetches
  `GET …/events/{event}/clip/stream` with the token in the Authorization header and plays it from a
  `blob:` URL (`shared/hooks/useClipVideo.js`, `components/ClipCell.jsx`). Every byte served writes
  `proctoring_clip_access_log`. A clip is never emailed or sent by WhatsApp.
- **Retention** follows the review: dismissed → deleted after 7 days; unreviewed or confirmed →
  90 days (`CLIP_RETENTION_*`, awaiting the university's sign-off). An hourly purge deletes the file,
  then marks the row `expired`.

### 6.7 Review and the end of the exam

- The event list (`GET /api/exams/{id}/events`) shows each flag as "Flagged for review" with its
  clip. **Confirm** or **Dismiss** → `PATCH /api/exams/{id}/events/{event}` →
  `services/event_review_service.py` `review_event` sets `review_status`, `reviewed_by`,
  `reviewed_at`. An event can never go back to `unreviewed`. Only instructors review; the UI never
  says "cheat", "violation" or "caught" (a test checks the wording).
- **End** (`POST /api/exams/{id}/end`, or the ticker at the scheduled end) → `end_exam`; ending
  during pre-attendance settles the register first. Ended exams with unreviewed flags are listed
  (`GET /api/exams/awaiting-review`). The post-exam report is a live query (Reports), never a stored
  document.

## 7. Live events: how the screen updates

`/ws/events` (`events_socket`): the browser connects, sends `{"type":"auth","token":…}` first, and
receives `{"type":"ready"}`, then every event for the sections it may see. Students are refused
(the events are about other people). The browser reconnects by itself with a backoff of 1, 2, 4 …
up to 15 s (`openEventStream`, `shared/api/ws.js`).

Events are published on the **in-process `EventHub`** (`core/realtime/hub.py`), filtered by
university and section:

| Event | Sent when | Typical reaction in the UI |
|---|---|---|
| `attendance.marked` | an AI mark was committed | reload the session; the student shows "AI · unreviewed" |
| `attendance.suggestion` | a borderline face (or a confirmed twin) | show Accept / Dismiss |
| `attendance.session_state` | a session started, ended or was finalized | refresh the page state |
| `exam.pre_attendance` | a student's first recognition in an exam | tick them off the register |
| `exam.state` | the exam changed state (grace closed, ended) | show present/absent counts |
| `proctoring.event` | a flag opened | add it to the list, play an alert |
| `proctoring.clip` | a clip finished encoding (or failed, with the reason) | show the player |

Because the hub lives in the API process, the API must run **one worker**. A second worker would
miss events published by the other (Redis pub/sub is the documented upgrade path).

## 8. The background ticker

`app/ticker.py` `run_ticker`, every **15 s** (`TICKER_INTERVAL_SECONDS`), one transaction per pass;
a failing pass is logged and the next one retries:

1. `end_overdue_sessions` (`features/attendance/jobs/attendance_jobs.py`): end active attendance
   sessions whose time is over. It **never** finalizes.
2. `close_due_grace_windows` (`features/proctoring/jobs/exam_jobs.py`): settle pre-attendance, send
   the exam-absence notices, run §4.6.
3. `end_overdue_exams`: stop monitoring exams past their end.

Also in the background: the periodic SIS sync (every 15 min), the clip encode worker, and the hourly
clip purge.

## 9. What is stored, and what never is

| Stored | Where | Why |
|---|---|---|
| 512 numbers per enrollment photo, with `model_version` | `face_embeddings` | what cameras compare against |
| SHA-256 of each enrollment photo file | `face_photo_hashes` | to refuse the same photo for two students |
| Twins a director confirmed are different people | `confirmed_distinct_pairs` (+ audit) | the twin rule |
| One row per student per lecture: `present`/`absent`, `marked_by` (`ai` or `instructor:<id>`), `confidence`, `review_status`, `timestamp` | `attendance` | the record; a database CHECK forces an AI row to carry a confidence |
| Every instructor change, with what it replaced | `manual_override_log` | accountability |
| Exam arrivals: `first_detected_at`, confidence, present/absent | `exam_pre_attendance` | the exam register |
| Flags: type, confidence, start/end, camera, review state and reviewer | `proctoring_events` | for a human to review; a CHECK forces a reviewer once reviewed |
| A short H.264 clip per flagged moment (file), and its key | `CLIP_STORAGE_DIR` + `proctoring_clips`, `proctoring_clip_access_log` | evidence for the reviewer; retention-limited |

**Never stored anywhere:** enrollment photos, camera frames (except inside a flagged clip), face
crops, K-of-T counts, suggestions, seat zones (all in memory for the session). **Never in a log:**
tokens, passwords, names, emails, phone numbers, student numbers ([backend.md](../backend.md) §9).

## 10. Every setting that changes behaviour

All are read by `backend/app/core/config/` from the environment (`backend/.env` locally,
`marsad/infra/.env.production` in production); every one is documented in `backend/.env.example`
and [backend.md](../backend.md) §7.

| Area | Setting | Default | Effect |
|---|---|---|---|
| Model | `FACE_CHECKPOINT_SOURCE` | `vggface2` | stock weights (D-ML-7); `finetuned` + `FACE_CHECKPOINT_PATH` for the team's checkpoint |
| Model | `INFERENCE_WORKERS`, `INFERENCE_TORCH_THREADS`, `INFERENCE_TIMEOUT_SECONDS`, `INFERENCE_WARMUP` | 1, 2, 120, true | the worker pool; warm-up loads models at startup |
| Model | `INFERENCE_MULTI_FACE_CHANNELS_LAST` | true | faster batches of several faces, same results |
| Detection | `MTCNN_MIN_PROBABILITY`, `MTCNN_MIN_FACE_SIZE`, `MTCNN_MARGIN` | 0.95, 40, 20 | which faces count |
| Matching | `MATCH_ACCEPT`, `MATCH_REVIEW`, `MATCH_MARGIN` | 0.47, 0.39, 0.05 | accept / review / reject |
| Matching | `MATCH_COMBINE` | `max` | a student's photos → one score (`mean`, `centroid` measured as alternatives) |
| Matching | `MATCH_TWO_PHOTO_AGREEMENT` | true | two-photo agreement |
| Matching | `MATCH_AUTO_MARK_LEVEL` | 0.70 | no automatic mark or exam arrival below it (empty = off) |
| Attendance | `CONFIRM_K`, `CONFIRM_WINDOW_SECONDS` | 3, 10 | K-of-T |
| Attendance | `SUGGESTION_DISMISS_FOR_SESSION` | true | Dismiss holds for the session |
| Enrollment | `ENROLL_MIN_PHOTOS`, `ENROLL_MAX_PHOTOS`, `ENROLL_CONSISTENCY`, `ENROLL_MAX_PHOTO_BYTES`, `ENROLL_QUALITY_GATE` | 3, 5, 0.60, 8 MiB, false | the batch rules |
| Identity | `DUPLICATE_SAME_IMAGE_SIMILARITY`, `DUPLICATE_LIKELY_SIMILARITY`, `DUPLICATE_POSSIBLE_SIMILARITY`, `TWIN_REVIEW_MARGIN` | 0.97, = accept, = review, 0.10 | one face, one identity |
| Proctoring | `YOLO_WEIGHTS`, `YOLO_IMAGE_SIZE`, `YOLO_PERSON_CONFIDENCE`, `YOLO_PHONE_CONFIDENCE` | `yolo11n.pt`, 640, 0.35, 0.25 | the object detector |
| Proctoring | `PROCTOR_FACE_NOT_VISIBLE_SECONDS`, `PROCTOR_MULTIPLE_PERSONS_SECONDS`, `PROCTOR_PHONE_SECONDS`, `PROCTOR_COOLDOWN_SECONDS` | 25, 6, 3, 60 | how long before a flag, and the quiet time after |
| Proctoring | `CAMERA_CODE_MINUTES`, `CAMERA_PAIR_MAX_FAILURES`, `CAMERA_PAIR_WINDOW_SECONDS` | 180, 10, 600 | pairing codes |
| Clips | `CLIP_ENABLED`, `CLIP_SCOPE`, `CLIP_PRE_ROLL_SECONDS`, `CLIP_POST_ROLL_SECONDS`, `CLIP_MAX_SECONDS`, `CLIP_FPS`, `CLIP_STORAGE_DIR`, `CLIP_RETENTION_DISMISSED_DAYS`, `CLIP_RETENTION_KEPT_DAYS` | true, zone, 5, 5, 45, 5, `var/clips`, 7, 90 | evidence clips |
| Runtime | `TICKER_INTERVAL_SECONDS` | 15 | the ticker |
| Frontend | `useCamera` width/height, JPEG quality; `openCameraStream` `intervalMs` | 1280×720, 0.92, 400 ms | in code (`shared/hooks/useCamera.js`, `shared/api/ws.js`) |

**Changing a threshold is a measured decision**, never a guess: judge it with
`ML/evaluation/recognition_eval.py` and `false_accept_eval.py` and record it in [ml.md](../ml.md).
`backend/tests/test_ml_characterization.py` pins every decision boundary.

## 11. What can go wrong, and what the user sees

| Situation | What happens | What the user sees |
|---|---|---|
| The models cannot load (no weights, bad file) | The API still starts; `/api/health` reports `face_recognition` not ready; camera sockets are refused with `model_unavailable`; enrollment answers 503 | A clear "model unavailable" error; everything else works |
| A stored embedding was made by another model | It is never compared; a startup warning counts them; the enrollment page shows a banner | Those students are not recognised until re-enrolled |
| The browser blocks the camera, or the page is not HTTPS | `useCamera` reports it | "This browser will not give the page a camera…" |
| Wi-Fi drops | Frames stop; draft rows are already saved; `/ws/events` reconnects by itself | Restart the camera; nothing is lost |
| The server is slow | Fewer frames per second (the ack paces the camera), never a backlog | Marks take a little longer |
| The session ended (button or ticker) | The camera socket answers `session_closed` | The camera stops |
| A stranger, or a picture on the wall | Below 0.70 it is only a suggestion; Dismiss holds for the session | A suggestion to dismiss, not a mark |
| An instructor marked someone while the camera was counting | The AI write is skipped | Nothing changes |
| An event's clip fails to encode | The event exists anyway; the clip row says `failed` with the reason | The flag, without a video |
| SMTP / Twilio credentials missing | Each notice is logged `failed` with the reason, never reported as sent | The notification log says failed |

## 12. Locally and in production

**Locally** (unchanged): the database from `marsad/docker-compose.yml` on 5434, the SIS on 4000/5173,
the API with `uvicorn app.main:app --port 8000 --workers 1` in `marsad/backend`, the UI with
`npm run dev` on 5174. Stock VGGFace2 weights are downloaded once into `~/.cache/torch/checkpoints`,
and `yolo11n.pt` sits next to wherever the API was started.

**In production** ([deployment.md](../deployment.md): Docker Compose on one AWS EC2 instance) the
same code runs with these differences, none of which change what the AI decides:

- the API image (`marsad/infra/docker/mrsad-api/Dockerfile`) has both stock weight files **baked
  in**, each checked against its SHA-256, so the `model_version` is exactly the one stored locally
  (`281cebca8662…`) and nothing is downloaded at runtime;
- Ultralytics is pinned (8.4.155, with headless OpenCV) in
  `marsad/infra/docker/mrsad-api/requirements-deploy.txt`;
- clips go to a Docker volume (`CLIP_STORAGE_DIR=/data/clips`);
- the browser reaches the API over **HTTPS/WSS** (the camera requires it), and `CORS_ORIGINS` names
  the dashboard's exact origin, which also gates the WebSocket `Origin`;
- still one uvicorn worker and one inference worker.

## 13. Tracing it yourself

| To see | Do |
|---|---|
| The WebSocket conversation | DevTools → Network → WS → `/ws/camera` (auth, bind, binary frames, acks) and `/ws/events` |
| Where frames arrive | `grep -rn "def stream_frames\|def stream_exam_frames" backend/app` |
| The per-face decision | `grep -rn "def process_frame\|def decide\|def require_agreement\|def require_auto_mark_level" backend/app ML/mrsad_ml` |
| K-of-T | a breakpoint in `AttendanceTracker._from_decision` |
| Seat checks | `grep -rn "def seat_observations\|def observe" ML/mrsad_ml/proctoring` |
| The rows of one lecture | `SELECT student_id, status, marked_by, round(confidence::numeric,3), review_status FROM attendance WHERE session_id = '<id>';` |
| The flags of one exam | `SELECT event_type, student_id, round(confidence::numeric,3), timestamp, ended_at, review_status FROM proctoring_events WHERE exam_session_id = '<id>' ORDER BY timestamp;` |
| A temporary log line | log ids and numbers only, never names (CLAUDE.md security rules), and remove it afterwards |

The full browser chain (enroll, attendance, Finalize, an exam, a drop) is the Playwright suite
`frontend/e2e/full-chain.spec.js` (recipe in marsad/CLAUDE.md "End-to-end").

## 14. Questions people ask

| Question | Answer |
|---|---|
| Does Marsad train a model on our students? | No. It uses stock pretrained models. Enrollment stores 512 numbers per photo; nothing is trained, and training never runs on this machine (D-ML-13). |
| Can someone rebuild a face from the stored numbers? | The numbers are what the model needs to compare faces, not an image. They are still biometric data and are treated as such: scoped per university, deletable (`DELETE …/face-enrollment`), and never sent anywhere. |
| Why not mark someone after one good frame? | One frame can be wrong; three agreeing frames within ten seconds rarely are. |
| Why 0.70 if 0.47 is the "accept" score? | 0.47 is measured for one comparison. A classroom makes thousands per minute (every face × every photo × every student), and a still picture repeats one mistake on every frame. 0.70 cuts wrong marks to about 1 in 100 sessions in a class of 40, at the cost of some genuine faces needing one click ([ml.md](../ml.md) §3). |
| Can a photo of a student fool it? | Possibly. A score cannot tell a live face from a printed one, and no liveness check exists. That is one reason every mark is a draft the instructor reviews. |
| Does proctoring decide that someone cheated? | Never. It flags a seat for a person to look at, with a clip. Only an instructor confirms or dismisses. |
| Why per seat and not per room? | Shared room cameras see many people. "Two people in the hall" means nothing; "two people in Sara's seat for 6 seconds" is worth a look. |
| Why are exam absences automatic and lecture absences not? | The spec: a lecture's register is the instructor's (Finalize); an exam's is decided by the grace window. |
| What happens if the server restarts mid-class? | Draft rows are in the database. The in-memory counts restart, and students are recognised again within seconds. Clips still being recorded are marked failed. |
| Who can see a clip? | The flagged student's own instructor and the university's directors, inside Marsad only. Never a student, never by email or WhatsApp. |

## 15. File map

**Frontend** (`frontend/src/`)

| File | Role |
|---|---|
| `shared/hooks/useCamera.js` | webcam access and JPEG capture |
| `shared/hooks/useCameraStream.js` | camera + socket together, used by all three camera pages |
| `shared/api/ws.js` | `openCameraStream` (frames, acks), `openEventStream` (live events) |
| `features/attendance/pages/AttendancePage.jsx`, `components/LiveAttendance.jsx`, `PendingFinalization.jsx`, `ExtraSessions.jsx`, `services/attendance.service.js` | attendance |
| `features/proctoring/pages/ProctoringPage.jsx`, `components/StartExam.jsx`, `LiveExam.jsx`, `PairedCameras.jsx`, `FlagRow.jsx`, `ClipCell.jsx`, `pages/CameraStationPage.jsx`, `components/Streaming.jsx`, `services/proctoring.service.js`, `clips.service.js` | proctoring and paired cameras |
| `features/enrollment/pages/EnrollmentPage.jsx`, `components/StudentEnrollment.jsx`, `DuplicateNotice.jsx`, `VerificationResult.jsx`, `services/enrollment.service.js` | enrollment |

**Backend** (`backend/app/`; on `main` each feature has `routes/` (the route table) → `controllers/`
(request handling) → `services/` (rules) → `repositories/` (queries))

| File | Role |
|---|---|
| `features/realtime/controllers/websocket_controller.py` | `/ws/camera` and `/ws/events`: origin check, first-message auth, bind |
| `core/realtime/protocol.py`, `core/realtime/hub.py` | socket auth helpers, `MAX_FRAME_BYTES`; the event hub |
| `core/inference/pool.py`, `matching_thresholds.py` | the worker pool; thresholds from settings |
| `features/attendance/controllers/camera_stream.py` | `open_live_session`, `stream_frames` |
| `features/attendance/services/live_attendance_service.py`, `live_session_registry.py`, `attendance_service.py` | per-frame decisions; live state; start/end/finalize/marks |
| `features/attendance/jobs/attendance_jobs.py`, `app/ticker.py` | ending overdue sessions; the ticker |
| `features/enrollment/services/enrollment_service.py`, `duplicate_service.py`, `agreement_service.py`, `recognition_service.py`, `verification_service.py`; `repositories/embedding_repository.py` | enrollment, identity rules, the pgvector search |
| `features/proctoring/controllers/camera_stream.py` | `open_live_exam`, `stream_exam_frames` |
| `features/proctoring/services/live_proctoring_service.py`, `live_exam_registry.py`, `exam_lifecycle_service.py`, `exam_absence_service.py`, `event_review_service.py`; `jobs/exam_jobs.py` | per-frame exam logic, live state, exam states, absences, review, scheduled transitions |
| `features/proctoring/clips/…` | ring buffer, recorder, encoder, storage, access rules, purge |
| `features/absence_automation/services/state_machine.py` | spec §4.6 (frozen code) |

**ML package** (`ML/mrsad_ml/`): see §2's table, and [ml.md](../ml.md) §7 for the package's layout and every definition's
place.
