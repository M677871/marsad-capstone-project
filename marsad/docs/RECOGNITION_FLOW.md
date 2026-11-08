# How a student gets marked present

*A guide to follow one camera frame from the instructor's click to the database, and to explain
it. Written 2026-11-02, after the ML improvements of [ML_PIPELINE.md](ML_PIPELINE.md) Part 2.
Paths are relative to `marsad/`. Search for the names; line numbers change.*

---

## 1. The flow on one screen

```
 Instructor clicks "Take attendance", then "Start camera"
        |
 FRONTEND (browser)  -- one JPEG frame (1280x720) -->  WebSocket /ws/camera
        ^                                                    |
        |                                       BACKEND (API process)
        |                                       checks the sign-in, binds the session
        |                                                    |  frame bytes
        |                                       INFERENCE WORKER (separate process)
        |                                       find faces -> crop -> 512 numbers per face
        |                                                    |  vectors
        |                                       BACKEND: search this class's roster
        |                                       -> accept / review / reject
        |                                       -> two-photo agreement -> 3 accepts in 10 s
        |                                                    |
        |                                       DATABASE: a draft "present" row (marked by AI)
        |<-- ack + "attendance.marked" event ----------------+
 The screen shows the student as "AI · unreviewed"
        |
 Instructor confirms or changes marks, then clicks "Finalize"
        |
 DATABASE: absences written, session closed  ->  absence automation runs
```

## 2. Step by step

| Step | What happens, in plain words | File | Function or class |
|---|---|---|---|
| a | The Attendance page asks the server what class is happening **now**. | `frontend/src/features/attendance/services/attendance.service.js` | `useCurrentSession` (`GET /api/attendance/current`) |
| a | The server finds the one scheduled class, or extra session, at this moment. No course picker. | `backend/app/features/scheduling/routes/scheduling_routes.py`, `backend/app/features/scheduling/services/schedule_service.py` | `get_current_session` → `current_session` |
| a | "Take attendance" opens an attendance session for that class. | `attendance.service.js`; `backend/app/features/attendance/routes/session_routes.py`; `backend/app/features/attendance/services/attendance_service.py` | `startAttendanceSession` → `start` → `start_session` |
| b | "Start camera" turns the webcam on and grabs frames as JPEG. | `frontend/src/shared/hooks/useCamera.js`, `useCameraStream.js` | `useCamera` (`start`, `capture`), `useCameraStream` |
| c | Frames go to the server **one at a time**: the next one leaves 400 ms after the server answers the last. | `frontend/src/shared/api/ws.js` | `openCameraStream` |
| d | The server accepts the socket only from an allowed origin; the **first message** must be the sign-in; then the socket is bound to the session. | `backend/app/features/realtime/routes/websocket_routes.py`, `backend/app/core/realtime/protocol.py` | `camera_socket`, `_authenticate_camera` |
| d | The attendance loop: receive a frame, process it, answer with an ack. | `backend/app/features/attendance/routes/camera_stream.py` | `stream_frames` |
| e | The frame goes to the inference worker process (the models never run in the API process). | `backend/app/core/inference/pool.py` | `InferencePool.embed_photos` → `_embed_photos` |
| f1 | **Find faces** with MTCNN. Keep a face only if the detector is at least 95% sure and the face is at least 40 px. | `ML/mrsad_ml/recognition/infrastructure/inference/mtcnn_face_detector.py`, `ML/mrsad_ml/recognition/rules/face_filter.py` | `MtcnnFaceDetector.detect`, `keeps_face` |
| f2 | **Crop** each face: the detector's box plus a 20 px margin, resized to 160×160. | `mtcnn_face_detector.py` | `MtcnnFaceDetector.detect` (MTCNN's `extract`) |
| f3 | **Make the embedding**: scale the pixels to −1…1, run the face network (stock VGGFace2), normalise the 512 numbers to length 1. Several faces in one frame go in one batch, and the worker hands such a batch to the network in a faster memory layout (same result). | `ML/mrsad_ml/recognition/infrastructure/inference/face_batching.py`, `facenet_embedder.py`, `multi_face_layout_embedder.py`, `ML/mrsad_ml/recognition/preprocessing/pixel_normalisation.py` | `stack`, `FaceEmbedder.embed`, `MultiFaceLayoutEmbedder.embed`, `normalise` |
| f4 | Return every face's box, confidence and vector. | `ML/mrsad_ml/recognition/pipelines/recognition_pipeline.py`; `pool.py` | `RecognitionPipeline.faces` (`EmbeddedFace`); `_vectors` (`FaceVector`) |
| g | **Search** the database: only this session's roster, only vectors of the same `model_version`; each student scored by their closest photo; the two best students kept. | `backend/app/features/enrollment/repositories/embedding_repository.py` | `best_per_student` |
| h | **Decide**: accept if the score is at least 0.47 and 0.05 ahead of the runner-up; review (a suggestion) if at least 0.39; otherwise nobody. | `ML/mrsad_ml/recognition/rules/match_rule.py`; thresholds from `backend/app/core/inference/matching_thresholds.py` | `decide`; `thresholds_from` |
| h | **Twin rule**: two students a director confirmed are different people, too close to tell apart → a suggestion, never a mark. | `backend/app/features/enrollment/services/recognition_service.py` | `guard_confirmed_twins` |
| h | **Two-photo agreement** (new): the student's two best photos must also agree, on average, at the same thresholds. | `backend/app/features/enrollment/services/agreement_service.py`; `ML/mrsad_ml/recognition/rules/photo_agreement.py` | `guard_photo_agreement`; `require_agreement`, `two_best_mean` |
| h | **Auto-mark level** (added 2026-11-05; off unless `MATCH_AUTO_MARK_LEVEL` is set): an accept scoring below the level becomes a suggestion, so it never counts towards a mark. | `backend/app/features/attendance/services/live_attendance_service.py`; `ML/mrsad_ml/recognition/rules/auto_mark_level.py` | `process_frame`; `require_auto_mark_level` |
| i | **K-of-T**: a student is marked only after 3 accepts inside 10 seconds. A review never counts. | `ML/mrsad_ml/recognition/tracking/attendance_tracker.py` | `AttendanceTracker.observe_decision` |
| j | The **draft record**: a `present` row, `marked_by = ai`, the best score as confidence, `unreviewed`. | `backend/app/features/attendance/services/live_attendance_service.py`; `attendance_service.py` | `process_frame` → `_record_mark` → `mark_present_by_ai` |
| k | The server answers the frame (`ack`) and publishes `attendance.marked`; the page reloads the session and shows the mark. | `live_attendance_service.py`; `websocket_routes.py`; `frontend/src/features/attendance/components/LiveAttendance.jsx` | `_record_mark` (`hub.publish`); `events_socket`; `openEventStream` → `refresh` → `useAttendanceSession` |
| l | The instructor **confirms**, **changes** a mark, or answers a suggestion. A change is logged. | `LiveAttendance.jsx`; `attendance.service.js`; `backend/app/features/attendance/routes/record_routes.py`; `attendance_service.py` | `confirmRecord`, `overrideRecord`, `answerSuggestion`; `override` → `set_record` (writes `manual_override_log`); `confirm_ai_mark` |
| m | **Finalize**: click → `POST /api/attendance/sessions/{id}/finalize` → everyone on the roster without a record gets an `absent` row (by the instructor, `confirmed`); the session becomes `finalized` with `finalized_at` and `finalized_by`. | `LiveAttendance.jsx`; `attendance.service.js`; `backend/app/features/attendance/routes/session_routes.py`; `attendance_service.py` | `finalize` mutation → `finalizeAttendanceSession` → `finalize` → `finalize_session` |
| n | In the same transaction, **absence automation** runs for the new final absences; notices are sent after the commit. | `backend/app/features/absence_automation/services/state_machine.py` | `run_for_session` |

## 3. Where the data is saved

| Table | Columns that matter | What it holds |
|---|---|---|
| `face_embeddings` | `student_id`, `embedding` (**vector(512)**), `model_version` (varchar 64) | One row per enrollment photo. The photo itself is never stored. |
| `face_photo_hashes` | `student_id`, `sha256` | A fingerprint of each enrollment photo file, to catch the same photo used twice. |
| `confirmed_distinct_pairs` | `student_a_id`, `student_b_id`, `reason`, `similarity` | Twins a director confirmed are different people. |
| `attendance_sessions` | `section_ids`, `status` (active / ended / finalized), `started_by`, `ended_at`, `finalized_at`, `finalized_by` | One class meeting. |
| `attendance` | `session_id`, `student_id`, `status` (present / absent), `confidence`, `marked_by` (`ai` or `instructor:<id>`), `review_status` (unreviewed / confirmed), `timestamp` | One row per student per session. A database check makes an AI mark carry a confidence. |
| `manual_override_log` | `performed_by`, `action_type`, `target_record_id`, `reason`, `details` | Every change an instructor makes, with what it replaced. |

**Never saved:** camera frames, face crops, the K-of-T counts and the suggestions (they live in
memory for the session only).

## 4. The numbers that matter

| What | Value now | Where to change it |
|---|---|---|
| Camera size the page asks for | 1280×720 | `useCamera` defaults (`frontend/src/shared/hooks/useCamera.js`) |
| JPEG quality of a frame | 0.92 | `capture` in `useCamera.js` |
| Pause after each ack | 400 ms | `intervalMs` in `openCameraStream` (`ws.js`) |
| Frames per second you really get | about 1.9 with one face, 1.0 with nine | measured (ML_PIPELINE.md Part 2) |
| Smallest face, detector certainty, crop margin | 40 px, 0.95, 20 px | `MTCNN_MIN_FACE_SIZE`, `MTCNN_MIN_PROBABILITY`, `MTCNN_MARGIN` |
| Accept / review / runner-up margin | 0.47 / 0.39 / 0.05 | `MATCH_ACCEPT`, `MATCH_REVIEW`, `MATCH_MARGIN` |
| How a student's photos give one score | `max` (the closest photo) | `MATCH_COMBINE` |
| **Two-photo agreement (new)** | **on** | `MATCH_TWO_PHOTO_AGREEMENT` |
| **Several faces embedded in the faster layout (new)** | **on** (speed only: the same decisions) | `INFERENCE_MULTI_FACE_CHANNELS_LAST` |
| **Auto-mark level (added 2026-11-05)** | **off** unless set; recommended 0.75 (ML_PIPELINE.md Part 3) | `MATCH_AUTO_MARK_LEVEL` |
| **Auto-mark level, since the update the same day** | **0.70 by default**: nobody is marked present below it | `MATCH_AUTO_MARK_LEVEL` (empty = off) |
| **A dismissed suggestion stays dismissed for the session (added 2026-11-05)** | **on** | `SUGGESTION_DISMISS_FOR_SESSION` |
| Twin margin | 0.10 | `TWIN_REVIEW_MARGIN` |
| K-of-T | 3 accepts in 10 s | `CONFIRM_K`, `CONFIRM_WINDOW_SECONDS` |
| Inference timeout, torch threads | 120 s, 2 | `INFERENCE_TIMEOUT_SECONDS`, `INFERENCE_TORCH_THREADS` |
| Page refresh of the session | every 15 s (and on every event) | `useAttendanceSession` (`attendance.service.js`) |

Every backend setting lives in `backend/app/core/config/recognition.py` and is set in
`backend/.env` (documented in `backend/.env.example` and `docs/CONFIGURATION.md`).

**What the new switches change.** With two-photo agreement on, a face that looks like only one of
a student's photos is no longer accepted: it becomes a suggestion, or nothing. On the held-out test
set this cut strangers auto-accepted from 15.9% to 10.5% of frames, and lost no genuine accept.
With the faster layout on, a frame with several faces is embedded in about 0.73 of the time (nine
faces). The decisions are the same, and a single face (so every enrollment photo) is computed
exactly as before.

## 5. How to follow it yourself

**Search terms** (from `marsad/`):

| Step | Command |
|---|---|
| frames leave the browser | `grep -rn "openCameraStream" frontend/src` |
| frames arrive | `grep -rn "def stream_frames" backend/app` |
| faces and vectors | `grep -rn "def _embed_photos\|def detect\|def embed" backend/app ML/mrsad_ml` |
| the search | `grep -rn "def best_per_student" backend/app` |
| the decision and K-of-T | `grep -rn "def decide\|def require_agreement\|def observe_decision" ML/mrsad_ml` |
| the database writes | `grep -rn "def mark_present_by_ai\|def finalize_session" backend/app` |

**A temporary log to watch one frame** (remove it afterwards; log ids and numbers, never names,
per CLAUDE.md's security rules):

- in `process_frame`, just before `sighting = live.tracker.observe_decision(...)`:
  `logger.info("face: %s %.3f %s", decision.outcome, decision.similarity, decision.student_id)`
  shows each face's verdict and score;
- in `stream_frames`, after `faces = photos[0].faces`: `len(faces)` shows how many faces the
  worker found;
- a breakpoint in `AttendanceTracker.observe_decision` shows the K-of-T count climbing
  (`confirmations`) until the outcome is `marked`.

**Run it locally:**
1. Start the database (`docker compose -f marsad/docker-compose.yml up -d`), the SIS (API on
   4000, UI on 5173), the API (`.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000
   --workers 1` in `marsad/backend`) and the dashboard (`npm run dev` in `marsad/frontend`, port 5174).
2. Sign in as an instructor through the SIS, open **Attendance**, click **Take attendance**, then
   **Start camera**.
3. In the browser's DevTools, **Network → WS**:
   - `/ws/camera`: sent messages are the sign-in, the bind, then binary frames; each received
     message is `{"type": "ack", "processed": true, "faces": 1, "marked": [...], "suggested": [...], "unmatched": 0}`;
   - `/ws/events`: `attendance.marked` when someone is marked, `attendance.suggestion` for a
     borderline face.

**Two SQL queries** (pgAdmin or `psql`; replace the ids):

```sql
-- The draft rows of one session
SELECT s.student_number, a.status, a.marked_by,
       round(a.confidence::numeric, 3) AS confidence, a.review_status, a.timestamp
FROM attendance a JOIN students s ON s.id = a.student_id
WHERE a.session_id = '<session id>'
ORDER BY a.timestamp;

-- The stored embeddings of one student (size and a short preview, not the whole vector)
SELECT id, model_version, vector_dims(embedding) AS dims,
       (embedding::real[])[1:3] AS first_three_values
FROM face_embeddings
WHERE student_id = '<student id>';
```

## 6. If someone asks me in an exam or a demo

**In 60 seconds.** The instructor opens Attendance and the system finds the class happening now.
The browser sends webcam frames, one at a time, over a WebSocket. A worker process finds each face,
crops it, and turns it into 512 numbers. The server compares those numbers only with the students
of this class, and only with vectors from the same model. A score above 0.47, clearly ahead of the
next student, is an accept; above 0.39 it is only a suggestion. The student's two best photos must
agree too. After three accepts within ten seconds, the student gets a draft "present" row marked
by the AI. The instructor reviews, can change anything (and every change is logged), and nothing
is final until they click Finalize. Finalize writes the absences and starts the absence rules.

| Question | Answer |
|---|---|
| Why embeddings? | Comparing 512 numbers is fast and works for people the model never saw; we store numbers, never photos. |
| Why a threshold? | A score is a similarity, not a yes/no. 0.47 was measured to keep false accepts rare; 0.39 sends doubtful faces to a person instead. |
| Why K-of-T? | One frame can be wrong. Three agreeing frames within ten seconds means the person was really there. |
| Why does the instructor finalize? | The AI only suggests. A human confirms, so a mistake never becomes an absence on its own. |
| What if the face is unknown? | Nobody on the roster scores high enough, so nothing is marked. Strangers who resemble one photo are now stopped by the two-photo rule. |
| What about twins? | A director can confirm two students are different people; when their scores are too close, the face goes to the instructor, never to a mark. |
| What if the camera drops? | Nothing is lost: frames are sent one at a time, the draft rows are already in the database, and the camera can be restarted. Nothing becomes an absence until Finalize. |
| What is saved, what is not? | Saved: one embedding per enrollment photo, attendance rows, overrides. Never saved: photos, camera frames, face crops. |

**Correction (2026-11-05).** "0.47 was measured to keep false accepts rare" holds for one
comparison only. A class camera compares each face with every photo of every student on the
roster, and a picture on the wall does not move, so at 0.47 a stranger's face is accepted as
some roster student far too often: on the held-out set, 13% of unknown faces in a class of 40
frame by frame, and about one wrong mark in every two sessions; a painting on the wall marked an
absent student in a real run. `MATCH_AUTO_MARK_LEVEL` is the fix: below it an accepted face is
only a suggestion (ML_PIPELINE.md Part 3 has the numbers and what it costs). The **confidence** on
an AI mark is the best score among the frames that confirmed it: a similarity from 0 to 1, not a
probability.

## 7. Last verified

**2026-11-02, on the final code** (both new switches on), with no git command:

- **Every name checked against the code.** 173 checks, none missing:
  - every file and path named here exists;
  - each function or class is found in its file;
  - each table column is in the database models (`face_embeddings.embedding` is `vector(512)`);
  - each number in §4 is the setting's default in `backend/app/core/config/recognition.py` (or the
    value in the frontend file named).
- **The six searches of §5** were run; each finds its target.
- **The flow was run end to end on a throwaway stack.**
  - The full chain (19 + 6 browser tests passed): camera enrollment, live attendance marked by the
    AI and confirmed, Finalize, an exam.
  - A camera stream of fixture photographs through `/ws/camera`:
    - each genuine face was marked after 3 frames;
    - two strangers, and a stranger beside a student, were never marked;
    - a simulated twin pair was suggested with both names, then marked on a clear lead.
  - The same runs with the new switches off gave the same outcomes.

**2026-11-05 (added):** the rows added that day (the auto-mark level and the sticky dismiss)
were checked against the code with the same checker, and the flow was run end to end on a
throwaway stack with the level off and at 0.75 (ML_PIPELINE.md Part 3 §15).
