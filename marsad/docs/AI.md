# Mrsad AI implementation roadmap

This document lists every AI, machine-learning, computer-vision and AI-driven automation piece
of Mrsad, in the order you would build them from nothing. Each step depends only on steps
before it, so a developer can write one piece, test it, and move on without hitting a missing
import or a circular reference.

It describes the code as it exists today. Use it in one of two ways:

- **To learn the system:** read it top to bottom. By the end you know how a webcam frame becomes
  an attendance mark, a proctoring event with a video clip, or a warning letter.
- **To rebuild or change a piece:** find its step, read its dependencies, and follow its "Logic
  flow". The tests named at the end of each step tell you how to check your work.

Very small helpers that only make sense together (for example the five box-geometry functions)
share one step. Every one of them is still named in that step.

> **Since 2026-11-01** the package is laid out by feature and layer
> ([ML_ARCHITECTURE.md](ML_ARCHITECTURE.md)). The steps below keep the file names they were written
> with (`config/__init__.py`, `protocols.py`, `matching/decision.py`, ...); §5 of that document gives
> every definition's new place. What each step computes is unchanged.

> **Since 2026-11-02** two measured changes are on by default: the two-photo agreement rule after
> the match decision, and multi-face batches embedded channels-last ([ML_PIPELINE.md](ML_PIPELINE.md)
> Part 2). How a student is marked, step by step: [RECOGNITION_FLOW.md](RECOGNITION_FLOW.md).

> **Since 2026-11-05** an auto-mark level can stop the camera from marking anyone below a set score
> (`MATCH_AUTO_MARK_LEVEL`; off unless set, recommended 0.75), and a dismissed suggestion stays
> dismissed for the session. Why a painting on the wall marked an absent student, and what the level
> costs: [ML_PIPELINE.md](ML_PIPELINE.md) Part 3.

---

## Contents

| Part | Steps | What it builds | Where |
|---|---|---|---|
| [A. ML foundations](#part-a--ml-foundations-no-dependencies) | 1–6 | Errors, event names, geometry, settings, interfaces | `marsad/ML/mrsad_ml` |
| [B. Pure decision logic](#part-b--pure-decision-logic-numbers-in-decisions-out) | 7–20 | Scoring, accept/review/reject, duplicates, K-of-T, photo quality | `marsad/ML/mrsad_ml` |
| [C. Proctoring logic](#part-c--proctoring-logic-seats-tracking-persistence) | 21–30 | Seat zones, person tracker, per-seat checks, the watcher | `marsad/ML/mrsad_ml/proctoring` |
| [D. The models](#part-d--the-models-computer-vision) | 31–38 | Face alignment, MTCNN, YOLO, the face embedder | `marsad/ML/mrsad_ml` |
| [E. Pipelines and loading](#part-e--pipelines-the-loader-and-the-public-surface) | 39–42 | Recognition and proctoring pipelines, the model loader | `marsad/ML/mrsad_ml` |
| [F. Serving models in the API](#part-f--settings-tables-and-model-serving-in-the-api) | 43–53 | ML settings, vector tables, the inference process pool | `marsad/backend/app/core` |
| [G. Recognition and enrollment](#part-g--recognition-search-and-enrollment) | 54–65 | pgvector search, twin rule, duplicate faces, enrollment | `marsad/backend/app/features/enrollment` |
| [H. Notifications](#part-h--notifications-how-automation-reaches-people) | 66–71 | Templates, email/WhatsApp channels, the outbox | `marsad/backend/app/core/notifications` |
| [I. Absence automation](#part-i--absence-automation-the-46-state-machine) | 72–84 | The warning/drop state machine and drop decisions | `marsad/backend/app/features/absence_automation` |
| [J. Live attendance](#part-j--live-attendance) | 85–98 | Camera frames to attendance marks and suggestions | `marsad/backend/app/features/attendance` |
| [K. Exam lifecycle](#part-k--exam-lifecycle-and-live-exam-state) | 99–104 | Live exam state, pre-attendance, exam absences, review | `marsad/backend/app/features/proctoring` |
| [L. Evidence clips](#part-l--evidence-clips-video-of-each-flagged-moment) | 105–128 | Frame buffers, clip windows, ffmpeg encoding, retention | `marsad/backend/app/features/proctoring/clips` |
| [M. Live proctoring](#part-m--the-live-proctoring-frame-path) | 129–138 | Exam frames to arrivals and proctoring events | `marsad/backend/app/features/proctoring` |
| [N. Putting it together](#part-n--composition-the-ticker-the-camera-socket-and-startup) | 139–142 | The ticker, the camera socket, startup, health | `marsad/backend/app` |
| [O. The browser side](#part-o--the-browser-side) | 143–151 | Webcam capture, frame streaming, review screens | `marsad/frontend/src` |
| [P. Offline evaluation](#part-p--offline-evaluation-measuring-the-models) | 152–160 | Metrics and benchmarks that set the thresholds | `marsad/ML` |
| [Q. Offline training](#part-q--offline-training-colab-only) | 161–170 | The ArcFace fine-tuning notebook and its hand-off | `marsad/ML/senior.ipynb` |

---

## What is in scope, and what is not

**In scope:**
- face detection, alignment and embedding;
- identity matching, the twin rule and duplicate-face checks at enrollment;
- the enrollment photo-quality gate;
- live attendance by camera, with K-of-T confirmation;
- exam proctoring: seats, the person tracker, the three checks and the persistence watcher;
- evidence clips;
- the absence-automation state machine and the notifications it sends;
- the scheduled jobs that make absences final;
- the browser code that captures and streams frames;
- the offline evaluation and training code.

**Out of scope:**
- **The mock SIS (`SIS/`).** It has no AI, and the team decided it is not refactored.
- **Plain data features with no AI in them:** sign-in, SIS sync, scheduling, enrollment *search*
  and the report screens. Reports only *read* what the AI and the automation wrote, such as
  confidences, review states and absence counts. The one shared rule they use, the absence count,
  is Step 73.

### What must already exist before Part F
Parts A–E (the `mrsad_ml` package) depend on nothing in the backend. From Part F on, the steps
use the backend's ordinary, non-AI building blocks. They are not part of this roadmap, but they
must be in place first, or the imports below will fail:

| Building block | File |
|---|---|
| `Settings` (pydantic settings read from `.env`) | `marsad/backend/app/core/config.py` |
| Database engine, `Base`, the UUID/created-at mixins | `marsad/backend/app/core/database.py`, `core/orm.py` |
| Enums (`AttendanceStatus`, `ProctoringEventType`, `ClipStatus`, …) | `marsad/backend/app/core/enums.py` |
| SIS-mirrored models: `Student`, `Instructor`, `Course`, `CourseSection`, `InstructorAssignment`, `SectionEnrollment` | `marsad/backend/app/core/reference/` |
| `Principal`, `visible_sections`, `can_view_student` | `marsad/backend/app/core/identity/` |
| `APIError` and the error handlers | `marsad/backend/app/core/errors.py` |
| `EventHub` and `Event` (the in-process publish/subscribe bus for live events) | `marsad/backend/app/core/realtime/hub.py` |
| WebSocket helpers: origin check, first-message auth, `MAX_FRAME_BYTES`, `_is_close_request` | `marsad/backend/app/core/realtime/protocol.py` |
| `ManualOverrideLog` and `NotificationLog` (audit tables) | `marsad/backend/app/core/audit/models.py` |
| The SIS client and its `SISRosterWriter` port (the one SIS write) | `marsad/backend/app/core/sis_client.py`, `core/sis_ports.py` |
| Request dependencies `DBSession`, `Now`, `AppSettings`, `TeachingUser`, `DirectorUser` | `marsad/backend/app/core/deps.py` |
| Attendance sessions: `AttendanceSession`, `start_session`, `end_session`, `session_roster`, `records_for`, `can_manage` | `marsad/backend/app/features/attendance/` |
| Exam room-camera pairing codes: `issue_camera_code`, `redeem_camera_code` | `marsad/backend/app/features/proctoring/service.py` |

---

## Rules every step follows
These come from the project's own rules (root `CLAUDE.md`). If a step seems to do something the
long way, one of these is usually the reason.

1. **A human decides; the AI only suggests.**
   - Every AI result stores a confidence, a timestamp and a review state.
   - The data always separates what the model observed (`marked_by="ai"`) from what a person
     confirmed.
   - Only an instructor moves a proctoring event out of `unreviewed`.
2. **No fakes.** No step returns a made-up AI result. If a model cannot load, the request fails
   with a reason (HTTP 503), and nothing pretends to work.
3. **Vectors from different models are never compared.** Every stored face vector carries the
   `model_version` that made it, and every search filters on it.
4. **Photos are never stored.** Enrollment and camera frames exist only in memory for one call.
   The only images ever written to disk are finished evidence clips, which are deleted on a
   retention schedule.
5. **No model is trained on this machine.** Training happens in Google Colab (Part Q). Running
   models on CPU (inference) is what the platform does.
6. **The database is reached only through the ORM** (SQLAlchemy). This includes the vector search.
7. **External services fail loudly.** A notice that could not be sent is logged as `failed` with
   a reason, never as `sent`.
8. **No personal data in logs.** A log line says what kind of thing happened. Who it concerned
   lives in the audit tables.
9. **Evidence is never pushed.** A clip, or a link to one, is never emailed or sent by WhatsApp,
   and never shown to a student.

---

## The layers at a glance
Each layer only uses the layers below it.

```text
 Browser (Part O)        useCamera ─► openCameraStream ─► /ws/camera        review screens
                                                              │
 API composition (N)     camera_socket ─► _stream / _stream_exam      run_ticker
                                │                    │                    │
 Features (G–M)        process_frame        process_exam_frame      jobs: end sessions,
                       (attendance)         (proctoring + clips)    close grace windows
                            │                    │                         │
                       best_per_student     seat_observations         run_for_absence
                       guard_confirmed_twins ProctoringWatcher         (automation) ─► outbox
                            │                    │
 Model serving (F)      InferencePool ─► worker processes (_embed_photos, _detect_scene)
                                              │
 Pipelines (E)          ModelLoader ─► RecognitionPipeline, ProctoringPipeline
                                              │
 Models (D)             MtcnnFaceDetector, FaceEmbedder, YoloObjectDetector
                                              │
 Pure logic (B, C)      decide, AttendanceTracker, duplicate_tier, quality, seats, watcher
                                              │
 Foundations (A)        errors, events, geometry, config, protocols
```

## How to test as you go
Parts A–E are tested through the backend's test suite. Run the tests from `marsad/backend`:

```bash
.venv/Scripts/python -m pytest tests/test_matcher.py tests/test_attendance_logic.py \
  tests/test_proctoring_logic.py tests/test_ml_package.py tests/test_ml_options.py \
  tests/test_ml_duplicates.py tests/test_quality_gate.py tests/test_twin_review.py
```

`tests/test_ml_models.py` loads the real weights. It is skipped, with the reason shown, when the
weights are not on the machine.

From Part F on, the backend tests replace the model with a stand-in, `tests/fake_inference.py`
(`StubInferencePool`), so they run without torch. It is a test double, not a fake feature: it
never runs in the application.

**Never run two pytest sessions at once:** they share the `mrsad_test` database and clean it
between tests.

---

# Part A — ML foundations (no dependencies)

---
### Step 1: Error classes (`MrsadMLError`, `ModelUnavailableError`, `NoFaceError`, `MultipleFacesError`)
- **Full File Path:** `marsad/ML/mrsad_ml/errors.py`
- **Category:** ML
- **Dependencies:** None.
- **Simple Explanation:** The ML package needs a way to say "something went wrong" that is not tied
  to HTTP. These four exception classes are that vocabulary. The backend catches them and turns
  them into its own error responses.
  - `ModelUnavailableError` means a model could not be loaded. It must never be quietly turned
    into a weaker result: a wrong model produces vectors that look fine and mean nothing.
- **Input / Output:**
  - **Inputs:** `MultipleFacesError(count: int)` takes the number of faces found. The others take
    an ordinary message string.
  - **Outputs:** Exception classes. `MultipleFacesError` keeps `.count` and builds the message
    "expected exactly one face, found N".
- **Implementation Goal & Logic Flow:**
  1. Define `MrsadMLError(Exception)` as the base class.
  2. Subclass it three times: `ModelUnavailableError`, `NoFaceError` and `MultipleFacesError`.
  3. Give `MultipleFacesError.__init__` a `count` argument. Call `super().__init__` with the
     readable message and store `self.count`.
  4. Check: `issubclass(NoFaceError, MrsadMLError)` is true, and `MultipleFacesError(2).count == 2`.

---
### Step 2: Proctoring event names (`EventType`, `FACE_NOT_VISIBLE`, `MULTIPLE_PERSONS`, `PHONE_DETECTED`, `ALL_TYPES`)
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/events.py`
- **Category:** Computer Vision
- **Dependencies:** None.
- **Simple Explanation:** The spec (§4.5) names exactly three things worth an instructor's
  attention during an exam:
  - a student's face is not visible;
  - more than one person is in a seat;
  - a phone is visible.
  
  This file fixes those three names as one closed set. Everything else (the checks, the watcher,
  the database enum, the UI) uses these strings, so a typo cannot create a fourth kind of event.
- **Input / Output:**
  - **Inputs:** None.
  - **Outputs:**
    - `EventType`: a `Literal` of the three strings;
    - one constant per string;
    - `ALL_TYPES`, a tuple of all three.
- **Implementation Goal & Logic Flow:**
  1. Declare `EventType = Literal["face_not_visible", "multiple_persons", "phone_detected"]`.
  2. Declare one typed constant per value.
  3. Declare `ALL_TYPES` as a tuple of the three constants, in that order.
  4. Check: `len(ALL_TYPES) == 3`.

---
### Step 3: Box geometry helpers (`Box`, `area`, `intersection`, `iou`, `containment`, `centre`)
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/geometry.py`
- **Category:** Computer Vision
- **Dependencies:** None.
- **Simple Explanation:** Detectors describe what they find as rectangles. These five functions
  answer the only questions the proctoring logic ever asks about rectangles:
  - how big is it?
  - how much do two rectangles overlap?
  - how much of one lies inside another?
  - where is its middle?
- **Input / Output:**
  - **Inputs:** `Box = tuple[float, float, float, float]`, meaning `(x1, y1, x2, y2)` in pixels,
    top-left to bottom-right.
  - **Outputs:**
    - `area(box) -> float`: width × height, and never negative.
    - `intersection(a, b) -> float`: the area of the overlap.
    - `iou(a, b) -> float`: overlap ÷ union, from 0 to 1.
    - `containment(inner, outer) -> float`: the fraction of `inner` that lies inside `outer`,
      from 0 to 1.
    - `centre(box) -> (x, y)`.
- **Implementation Goal & Logic Flow:**
  1. `area`: `max(0, x2-x1) * max(0, y2-y1)`. Clamping to 0 means a malformed box has no area.
  2. `intersection`: take the overlap rectangle (the larger left and top, the smaller right and
     bottom), then clamp its width and height at 0 before multiplying.
  3. `iou`: union = `area(a) + area(b) - intersection`. Return 0 when the union is 0.
  4. `containment`: `intersection(inner, outer) / area(inner)`, or 0 when `inner` has no area.
     This is used, rather than IoU, when the boxes are different kinds of thing (a face inside
     a person, a phone over a seat). IoU would punish the size difference and hide a real
     overlap.
  5. `centre`: the midpoint of the two corners.
  6. Check: `iou(b, b) == 1`, `containment(small, big) == 1` when `small` is inside `big`, and
     boxes that do not touch give 0.

---
### Step 4: `derived_version`
- **Full File Path:** `marsad/ML/mrsad_ml/embedding/versions.py`
- **Category:** ML
- **Dependencies:** None.
- **Simple Explanation:** Every stored face vector records which model made it, its
  `model_version`, so vectors from different models are never compared. A pipeline *variant*
  that changes how a vector is computed (mirror-image averaging, a different alignment) creates
  a new "space" of vectors even with the same weights. This function gives such a variant its
  own version name.
- **Input / Output:**
  - **Inputs:** `base_version: str` (a 64-character SHA-256 hex string) and `tag: str` (for
    example `"flip-tta-v1"`).
  - **Outputs:** A new 64-character hex string. It fits the existing database column with no
    migration, and is identical on every machine.
- **Implementation Goal & Logic Flow:**
  1. Join the two strings as `f"{base_version}|{tag}"`.
  2. Return `hashlib.sha256(...encode()).hexdigest()`.
  3. Check: the same input gives the same output, and a different tag gives a different
     version of length 64 (`tests/test_ml_options.py::test_a_variant_gets_its_own_model_version_that_fits_the_column`).

---
### Step 5: Model constants and configuration (`config/__init__.py`)
- **Full File Path:** `marsad/ML/mrsad_ml/config/__init__.py`
- **Category:** ML
- **Dependencies:** Step 2 (event names, used by `Durations.for_type`).
- **Simple Explanation:** This is the single file that holds every tunable number in the ML
  package (thresholds, durations, model names), each with its calibrated default. No other
  module invents a number of its own. The backend reads its `.env` and builds these objects, so
  a value set there wins.
- **Input / Output:**
  - **Inputs:** Each class is a frozen dataclass; pass keyword arguments to override a default.
  - **Outputs:**
    - **Constants:**
      - `EMBEDDING_DIMENSIONS = 512`;
      - `IMAGE_SIZE = 160`;
      - `PERSON_CLASS = 0` and `PHONE_CLASS = 67` (COCO class ids);
      - the type aliases `CheckpointSource` (`"finetuned"|"vggface2"`) and `Combine`
        (`"max"|"mean"|"centroid"`).
    - **Settings classes:**

      | Class | Fields and defaults |
      |---|---|
      | `FaceDetectorConfig` | `margin=20`, `min_face_size=40`, `min_probability=0.95` |
      | `EmbedderConfig` | `source="vggface2"`, `checkpoint_path=None`, `torch_threads=None` |
      | `MatchingConfig` | `accept=0.47`, `review=0.39`, `margin=0.05`, `combine="max"` |
      | `DuplicateConfig` | `same_image_similarity=0.97`, `likely_similarity=None`, `possible_similarity=None`, `twin_review_margin=0.10` |
      | `ConfirmationConfig` | `confirm_k=3`, `window_seconds=10.0` |
      | `QualityConfig` | `enabled=False`, plus eight bounds (face size 60, sharpness 4, brightness 45–190, contrast 18, yaw 0.6, roll 25°, probability 0.98) |
      | `ObjectDetectorConfig` | `weights="yolo11n.pt"`, `image_size=640`, `person_confidence=0.35`, `phone_confidence=0.25`, min sizes 0 |
      | `Durations` | `face_not_visible=25`, `multiple_persons=6`, `phone_detected=3`, `cooldown=60` seconds, plus `for_type(event_type)` |
      | `WatcherConfig` | `gap_tolerance=5.0`, `clear_after=None` |
      | `SeatConfig` | `overlap=0.35`, `smoothing=0.25`, `face_in_person=0.5`, `exclusive=False` |
      | `TrackerConfig` | `iou_threshold=0.3`, `max_misses=5`, `min_hits=1` |
- **Implementation Goal & Logic Flow:**
  1. Write the constants first; nothing else repeats them.
  2. Write each settings group as `@dataclass(frozen=True)`. Frozen means a running pipeline
     cannot change its own thresholds.
  3. For each field, write a comment saying why the default is what it is. For example, phones
     get a lower confidence bar because missing one costs more than a false alarm a human
     dismisses.
  4. Write `Durations.for_type(event_type)`, which returns the matching duration from a small
     dict keyed by the three constants from Step 2.
  5. Leave the "options" off by default (`clear_after=None`, `exclusive=False`, `min_hits=1`,
     `QualityConfig.enabled=False`). Turning one on is a measured team decision
     (`docs/ML_PIPELINE.md`).
  6. Check: `Durations().for_type("phone_detected") == 3.0`. These tests pin the defaults:
     - `tests/test_ml_package.py::test_the_calibrated_defaults_are_the_ones_in_config`;
     - `tests/test_ml_options.py::test_the_backend_defaults_are_the_packages_calibrated_ones`,
       which keeps `MatchingConfig` equal to the backend's `MATCH_*` settings.

---
### Step 6: The four model roles (`FaceDetector`, `Embedder`, `Matcher`, `ObjectDetector`)
- **Full File Path:** `marsad/ML/mrsad_ml/protocols.py`
- **Category:** ML
- **Dependencies:** None at run time. The type hints name classes from later steps, imported
  only for type checking (`TYPE_CHECKING`).
- **Simple Explanation:** Code that *uses* a model (the pipelines, the worker, the evaluation
  harness) should not care which model it is. These four small interfaces say what each role
  must offer. Any class with the right methods fits, and mypy checks it. This makes it possible
  to swap MTCNN or YOLO for another model without editing the callers.
- **Input / Output:**
  - **Inputs:** None; these are `typing.Protocol` classes.
  - **Outputs:**
    - `FaceDetector.detect(image) -> list[DetectedFace]`
    - `Embedder.info -> EmbedderInfo` and `Embedder.embed(crops: Tensor (N,3,160,160)) -> Tensor (N,512)`
    - `Matcher.decide(candidates) -> MatchDecision`
    - `ObjectDetector.detect(image) -> SceneDetections`
- **Implementation Goal & Logic Flow:**
  1. Put `from __future__ import annotations` at the top, and do the imports of the concrete
     result types inside `if TYPE_CHECKING:`, so this file imports nothing heavy at run time.
  2. Declare each class as `class X(Protocol):` with one method (plus the `info` property for
     the embedder) whose body is `...`.
  3. Check: `import mrsad_ml.protocols` works in a Python that has no torch installed.

---

# Part B — Pure decision logic (numbers in, decisions out)
Nothing in this part touches a model, a database or the clock. Every function takes plain
values and returns plain values, so it can be tested with hand-written numbers.

---
### Step 7: `student_score`
- **Full File Path:** `marsad/ML/mrsad_ml/matching/scoring.py`
- **Category:** ML
- **Dependencies:** Step 5 (`Combine`).
- **Simple Explanation:** A student enrolls with 3–5 photos, and each becomes a vector. When a
  face appears on camera, we need one score per student. This function is the rule that turns
  "this face against each of the student's photos" into that one number. The backend's
  database search (Step 54) does the same calculation in SQL. This plain-numpy copy exists for
  the evaluation harness and for a test that pins the two together.
- **Input / Output:**
  - **Inputs:**
    - `photos: np.ndarray` of shape (n, 512), the unit vectors;
    - `face: np.ndarray` of shape (512,);
    - `combine`: `"max"`, `"mean"` or `"centroid"`.
  - **Outputs:** `float`, the cosine similarity (higher means more alike).
- **Implementation Goal & Logic Flow:**
  1. Because every vector has length 1, `photos @ face` gives the cosine similarity to each
     photo.
  2. `"max"` returns the best photo's similarity, so one poor photo costs nothing. This is the
     platform default.
  3. `"mean"` returns the average similarity, so every photo has to agree.
  4. `"centroid"` averages the photo vectors, then returns `centroid @ face / ‖centroid‖`.
  5. Raise `ValueError` for any other value.
  6. Check: when the face equals one of the photos, `"max"` returns 1.0
     (`tests/test_ml_options.py::test_a_student_scores_by_their_best_photo_their_average_or_their_centroid`).

---
### Step 8: Match data types (`Candidate`, `Thresholds`, `MatchDecision`, `Outcome`)
- **Full File Path:** `marsad/ML/mrsad_ml/matching/decision.py`
- **Category:** ML
- **Dependencies:** None.
- **Simple Explanation:** These are the values that the identity decision passes around:
  - one scored student (`Candidate`);
  - the three numbers that define the decision (`Thresholds`);
  - the verdict (`MatchDecision`).
- **Input / Output:**
  - **Inputs:**
    - `Candidate(student_id: UUID, similarity: float)`;
    - `Thresholds(accept, review, margin)`.
  - **Outputs:**
    - `MatchDecision(outcome, student_id, similarity, runner_up, ambiguous=False)`, where
      `outcome` is `"accept" | "review" | "reject"`.
    - `Thresholds.__post_init__` raises `ValueError` unless
      `0 <= review <= accept <= 1` and `margin >= 0`.
- **Implementation Goal & Logic Flow:**
  1. Write three frozen dataclasses.
  2. Validate `Thresholds` in `__post_init__`, so impossible settings fail at startup rather
     than producing odd decisions later.
  3. Check: `Thresholds(accept=0.3, review=0.5, margin=0)` raises.

---
### Step 9: `decide`
- **Full File Path:** `marsad/ML/mrsad_ml/matching/decision.py`
- **Category:** ML
- **Dependencies:** Step 8.
- **Simple Explanation:** This is the heart of recognition. Given every roster student's score
  for one face, it decides:
  - **accept** (mark them automatically), only when the best score is high *and* clearly ahead
    of the runner-up;
  - **review** (show the instructor a suggestion);
  - **reject** (do nothing).
  
  The runner-up margin matters because classrooms contain siblings and lookalikes. A score that
  is high for two students at once is not evidence for either.
- **Input / Output:**
  - **Inputs:** `candidates: Iterable[Candidate]`, in any order, and `thresholds: Thresholds`.
  - **Outputs:** `MatchDecision`.
- **Implementation Goal & Logic Flow:**
  1. Sort the candidates by similarity, highest first. If there are none, return
     `reject` with similarity 0.
  2. Let `best = ranked[0]`, and `runner_up` be the second similarity, or `None`.
  3. `clear = runner_up is None or best - runner_up >= margin`.
  4. If `best >= accept and clear`, return `accept` for `best.student_id`.
  5. Otherwise, if `best >= review`, return `review` for `best.student_id`, with
     `ambiguous = not clear`. This covers "high but too close to the runner-up": a human
     decides.
  6. Otherwise return `reject`, with no student.
  7. Check, with the thresholds 0.47 / 0.39 / 0.05 (the unit tests are in `tests/test_matcher.py`):
     - 0.80 vs 0.20 → accept;
     - 0.80 vs 0.78 → review, ambiguous;
     - 0.42 → review;
     - 0.10 → reject.

---
### Step 10: `review_confirmed_twins`
- **Full File Path:** `marsad/ML/mrsad_ml/matching/decision.py`
- **Category:** ML
- **Dependencies:** Step 8.
- **Simple Explanation:** The stock face model cannot reliably tell identical twins apart. When a
  director has confirmed that two students are different people (Step 61), and the camera's best
  two candidates are exactly that pair with scores close together, the automatic mark becomes a
  suggestion. The instructor then decides which twin it is.
- **Input / Output:**
  - **Inputs:** `decision: MatchDecision`, `confirmed_distinct: bool`, `margin: float`.
  - **Outputs:** Either the same decision, unchanged, or a new `review` decision for the same
    student with `ambiguous=True`.
- **Implementation Goal & Logic Flow:**
  1. Return the decision unchanged if any of these holds:
     - it is not an accept;
     - the pair is not confirmed distinct;
     - there is no runner-up;
     - the lead is at least `margin`.
  2. Otherwise build and return `MatchDecision("review", same student, same similarity, same
     runner_up, ambiguous=True)`.
  3. `margin = 0` turns the rule off, because every lead is ≥ 0.
  4. Check: 0.60 vs 0.55 with margin 0.10 becomes review, and 0.60 vs 0.45 stays accept.
     - Unit test: `tests/test_ml_duplicates.py::test_the_twin_rule_only_ever_turns_an_accept_into_a_review`.
     - Through the API: `tests/test_twin_review.py`.

---
### Step 11: `consistency`
- **Full File Path:** `marsad/ML/mrsad_ml/matching/decision.py`
- **Category:** ML
- **Dependencies:** None.
- **Simple Explanation:** An enrollment batch is accepted only if **every pair** of photos looks
  like the same person. Averaging would let one photo of somebody else hide behind several good
  ones. This returns the weakest pairwise similarity.
- **Input / Output:**
  - **Inputs:** `similarities: Iterable[float]`, the pairwise scores.
  - **Outputs:** `float`, the minimum, or `1.0` when there are none.
- **Implementation Goal & Logic Flow:**
  1. Turn the input into a list.
  2. Return `min(values)`, or `1.0` for an empty list.
  3. The backend has its own `_weakest_pair` (Step 62) that computes the pairwise scores from
     the vectors. Both apply the same "weakest pair" rule.
  4. Check: `consistency([0.9, 0.5, 0.8]) == 0.5`.

---
### Step 12: `ThresholdMatcher`
- **Full File Path:** `marsad/ML/mrsad_ml/matching/decision.py`
- **Category:** ML
- **Dependencies:** Steps 8, 9.
- **Simple Explanation:** A small object that holds its thresholds and offers `decide(candidates)`.
  It exists so that code which wants "a matcher" (the `Matcher` protocol from Step 6) can be
  handed one, rather than handling the settings itself.
- **Input / Output:**
  - **Inputs:** `ThresholdMatcher(thresholds)`, then `.decide(candidates)`.
  - **Outputs:** `MatchDecision`.
- **Implementation Goal & Logic Flow:**
  1. Store the thresholds in `__init__`.
  2. `decide` returns `decide(candidates, self.thresholds)`.
  3. Check: it satisfies `protocols.Matcher` under mypy.

---
### Step 13: Duplicate-tier types (`DuplicateTier`, `TIER_ORDER`, `DuplicateThresholds`)
- **Full File Path:** `marsad/ML/mrsad_ml/matching/duplicates.py`
- **Category:** ML
- **Dependencies:** None.
- **Simple Explanation:** "One face, one identity": a new enrollment photo must not be someone
  who is already enrolled under another record. The closeness of a match is put into four tiers,
  from harmless to blocked:
  1. `none`;
  2. `possible_match`;
  3. `likely_same_person`;
  4. `same_photo`.
- **Input / Output:**
  - **Inputs:** `DuplicateThresholds(same_image, accept, review)`.
  - **Outputs:**
    - `DuplicateTier`, a `Literal` of the four names;
    - `TIER_ORDER`, the four names from least to most severe;
    - validation that `0 <= review <= accept <= same_image <= 1`.
- **Implementation Goal & Logic Flow:**
  1. Declare the `Literal`, then the ordered tuple.
  2. Write a frozen dataclass whose `__post_init__` raises `ValueError` on a bad order.
  3. Check: `DuplicateThresholds(0.97, 0.47, 0.39)` works, and swapping `accept` and `review`
     raises.

---
### Step 14: `duplicate_tier`
- **Full File Path:** `marsad/ML/mrsad_ml/matching/duplicates.py`
- **Category:** ML
- **Dependencies:** Step 13.
- **Simple Explanation:** Puts one other student's best similarity to the new photos into a tier,
  using the platform's own thresholds:
  - **`same_photo`:** the identical file, or a near-perfect score. Two people never share a
    photograph.
  - **`likely_same_person`:** at or above the accept score, the point at which attendance itself
    would treat the two faces as one person.
  - **`possible_match`:** at or above the review score.
  - **`none`:** anything lower.
- **Input / Output:**
  - **Inputs:** `similarity: float`, `thresholds: DuplicateThresholds`, `same_file: bool = False`.
  - **Outputs:** `DuplicateTier`.
- **Implementation Goal & Logic Flow:**
  1. Return `"same_photo"` if `same_file` is true or `similarity >= same_image`.
  2. Otherwise `"likely_same_person"` if `similarity >= accept`.
  3. Otherwise `"possible_match"` if `similarity >= review`.
  4. Otherwise `"none"`.
  5. Check (`tests/test_ml_duplicates.py`): 0.98 → same_photo, 0.5 → likely,
     0.4 → possible, 0.1 → none, and `same_file=True` at 0.1 → same_photo.

---
### Step 15: `most_severe`
- **Full File Path:** `marsad/ML/mrsad_ml/matching/duplicates.py`
- **Category:** ML
- **Dependencies:** Step 13.
- **Simple Explanation:** When several students match, the enrollment refusal is about the worst
  one. This picks the most severe tier from a list.
- **Input / Output:**
  - **Inputs:** `tiers: Iterable[DuplicateTier]`.
  - **Outputs:** The most severe `DuplicateTier`, or `"none"` for an empty list.
- **Implementation Goal & Logic Flow:**
  1. Return `max(tiers, key=TIER_ORDER.index, default="none")`.
  2. Check: `most_severe(["possible_match", "same_photo"]) == "same_photo"`.

---
### Step 16: Sighting types (`Sighting`, `_Window`)
- **Full File Path:** `marsad/ML/mrsad_ml/matching/confirmation.py`
- **Category:** ML
- **Dependencies:** None.
- **Simple Explanation:**
  - `Sighting` is what one face in one frame turned into: marked, still counting, suggested,
    ignored, or already present.
  - `_Window` remembers one student's recent "accept" sightings, so the tracker in Step 17 can
    count how many happened in the last few seconds.
- **Input / Output:**
  - **Inputs:** `Sighting(student_id, similarity, outcome, confirmations=0, confidence=None)`.
  - **Outputs:**
    - `_Window.add(now, similarity, window) -> int` returns how many hits remain inside the
      window.
    - `_Window.prune(now, window)` drops old hits.
    - `_Window.best` is the highest similarity still in the window.
- **Implementation Goal & Logic Flow:**
  1. Declare `Outcome = Literal["marked", "counting", "suggested", "ignored", "already_present"]`.
  2. Write `Sighting` as a frozen dataclass.
  3. Give `_Window` a `deque` of `(datetime, similarity)` pairs.
  4. `add` appends, then prunes.
  5. `prune` pops from the left while the oldest hit is older than `now - window`.
  6. Check: add three hits 1 second apart with a 10-second window, and `add` returns 3.

---
### Step 17: `AttendanceTracker` (K-of-T confirmation)
- **Full File Path:** `marsad/ML/mrsad_ml/matching/confirmation.py`
- **Category:** ML
- **Dependencies:** Steps 5, 8, 9, 16.
- **Simple Explanation:** A single good camera frame is one guess. A student is marked present
  only after **K accepts inside a T-second window** (default 3 within 10 seconds), which turns
  "the model was confident once" into "this person was actually sitting there".
  - A **review** sighting never counts towards K; it becomes a suggestion for the instructor.
  - One tracker lives in the API process for each running attendance session.
- **Input / Output:**
  - **Inputs:**
    - **Constructor:** `AttendanceTracker(thresholds, *, confirm_k=3, window_seconds=10.0,
      already_present=set())`.
    - **Methods:**
      - `observe(candidates, now=)`;
      - `observe_decision(decision, now=)`;
      - `confirmations(student_id, now=)`;
      - `mark_externally(student_id)`;
      - `unmark_externally(student_id)`.
  - **Outputs:**
    - `observe*` returns a `Sighting`.
    - `marked` returns a `frozenset` of student ids.
    - When a student reaches K, the `Sighting` carries `confidence` = the best similarity in the
      window. That value is what gets stored on the attendance row.
- **Implementation Goal & Logic Flow:**
  1. Validate in `__init__`: `confirm_k >= 1` and `window_seconds > 0`. Keep `_windows`
     (`student → _Window`) and `_marked` (seeded from `already_present`).
  2. `observe` calls `decide` (Step 9) and passes the result to `_from_decision`.
     `observe_decision` skips the decide, for callers that already decided (the live path
     applies the twin rule in between).
  3. In `_from_decision`:
     - a reject, or no student → `ignored`;
     - a student who is already marked → `already_present`. Seeing them again means nothing new.
     - a review → `suggested`. It never counts.
     - an accept → `window.add(...)`. While the count is below K → `counting`.
     - at K: add the student to `_marked`, take `confidence = window.best`, delete their window,
       and return `marked`.
  4. `mark_externally` records that a human marked the student (add to `_marked`, drop their
     window). `unmark_externally` removes the mark, so the camera may count them again from
     zero.
  5. Nothing is persisted. A restart loses partial counts, which is harmless because the
     students are still in the room.
  6. Check (the unit tests are in `tests/test_attendance_logic.py`):
     - 3 accepts at t = 0, 1, 2 s → `marked` on the third;
     - accepts at 0, 11, 22 s → never marked (the window expires);
     - a review never marks.

---
### Step 18: Quality types and helpers (`FaceQuality`, `QualityVerdict`, reason codes, `ADVICE`, `_grey`, `_laplacian_variance`)
- **Full File Path:** `marsad/ML/mrsad_ml/quality/checks.py` (package docstring in `quality/__init__.py`)
- **Category:** Computer Vision / Feature Engineering
- **Dependencies:** Step 5 (`QualityConfig`, which the verdict in a later step reads).
- **Simple Explanation:** Enrollment stores a student's vectors for a whole semester. A blurred or
  dark photo drifts towards an "average face" that sits close to everybody. The optional quality
  gate measures cheap image features from the crop MTCNN already made, and refuses poor photos
  with advice a director can act on. This step defines the measurement record, the reason codes
  and two pixel helpers.
- **Input / Output:**
  - **Inputs:** `crop: Tensor` of shape (3, H, W), values 0–255.
  - **Outputs:**
    - `FaceQuality(sharpness, brightness, contrast, face_size, yaw, roll, probability)`.
    - `QualityVerdict(quality, reasons)`, whose `.ok` is true when there are no reasons.
    - Eight reason constants: `TOO_SMALL`, `TOO_BLURRY`, `TOO_DARK`, `TOO_BRIGHT`,
      `LOW_CONTRAST`, `TURNED_AWAY`, `TILTED`, `UNSURE_FACE`.
    - `ADVICE`, a dict from reason to a plain-English instruction.
    - `_grey(crop)` returns a 2-D numpy grey image (0.299 R + 0.587 G + 0.114 B).
    - `_laplacian_variance(grey)` returns a float sharpness score.
- **Implementation Goal & Logic Flow:**
  1. Import torch only under `TYPE_CHECKING`, so the API process can import `ADVICE` without
     torch. Read the crop with `.detach().cpu().numpy()`.
  2. `_grey`: convert to float64 and apply the standard luminance weights.
  3. `_laplacian_variance`: build the 4-neighbour Laplacian with array slicing
     (up + down + left + right − 4 × centre) and return its variance. A low variance means few
     sharp edges, which means the photo is blurred.
  4. Check: a uniform grey crop gives sharpness 0, and a checkerboard gives a large value.

---
### Step 19: `measure` (face quality measurement)
- **Full File Path:** `marsad/ML/mrsad_ml/quality/checks.py`
- **Category:** Computer Vision / Feature Engineering
- **Dependencies:** Step 18.
- **Simple Explanation:** Turns one detected face into seven numbers that describe how usable it
  is:
  - how sharp, how bright and how contrasty the crop is;
  - how large the face is in the original photo;
  - how far the head is turned (yaw) or tilted (roll), worked out from the eye and nose
    landmarks;
  - how sure the detector was.
- **Input / Output:**
  - **Inputs:**
    - `crop: Tensor` (3, 160, 160);
    - `box: (x1, y1, x2, y2)`;
    - `landmarks`: up to five (x, y) points, or `None`;
    - `probability: float`.
  - **Outputs:** `FaceQuality`.
- **Implementation Goal & Logic Flow:**
  1. `grey = _grey(crop)`.
  2. If at least three landmarks exist, take the left eye, right eye and nose:
     - `eye_distance = hypot(right - left)`, or 1 to avoid dividing by zero;
     - `yaw = |nose_x - eye_midpoint_x| / eye_distance`;
     - `roll = degrees(atan2(ry - ly, rx - lx))`.
     
     Otherwise both are 0.
  3. `face_size = min(box width, box height)`.
  4. Return `FaceQuality(sharpness=_laplacian_variance(grey), brightness=grey.mean(),
     contrast=grey.std(), face_size, yaw, roll, probability)`.
  5. Check: a face with level eyes gives roll ≈ 0, and a nose straight between the eyes gives
     yaw ≈ 0 (`tests/test_ml_options.py::test_quality_reads_yaw_and_roll_from_the_landmarks`).

---
### Step 20: `judge` (quality verdict)
- **Full File Path:** `marsad/ML/mrsad_ml/quality/checks.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 5, 18.
- **Simple Explanation:** Compares the measurements against the calibrated bounds in
  `QualityConfig`, and lists every reason the photo fails, in a fixed order.
- **Input / Output:**
  - **Inputs:** `quality: FaceQuality`, `config: QualityConfig`.
  - **Outputs:** `QualityVerdict`, whose `reasons` tuple is empty when the photo passes.
- **Implementation Goal & Logic Flow:**
  1. Start with an empty list. Append a reason for each failed check, in this order:
     1. face size below the minimum → `TOO_SMALL`;
     2. sharpness below the minimum → `TOO_BLURRY`;
     3. brightness below the minimum → `TOO_DARK`;
     4. brightness above the maximum → `TOO_BRIGHT`;
     5. contrast below the minimum → `LOW_CONTRAST`;
     6. yaw above the maximum → `TURNED_AWAY`;
     7. `|roll|` above the maximum → `TILTED`;
     8. probability below the minimum → `UNSURE_FACE`.
  2. Return `QualityVerdict(quality, tuple(reasons))`.
  3. The gate is used only when the backend's `ENROLL_QUALITY_GATE` is on (Step 49).
  4. Check: a dark measurement fails with `too_dark`, and an ordinary one passes.
     - Order of reasons: `tests/test_ml_options.py::test_the_gate_gives_every_reason_that_applies_in_order`.
     - Through the worker: `tests/test_quality_gate.py`.

---

# Part C — Proctoring logic (seats, tracking, persistence)
Proctoring uses shared room cameras: one camera sees a whole row of students. This part ties
each detected body to the student sitting there, decides what is wrong in each seat, and
decides when a problem has lasted long enough to report. All of it is plain logic with no model
and no clock of its own. Every function takes "now" as an argument.

---
### Step 21: `Observation` and `observations_for_seat`
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/rules.py`
- **Category:** Computer Vision / AI
- **Dependencies:** Step 2.
- **Simple Explanation:** For one seat in one frame, this turns what was found into the
  conditions that apply:
  - a person is there but no face is visible;
  - two or more people are there;
  - a phone is there.
  
  An **empty seat produces nothing**. A student who left the frame is not "hiding their face",
  and flagging empty chairs would bury the real events.
- **Input / Output:**
  - **Inputs:** keyword-only `student_id`, `people_in_seat: int`, `face_visible: bool`,
    `phone_confidence: float | None`, `person_confidence: float`.
  - **Outputs:** `list[Observation]`, where `Observation(student_id, event_type, confidence,
    camera_box=None)`. `camera_box` is set only for a phone that belongs to no seat (Step 26).
- **Implementation Goal & Logic Flow:**
  1. If `people_in_seat == 0`, return `[]`.
  2. If the face is not visible, append `FACE_NOT_VISIBLE` with the person confidence.
  3. If `people_in_seat > 1`, append `MULTIPLE_PERSONS` with the person confidence.
  4. If `phone_confidence` is not None, append `PHONE_DETECTED` with the phone confidence.
  5. Check: one person with a face → `[]`; one person without a face → one
     `face_not_visible`; zero people → `[]`.

---
### Step 22: `TrackedPerson` and `PersonTracker`
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/tracker.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 3 (`iou`), 5 (`TrackerConfig`).
- **Simple Explanation:** A simple frame-to-frame tracker. It follows each person box over time,
  so "two people in a seat" means two bodies, not one body detected twice. Students sit still, so
  matching by overlap (IoU) is enough.
- **Input / Output:**
  - **Inputs:**
    - `PersonTracker(iou_threshold=0.3, max_misses=5)`;
    - `update(boxes: list[Box], now: datetime)`.
  - **Outputs:**
    - `update` returns the tracks seen in this frame, in the same order as `boxes`.
    - Each `TrackedPerson` has `track_id`, `box`, `last_seen`, `misses` and `hits`.
    - `tracks` returns every live track.
- **Implementation Goal & Logic Flow:**
  1. Keep `_tracks: dict[int, TrackedPerson]` and a counter `_next_id`.
  2. In `update`, start with `unmatched = set(all track ids)`. For each new box:
     1. find the unmatched track with the highest IoU at or above the threshold;
     2. if there is none, create a new track with the next id;
     3. otherwise update that track's box and `last_seen`, set `misses = 0`, add 1 to `hits`,
        and remove it from `unmatched`.
  3. Add 1 to `misses` on every track that stayed unmatched, and delete any track past
     `max_misses`.
  4. Return the list of tracks seen.
  5. Check: the same box two frames running keeps one `track_id` with `hits == 2`.

---
### Step 23: `confirmed_people`
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/tracker.py`
- **Category:** Computer Vision
- **Dependencies:** Step 22.
- **Simple Explanation:** An optional filter, off by default (`min_hits=1`). It keeps only the
  people whose track has been seen in at least `min_hits` frames, so a one-frame false detection
  never counts as a second person.
- **Input / Output:**
  - **Inputs:**
    - `people: Sequence[(Box, confidence)]`;
    - `tracks`: what `PersonTracker.update` returned for the same boxes, in the same order;
    - `min_hits: int`.
  - **Outputs:** The filtered `people` list.
- **Implementation Goal & Logic Flow:**
  1. Zip `people` with `tracks` (`strict=True`).
  2. Keep each person whose `track.hits >= min_hits`.
  3. Check (`tests/test_ml_options.py`): a track seen once is dropped at `min_hits=2`.

---
### Step 24: `SeatZone`
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/seats.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 3, 5 (`SeatConfig`).
- **Simple Explanation:** Where one student sits, in one camera's picture. It is created when the
  student is recognised inside a person box. Later boxes nudge it gently instead of making it
  jump.
- **Input / Output:**
  - **Inputs:** `SeatZone(student_id, camera_id, box, first_seen, last_confirmed, confirmations=1)`.
  - **Outputs:**
    - `smooth_towards(box, weight)` moves each corner a fraction of the way towards the new box.
    - `contains_point((x, y)) -> bool`.
- **Implementation Goal & Logic Flow:**
  1. Write a mutable `@dataclass`.
  2. `smooth_towards` sets each coordinate to `current + (observed - current) * weight`. The
     default weight is 0.25, because a seat does not wander.
  3. `contains_point` checks that `x1 <= x <= x2` and `y1 <= y <= y2`.
  4. Check: smoothing (0,0,10,10) towards (10,10,20,20) at weight 0.5 gives (5,5,15,15).

---
### Step 25: `SeatMap`
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/seats.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 3, 24.
- **Simple Explanation:** All the seat zones one camera knows about, plus the questions asked of
  them:
  - which seat does this box belong to?
  - which seats does this phone touch?
  - who is in this seat?
  
  Zones are per camera. Two cameras looking at the same room each keep their own zone for a
  student, and that is correct.
- **Input / Output:**
  - **Inputs:** `SeatMap(camera_id, overlap_threshold=0.35, smoothing=0.25)`.
  - **Outputs:**
    - `anchor(student_id, box, now) -> SeatZone`
    - `zone_for(box) -> SeatZone | None`
    - `zones_touching(box) -> list[SeatZone]`
    - `people_in(zone, person_boxes) -> list[Box]`
    - `stale(now, after) -> list[SeatZone]`
- **Implementation Goal & Logic Flow:**
  1. Keep `zones: dict[student_id, SeatZone]`.
  2. `anchor`:
     - if the student has no zone, create one;
     - if the new box hardly overlaps the old zone (containment below the threshold), the
       student moved seats: replace the box;
     - otherwise smooth towards the new box.
     
     In both of the last two cases, update `last_confirmed` and add 1 to `confirmations`.
  3. `zone_for`: the zone with the best containment at or above the threshold, or None.
  4. `zones_touching`: every zone at or above the threshold. A phone between two people belongs
     to both until a human decides.
  5. `people_in`: the person boxes whose containment in the zone is at or above the threshold.
  6. `stale`: the zones not re-confirmed for longer than `after`. They are reported, never
     deleted, because a student briefly out of frame has not left.
  7. Check: anchoring the same student twice with overlapping boxes keeps one zone with
     `confirmations == 2`.

---
### Step 26: `seat_observations` (the per-seat checks)
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/checks.py`
- **Category:** Computer Vision / AI
- **Dependencies:** Steps 2, 3, 5, 21, 25.
- **Simple Explanation:** Applies the three spec checks to every seat in one frame. It also
  reports a phone that sits in **no** seat (with no student attached), because an invigilator
  wants to know about it. The API and the evaluation harness both call this exact function, so
  what is measured offline is what an exam runs.
- **Input / Output:**
  - **Inputs:**
    - `seats: SeatMap`;
    - keyword arguments `faces: Sequence[Box]`, `people: Sequence[(Box, conf)]` and
      `phones: Sequence[(Box, conf)]`;
    - `face_in_person=0.5` and `exclusive=False`.
  - **Outputs:** `list[Observation]`.
- **Implementation Goal & Logic Flow:**
  1. If `exclusive` is on (an option, off by default), give each person box to the one seat it
     overlaps most (`zone_for`). This stops a student who leans towards a neighbour from
     counting as a second person in the neighbour's seat.
  2. For each zone:
     1. find the people in the seat (from the exclusive assignment, or `people_in`);
     2. `face_visible` = some face lies more than `face_in_person` inside one of those people;
     3. `phone_here` = the highest confidence among the phones overlapping the zone;
     4. `person_confidence` = the highest confidence among the people in the seat (0.5 if
        unknown);
     5. extend the result with `observations_for_seat(...)`.
  3. For each phone that touches no zone, append `Observation(None, PHONE_DETECTED, conf, box)`.
  4. Check (`tests/test_ml_package.py`): a seated person with no face inside →
     `face_not_visible`; two people → `multiple_persons`; a phone in no seat → reported with
     `student_id=None`.

---
### Step 27: `seat_keys`
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/checks.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 2, 25.
- **Simple Explanation:** Lists every (student, condition) pair that `seat_observations` checked
  in a frame. The watcher's optional `clear_after` setting needs this to tell "checked and found
  clear" apart from "not looked at".
- **Input / Output:**
  - **Inputs:** `seats: SeatMap`.
  - **Outputs:** `set[(student_id | None, EventType)]`: every zone × every type, plus
    `(None, PHONE_DETECTED)`.
- **Implementation Goal & Logic Flow:**
  1. Build the cross product of the zone ids with `ALL_TYPES`.
  2. Add `(None, PHONE_DETECTED)`.
  3. Check: 2 zones → 7 keys.

---
### Step 28: `seat_box_for_face`
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/checks.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 3, 5.
- **Simple Explanation:** When a face is recognised, finds the person box (the body) that the face
  belongs to. That body box becomes the student's seat zone.
- **Input / Output:**
  - **Inputs:** `face: Box`, `people: Sequence[(Box, conf)]`, `face_in_person=0.5`.
  - **Outputs:** The person `Box` that holds most of the face, or `None`.
- **Implementation Goal & Logic Flow:**
  1. Keep the person boxes where `containment(face, box) > face_in_person`.
  2. Return the one with the highest containment, or `None` if none qualify. A valid recognition
     with no body yet is fine; it just anchors no seat.
  3. Check: a face inside two overlapping bodies goes to the body that holds more of it.

---
### Step 29: Watcher result types (`_Condition`, `EventOpened`, `EventClosed`, `FrameOutcome`)
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/watcher.py`
- **Category:** AI
- **Dependencies:** Step 2.
- **Simple Explanation:** These are the records the watcher (Step 30) uses and returns:
  - `_Condition` is one (seat, type) pair being watched. It remembers when it started, when it
    was last seen, its best confidence, and whether an event is already open.
  - `EventOpened` and `EventClosed` are what the caller turns into database rows.
  - `FrameOutcome` bundles one frame's results.
- **Input / Output:**
  - **Inputs:**
    - `EventOpened(student_id, event_type, confidence, started_at, held_seconds)`;
    - `EventClosed(student_id, event_type, ended_at)`;
    - `FrameOutcome(opened=[], closed=[], pending=0)`.
  - **Outputs:** Dataclasses.
- **Implementation Goal & Logic Flow:**
  1. `_Condition` is a mutable dataclass with `started_at`, `last_seen`, `best_confidence`,
     `opened=False` and `frames=1`.
  2. The three result types are frozen dataclasses. `FrameOutcome` uses
     `field(default_factory=list)` for its lists.

---
### Step 30: `ProctoringWatcher` (persistence, gap tolerance, cooldown)
- **Full File Path:** `marsad/ML/mrsad_ml/proctoring/watcher.py`
- **Category:** AI
- **Dependencies:** Steps 2, 5 (`Durations`, `WatcherConfig`), 21, 29.
- **Simple Explanation:** The spec says a condition must **last several seconds** before it
  counts, and "a single bad frame never triggers anything". The watcher enforces that.
  - It opens an event once a condition has held for its duration: 25 s for a hidden face
    (students look down to write), 6 s for two people, 3 s for a phone.
  - It keeps the event open while the condition continues, and closes it once the condition has
    stopped.
  - After an event closes, the same student and type stay quiet for a cooldown, so one fidgety
    student does not produce forty events.
  
  All durations are in **seconds, not frames**, because the CPU delivers anywhere from 2 to 7
  frames a second.
- **Input / Output:**
  - **Inputs:**
    - `ProctoringWatcher(durations=None, *, gap_tolerance=5.0, clear_after=None)`;
    - `observe(observations, *, now, evaluated=None)`;
    - `close_all(now=)`;
    - `is_open(student_id, event_type)`.
  - **Outputs:**
    - `observe` returns a `FrameOutcome`;
    - `close_all` returns `list[EventClosed]`;
    - `is_open` returns a bool.
- **Implementation Goal & Logic Flow:**
  1. Keep three dicts keyed by `(student_id, event_type)`:
     - `_watching` (the conditions);
     - `_quiet_until` (cooldowns);
     - `_clear_since` (for `clear_after`).
  2. In `observe`, for each observation:
     1. clear `_clear_since[key]`;
     2. skip it if the key is still cooling down;
     3. if the key is new, or the last sighting is older than `gap_tolerance`, start a fresh
        `_Condition` and continue;
     4. otherwise update `last_seen`, `frames` and `best_confidence`;
     5. if the condition has held at least `durations.for_type(type)` seconds and is not yet
        open, mark it opened and append an `EventOpened` with `confidence = best_confidence`
        and `started_at` = when the condition began.
  3. Then, for every watched key not seen in this frame: if it has been quiet longer than
     `gap_tolerance`, or `_cleared(...)` says it was checked and clear for `clear_after`
     seconds:
     1. if it was opened, append an `EventClosed` (with `ended_at = last_seen`) and set the
        cooldown;
     2. delete the key.
  4. Return `FrameOutcome(opened, closed, pending = count of watched but not-yet-opened
     conditions)`.
  5. `close_all` is called when the exam ends. It returns an `EventClosed` for every open
     condition and clears all state.
  6. The watcher never decides that anybody cheated. It decides that something is worth a human
     looking at.
  7. Check (`tests/test_proctoring_logic.py`):
     - a phone seen every second for 3 s → opened at 3 s;
     - a 6 s gap → the condition restarts;
     - after it closes, nothing re-opens within the 60 s cooldown.

---

# Part D — The models (computer vision)
These steps wrap real neural networks. They need `torch`, `torchvision`, `facenet-pytorch`,
`Pillow`, `numpy` and, for YOLO, `ultralytics`. The backend installs them from
`requirements-ml.txt` and `requirements-nodeps.txt`, because facenet-pytorch's own pins cannot
install on Python 3.13. Inference only; nothing here trains.

---
### Step 31: Five-point face alignment (`similarity_transform`, `align`, `alignment_tag`, `TEMPLATE`, `MTCNN_TEMPLATE`, `TEMPLATES`)
- **Full File Path:** `marsad/ML/mrsad_ml/alignment/similarity.py` (package docstring in `alignment/__init__.py`)
- **Category:** Computer Vision
- **Dependencies:** Step 5 (`IMAGE_SIZE`).
- **Simple Explanation:** An optional way to prepare a face before embedding. It rotates, scales
  and shifts the image so the eyes, nose and mouth corners land on fixed template points. The
  platform's default crop (Step 33) does not do this; this module exists so the evaluation can
  measure whether it helps (`docs/ML_PIPELINE.md`). Using it changes every vector, so a pipeline
  that uses it gets its own `model_version` (Step 4).
- **Input / Output:**
  - **Inputs:**
    - `similarity_transform(source, target)`: two (5, 2) numpy arrays of points;
    - `align(image: PIL.Image, landmarks: 5 (x, y) points, template=TEMPLATE)`;
    - `alignment_tag(template_name)`.
  - **Outputs:**
    - `similarity_transform` returns a 2×3 affine matrix;
    - `align` returns a `Tensor` (3, 160, 160), float, values 0–255;
    - `alignment_tag` returns a string such as `"five-point-v1:mtcnn"`.
- **Implementation Goal & Logic Flow:**
  1. Write the templates:
     - `TEMPLATE_112` is the standard ArcFace 112×112 layout;
     - `TEMPLATE` is that layout scaled into 160×160 with a 10-pixel border;
     - `MTCNN_TEMPLATE` is the average MTCNN landmark position in the platform crop, produced by
       `evaluation/derive_alignment_template.py` (Step 160).
  2. `similarity_transform` (the Umeyama least-squares method, no reflection):
     1. centre both point sets on their means;
     2. covariance = `tᵀ s / n`, then take its SVD;
     3. flip the last sign if the determinant is negative, so there is no mirror image;
     4. rotation = `U·D·Vᵀ`, scale = `Σ(singular·D) / variance(s)`, and
        translation = `mean_t − scale·R·mean_s`;
     5. return `[scale·R | t]`.
  3. `align`:
     1. compute the forward matrix and invert it (PIL wants output → input);
     2. call `image.transform((160,160), AFFINE, inverse, BILINEAR)`;
     3. convert to a float tensor and permute it to channels-first.
  4. Check (`tests/test_ml_options.py::test_alignment_puts_each_landmark_on_its_template_point`):
     the aligned landmarks land on the template.

---
### Step 32: `DetectedFace`, `_is_large_enough`, `stack`
- **Full File Path:** `marsad/ML/mrsad_ml/detection/faces.py`
- **Category:** Computer Vision
- **Dependencies:** Step 5.
- **Simple Explanation:** `DetectedFace` is one face that the detector found:
  - where it is;
  - how sure the detector is;
  - the 160×160 crop that the embedder will read;
  - its five landmarks.
  
  `stack` batches several crops, so a whole frame is embedded in one pass.
- **Input / Output:**
  - **Inputs:** `DetectedFace(box, probability, crop: Tensor(3,160,160), landmarks=None)`.
  - **Outputs:**
    - `.width` and `.height` properties;
    - `_is_large_enough(box, minimum) -> bool`;
    - `stack(faces) -> Tensor (N, 3, 160, 160)`.
- **Implementation Goal & Logic Flow:**
  1. Write `DetectedFace` as a frozen dataclass, with `Landmarks = tuple[tuple[float, float], ...]`.
  2. `_is_large_enough`: both sides must be at least `minimum`.
  3. `stack`: `torch.stack([face.crop for face in faces])`.

---
### Step 33: `MtcnnFaceDetector`
- **Full File Path:** `marsad/ML/mrsad_ml/detection/faces.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 5, 32. Uses the `facenet_pytorch.MTCNN` library.
- **Simple Explanation:** Finds every face in an image with MTCNN, a pretrained face detector
  whose weights ship inside facenet-pytorch, so no download is needed. It keeps faces that are
  confident (probability ≥ 0.95) and large enough (≥ 40 px), and cuts out each one as a 160×160
  crop with a 20-pixel margin.
  - The crops stay in **raw 0–255 values** (`post_process=False`). The embedder does the
    normalisation itself, so only one normalisation convention exists in the codebase.
- **Input / Output:**
  - **Inputs:**
    - `MtcnnFaceDetector(margin=20, min_face_size=40, min_probability=0.95)`, or
      `from_config(FaceDetectorConfig)`;
    - `detect(image: PIL.Image)`;
    - `crop(image, box)`.
  - **Outputs:**
    - `detect` returns `list[DetectedFace]`, most confident first;
    - `crop` returns the crop `detect` would make for that box.
- **Implementation Goal & Logic Flow:**
  1. In `__init__`, build `MTCNN(image_size=160, margin, min_face_size, keep_all=True,
     post_process=False, select_largest=False, device=cpu)`.
  2. In `detect`:
     1. convert to RGB;
     2. `boxes, probabilities, points = mtcnn.detect(rgb, landmarks=True)`; if `boxes` is None,
        return `[]`;
     3. keep the indices with probability ≥ the minimum and a large enough box;
     4. `crops = mtcnn.extract(rgb, boxes[keep], save_path=None)`, and add a batch dimension if
        a single face came back without one;
     5. build a `DetectedFace` per face (box as floats, landmarks as tuples) and sort by
        probability, highest first.
  3. `crop`: `mtcnn.extract` on one box (as float64, so the result is bit-identical to `detect`).
  4. Check by hand, since no unit test covers MTCNN directly: a photo of one person gives one
     face whose crop has shape (3, 160, 160), and a photo with no face gives `[]`. The
     enrollment and attendance API tests reach it through the inference pool.

---
### Step 34: `Detection`, `SceneDetections`, `_shorter_side`
- **Full File Path:** `marsad/ML/mrsad_ml/detection/objects.py`
- **Category:** Computer Vision
- **Dependencies:** Step 3 (`Box`).
- **Simple Explanation:** The results of object detection on one frame: the people and the
  phones, each with a box and a confidence. Everything else the model sees is thrown away before
  it leaves the detector.
- **Input / Output:**
  - **Inputs:**
    - `Detection(box, confidence, label)`;
    - `SceneDetections(people: tuple, phones: tuple)`.
  - **Outputs:**
    - `.total`;
    - `without_small(min_person_size=, min_phone_size=)` returns a filtered copy;
    - `_shorter_side(box)` returns the smaller of width and height.
- **Implementation Goal & Logic Flow:**
  1. Write frozen dataclasses.
  2. `without_small` keeps each detection whose shorter side is at least the minimum for its
     kind.
  3. Check (`tests/test_ml_options.py::test_small_boxes_are_dropped_only_when_a_minimum_is_set`).

---
### Step 35: `YoloObjectDetector`
- **Full File Path:** `marsad/ML/mrsad_ml/detection/objects.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 1, 3, 5, 34. Uses the Ultralytics library.
- **Simple Explanation:** Runs the stock, pretrained YOLO11n model on a frame and returns only the
  two COCO classes that matter:
  - person (class 0);
  - cell phone (class 67).
  
  Phones get a lower confidence bar (0.25 against 0.35 for people), because they are small and
  often half hidden. Nothing is fine-tuned.
  
  Licence note: Ultralytics is AGPL-3.0, acceptable for this academic project (decision D-ML-4).
- **Input / Output:**
  - **Inputs:**
    - `YoloObjectDetector(weights="yolo11n.pt", *, person_confidence, phone_confidence,
      image_size=640, min_person_size=0, min_phone_size=0)`, or `from_config`;
    - `detect(image)`.
  - **Outputs:**
    - `detect` returns `SceneDetections`;
    - the constructor raises `ModelUnavailableError` when Ultralytics is missing, when an
      explicit weights path does not exist, or when loading fails.
- **Implementation Goal & Logic Flow:**
  1. Import `ultralytics.YOLO` inside `__init__`; an `ImportError` becomes
     `ModelUnavailableError`.
  2. If the weights look like an explicit `.pt` path that does not exist, raise. A bare name
     like `yolo11n.pt` is downloaded by Ultralytics on first use.
  3. Load with `YOLO(str(weights))` and wrap any failure in `ModelUnavailableError`.
  4. In `detect`:
     1. convert the image to an RGB numpy array;
     2. call `model.predict(frame, imgsz=, conf=min(both thresholds), classes=[0, 67],
        verbose=False)`. `verbose=False` stops it printing a line per frame.
     3. for each box, read `cls`, `conf` and `xyxy`, and keep people ≥ the person threshold and
        phones ≥ the phone threshold;
     4. apply `without_small` if a minimum size is set.
  5. Check by hand: a frame with one person returns at least one person and no phones. The
     measured cost per frame is in `docs/proctoring_throughput.json` (Step 160).

---
### Step 36: Checkpoint helpers (`EmbedderInfo`, `file_sha256`, `_strip_classifier`, `_unwrap`, `_prepare`, `vggface2_cache_path`)
- **Full File Path:** `marsad/ML/mrsad_ml/embedding/facenet.py`
- **Category:** ML
- **Dependencies:** Steps 1, 5.
- **Simple Explanation:** These helpers load face-model weights safely and name them:
  - **`EmbedderInfo`** records which model produced the vectors. Its `model_version` is the
    SHA-256 of the weights file, so it identifies the weights themselves, not a name somebody
    typed.
  - **`_unwrap`** accepts either a bare `state_dict` or a training checkpoint that contains one.
  - **`_strip_classifier`** removes the `logits.*` keys left over from VGGFace2 training. These
    are the **only** keys that may be dropped.
  - **`_prepare`** switches the model to evaluation mode and freezes it.
  - **`vggface2_cache_path`** finds where facenet-pytorch cached the stock weights.
- **Input / Output:**
  - **Inputs:** a `Path`, the loaded object, or a model.
  - **Outputs:**
    - `file_sha256(path) -> str` (64 hex characters);
    - `_strip_classifier(state) -> (state, dropped_count)`;
    - `_unwrap(loaded, path) -> dict[str, Tensor]`, which raises `ModelUnavailableError` when
      the object is not a state dict;
    - `_prepare(model) -> model`;
    - `vggface2_cache_path() -> Path | None`.
- **Implementation Goal & Logic Flow:**
  1. `file_sha256`: read the file in 1 MB chunks into `hashlib.sha256`.
  2. `_unwrap`:
     1. it must be a dict;
     2. return the first inner dict under `backbone_state_dict`, `state_dict` or
        `model_state_dict`;
     3. otherwise every value must be a tensor, or raise.
  3. `_strip_classifier`: keep the keys that do not start with `"logits."`, and count how many
     were removed.
  4. `_prepare`: `model.eval()`, then `requires_grad_(False)` on every parameter.
  5. `vggface2_cache_path`: check both places torch has kept `20180402-114759-vggface2.pt` over
     the years, and return the first that exists.

---
### Step 37: `FaceEmbedder`
- **Full File Path:** `marsad/ML/mrsad_ml/embedding/facenet.py`
- **Category:** ML
- **Dependencies:** Steps 1, 5, 36. Uses `facenet_pytorch.InceptionResnetV1`.
- **Simple Explanation:** Turns 160×160 face crops into 512-number vectors of length 1. Two photos
  of the same person give vectors pointing in nearly the same direction. Because every vector has
  length 1, a dot product **is** the cosine similarity, and every threshold in the platform is
  about that number. There are two ways to load the weights:
  - **stock VGGFace2** (the default, decision D-ML-7);
  - **the team's fine-tuned checkpoint**. It is loaded **strictly**: any key mismatch is fatal,
    because a model that loads "mostly" produces vectors that look fine and mean nothing.
- **Input / Output:**
  - **Inputs:**
    - `FaceEmbedder.stock_vggface2(torch_threads=None)`, or
      `FaceEmbedder.from_checkpoint(path, torch_threads=None)`;
    - `embed(crops: Tensor (N,3,160,160), values 0–255)`.
  - **Outputs:**
    - `embed` returns a `Tensor` (N, 512), each row L2-normalised;
    - `.info` is an `EmbedderInfo`;
    - loading failures raise `ModelUnavailableError`.
- **Implementation Goal & Logic Flow:**
  1. `from_checkpoint`:
     1. set the torch thread count if given;
     2. if the file is missing, raise with a message naming `FACE_CHECKPOINT_PATH`;
     3. load with `torch.load(path, map_location="cpu", weights_only=True)`, then `_unwrap` and
        `_strip_classifier`;
     4. build `InceptionResnetV1(pretrained=None, classify=False)` and call
        `load_state_dict(state, strict=True)`. Wrap a `RuntimeError` in
        `ModelUnavailableError`.
     5. return `cls(_prepare(model), EmbedderInfo("finetuned", file_sha256(path), dropped_keys=n))`.
  2. `stock_vggface2`:
     1. build `InceptionResnetV1(pretrained="vggface2", classify=False)`, which downloads once
        into torch's cache;
     2. find the cached file with `vggface2_cache_path()`;
     3. if it cannot be found, **refuse**. A placeholder version would let vectors from
        different models be compared.
     4. hash the file to get the `model_version`.
  3. `embed`, decorated `@torch.inference_mode()`:
     1. check the input shape is (N, 3, 160, 160), or raise `ValueError`;
     2. normalise with `(x/255 − 0.5)/0.5`, exactly as in training. Do not use facenet's own
        `/128` standardisation.
     3. run the model;
     4. return `F.normalize(output, p=2, dim=1)`.
  4. Check (`tests/test_ml_models.py`, skipped when the weights are absent):
     - embeddings are 512-d unit vectors;
     - the same input always gives the same vector;
     - a checkpoint for a different architecture, or with one extra key, is fatal;
     - the normalisation matches training.

---
### Step 38: `FlipAveragingEmbedder`
- **Full File Path:** `marsad/ML/mrsad_ml/embedding/tta.py`
- **Category:** ML
- **Dependencies:** Steps 4, 6 (`Embedder`), 37.
- **Simple Explanation:** An optional wrapper around any embedder, measured in experiment R-TTA
  and not used by default. It embeds each face and its mirror image and averages the two vectors.
  A face and its mirror are the same person, so the average cancels some of the effect of pose
  and lighting. It changes every vector, so it reports its own `model_version`.
- **Input / Output:**
  - **Inputs:** `FlipAveragingEmbedder(base)`, then `embed(crops)`.
  - **Outputs:** `(N, 512)` unit vectors. `.info` is the base info with
    `model_version = derived_version(base, "flip-tta-v1")`.
- **Implementation Goal & Logic Flow:**
  1. In `__init__`, keep `base` and build the new info with `dataclasses.replace`.
  2. In `embed`:
     1. concatenate the crops with `torch.flip(crops, dims=[3])` (a horizontal mirror) into one
        batch, so there is one forward pass;
     2. split the output in half, add the halves, and L2-normalise the sum.
  3. Check: the result is unit length, and the version differs from the base version.

---

# Part E — Pipelines, the loader, and the public surface

---
### Step 39: `EmbeddedFace` and `RecognitionPipeline`
- **Full File Path:** `marsad/ML/mrsad_ml/pipelines/recognition.py`
- **Category:** Computer Vision / ML
- **Dependencies:** Steps 6, 19 (`measure`), 32 (`stack`). It takes any `FaceDetector` and
  `Embedder` (Steps 33, 37).
- **Simple Explanation:** "Image in, every face's box, confidence and vector out." It only joins
  the detector and the embedder, and has no logic of its own. It can also:
  - **detect only** (`embed=False`): proctoring's checks need to know a face is *there*, not
    whose it is, and embedding is the expensive half;
  - **attach quality measurements** (`quality=True`), for the enrollment gate.
  
  Images are never written anywhere.
- **Input / Output:**
  - **Inputs:** `RecognitionPipeline(detector, embedder)`, then `faces(image, *, embed=True,
    quality=False)`.
  - **Outputs:**
    - `list[EmbeddedFace(box, probability, embedding: tuple[float,...] or (), landmarks,
      quality)]`, most confident first;
    - `.info` is the embedder's `EmbedderInfo`.
- **Implementation Goal & Logic Flow:**
  1. Call `found = detector.detect(image)`, and return `[]` if it is empty.
  2. If `quality` is on, call `measure(...)` for each face; otherwise use None.
  3. If `embed` is off, return the faces with an empty embedding.
  4. Otherwise call `vectors = embedder.embed(stack(found))`, one batch for the whole frame, and
     zip the vectors back onto the faces as tuples of floats.
  5. Check (`tests/test_ml_package.py`): the pipeline detects then embeds in one batch;
     detection-only never calls the embedder; no face means no embed call.

---
### Step 40: `Scene` and `ProctoringPipeline`
- **Full File Path:** `marsad/ML/mrsad_ml/pipelines/proctoring.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 34, 39.
- **Simple Explanation:** One exam frame in; its faces, people and phones out. The frame is
  decoded once and given to both the face pipeline and YOLO.
  - During **pre-attendance** (students arriving), the faces are embedded, so we learn who
    arrived.
  - During **monitoring**, faces are only detected.
- **Input / Output:**
  - **Inputs:** `ProctoringPipeline(recognition, objects)`, then `scene(image, *, embed_faces)`.
  - **Outputs:** `Scene(faces: tuple[EmbeddedFace], people: tuple[Detection], phones:
    tuple[Detection])`.
- **Implementation Goal & Logic Flow:**
  1. `faces = recognition.faces(image, embed=embed_faces)`.
  2. `found = objects.detect(image)`.
  3. Return `Scene(tuple(faces), found.people, found.phones)`.
  4. Check (`tests/test_ml_package.py::test_the_proctoring_pipeline_returns_faces_people_and_phones_together`).

---
### Step 41: `ModelLoader`
- **Full File Path:** `marsad/ML/mrsad_ml/loader.py`
- **Category:** ML
- **Dependencies:** Steps 1, 5, 33, 35, 37, 39, 40.
- **Simple Explanation:** The one place where models are built. Each model is built lazily, once,
  and logged with how long it took.
  - `recognition()` builds the embedder first (it sets torch's thread count), then the face
    detector. The inference worker calls it at startup, so a missing or mismatched checkpoint is
    found then, not during someone's first enrollment.
  - `proctoring()` adds YOLO on first use only. A lecture never needs YOLO, and loading it costs
    memory and startup time.
- **Input / Output:**
  - **Inputs:** `ModelLoader(face_detector=FaceDetectorConfig, embedder=EmbedderConfig,
    object_detector=ObjectDetectorConfig)`. Each argument is optional and has a default.
  - **Outputs:** `embedder()`, `face_detector()`, `object_detector()`, `recognition()` and
    `proctoring()` each return a cached instance.
- **Implementation Goal & Logic Flow:**
  1. Store the three configs and five `None` caches.
  2. `embedder()`:
     1. on first call, import `FaceEmbedder` inside the method;
     2. if the source is `"vggface2"`, call `stock_vggface2`;
     3. otherwise require `checkpoint_path` (raise `ModelUnavailableError("FACE_CHECKPOINT_PATH
        is not set")`) and call `from_checkpoint`;
     4. log the source, the first 16 characters of the version and the seconds taken;
     5. cache it.
  3. `face_detector()` calls `MtcnnFaceDetector.from_config`, and `object_detector()` calls
     `YoloObjectDetector.from_config`, both cached.
  4. `recognition()` calls `embedder()` **first**, then builds
     `RecognitionPipeline(face_detector(), embedder)`.
  5. `proctoring()` builds `ProctoringPipeline(recognition(), object_detector())`.
  6. Check (`tests/test_ml_package.py`): the loader builds each model once; a fine-tuned source
     with no path is refused before anything loads.

---
### Step 42: The package's public surface (`mrsad_ml/__init__.py`)
- **Full File Path:** `marsad/ML/mrsad_ml/__init__.py`
- **Category:** ML
- **Dependencies:** Steps 1–41.
- **Simple Explanation:** The backend imports only from `mrsad_ml`, never from deeper modules.
  This file re-exports everything public. The torch-heavy names (the detectors, the embedder,
  the pipelines, the loader) are loaded **lazily**, so the API process can `import mrsad_ml` at
  startup without loading torch. Only the inference worker processes ever build a model.
- **Input / Output:**
  - **Inputs:** None.
  - **Outputs:**
    - the pure names, imported eagerly;
    - `_LAZY`, a dict from public name to `(module, attribute)`;
    - a module-level `__getattr__(name)` (PEP 562);
    - `__all__` and `__version__ = "0.1.0"`.
- **Implementation Goal & Logic Flow:**
  1. Import the pure modules eagerly: config, errors, matching, quality, proctoring and protocols.
     Rename a few names for clarity, for example `judge as judge_quality`,
     `measure as measure_quality` and `ADVICE as QUALITY_ADVICE`.
  2. List each model-backed name in `_LAZY` (for example `"FaceEmbedder":
     ("mrsad_ml.embedding.facenet", "FaceEmbedder")`, and `"align_face"` pointing at
     `alignment.similarity.align`).
  3. `__getattr__(name)` looks the name up in `_LAZY`, imports the module with `importlib`, and
     returns the attribute. An unknown name raises `AttributeError`.
  4. Repeat the lazy imports under `if TYPE_CHECKING:`, so type checkers and editors still see
     them.
  5. Install the package into the backend's venv in editable mode:
     `pip install -e ../ML` (from `marsad/backend`).
  6. Check: `python -c "import mrsad_ml, sys; assert 'torch' not in sys.modules"`.

---

# Part F — Settings, tables and model serving in the API
From here on the code lives in `marsad/backend/app`. Check the "What must already exist" list
near the top before starting.

---
### Step 43: ML settings in `Settings`
- **Full File Path:** `marsad/backend/app/core/config.py`
- **Category:** ML
- **Dependencies:** Step 5 (the defaults must equal the package's), plus the existing
  `Settings` class.
- **Simple Explanation:** The backend reads every AI setting from its environment (`.env`) and
  hands the values to the ML package. The defaults are the same calibrated numbers as in Step 5,
  and tests keep the two equal.
- **Input / Output:**
  - **Inputs:** Environment variables, one per field. The fields, grouped by topic:

    | Topic | Fields |
    |---|---|
    | Model | `face_checkpoint_source` (`vggface2`), `face_checkpoint_path` |
    | Workers | `inference_workers` (1), `inference_torch_threads` (2), `inference_timeout_seconds` (120), `inference_warmup` (true) |
    | Face detection | `mtcnn_margin` (20), `mtcnn_min_face_size` (40), `mtcnn_min_probability` (0.95) |
    | Matching | `match_accept` (0.47), `match_review` (0.39), `match_margin` (0.05), `match_combine` (`max`) |
    | Duplicates and twins | `duplicate_same_image_similarity` (0.97), `duplicate_likely_similarity`, `duplicate_possible_similarity`, `twin_review_margin` (0.10) |
    | K-of-T | `confirm_k` (3), `confirm_window_seconds` (10) |
    | YOLO | `yolo_weights`, `yolo_image_size`, `yolo_person_confidence`, `yolo_phone_confidence` |
    | Proctoring durations | `proctor_face_not_visible_seconds` (25), `proctor_multiple_persons_seconds` (6), `proctor_phone_seconds` (3), `proctor_cooldown_seconds` (60) |
    | Clips | `clip_enabled`, `clip_scope`, `clip_pre_roll_seconds`, `clip_post_roll_seconds`, `clip_max_seconds`, `clip_buffer_*`, `clip_zone_margin`, `clip_fps`, `clip_storage_dir`, `clip_ffmpeg_path`, `clip_encoder_*`, `clip_retention_*`, `clip_purge_interval_seconds` |
    | Enrollment | `enroll_min_photos` (3), `enroll_max_photos` (5), `enroll_consistency` (0.60), `enroll_max_photo_bytes`, `enroll_quality_gate` (false) |
  - **Outputs:** Typed, validated settings on `app.state.settings`.
- **Implementation Goal & Logic Flow:**
  1. Add each field with a pydantic `Field(default, ge=, le=)` bound, so nonsense values fail at
     startup.
  2. Add a model validator that refuses:
     - `match_review > match_accept`;
     - duplicate tiers out of order (possible ≤ likely ≤ same-image);
     - `enroll_min_photos > enroll_max_photos`;
     - pre-roll + post-roll ≥ the clip maximum.
  3. Treat an empty `DUPLICATE_*_SIMILARITY` string as "unset", meaning "use the matcher's
     thresholds".
  4. Document every variable in `marsad/backend/.env.example`. Never put a real secret there.
  5. Check (`tests/test_ml_options.py`, `tests/test_ml_duplicates.py`): the backend defaults
     equal the package defaults, and tiers out of order are refused.

---
### Step 44: Face tables (`FaceEmbedding`, `FacePhotoHash`, `ConfirmedDistinctPair`) and their migration
- **Full File Path:** `marsad/backend/app/features/enrollment/models.py`
  (migrations in `marsad/backend/alembic/versions/`)
- **Category:** ML
- **Dependencies:** Step 43. The ORM base, `Student`, and `University`.
- **Simple Explanation:** The database side of face recognition:
  - **`FaceEmbedding`**: one 512-number vector per enrollment photo, stored with the
    `model_version` that produced it. The photo itself is never stored.
  - **`FacePhotoHash`**: the SHA-256 of each enrollment photo *file*, unique per university, so
    one photograph can stand for one student only.
  - **`ConfirmedDistinctPair`**: two students a director confirmed are different people (twins),
    with the written reason and the similarity at the time.
- **Input / Output:**
  - **Inputs:** ORM rows.
  - **Outputs:** Three tables:
    - `face_embeddings` has a pgvector `Vector(512)` column, an index on
      `(student_id, model_version)`, and an HNSW cosine index (`m=16`, `ef_construction=64`).
    - `face_photo_hashes` is `UNIQUE(university_id, sha256)`.
    - `confirmed_distinct_pairs` has a unique pair per university and
      `CHECK (student_a_id < student_b_id)`.
- **Implementation Goal & Logic Flow:**
  1. Enable pgvector in a migration with `CREATE EXTENSION vector`. This is the one kind of raw
     SQL allowed: DDL inside a migration.
  2. Declare the three models with `mapped_column`. Use `ondelete="CASCADE"` from `students`, so
     a student's biometric data goes with them.
  3. Generate the migration with Alembic and review it. Check that the HNSW index uses
     `vector_cosine_ops`.
  4. Store pairs in canonical order (smaller UUID first), so each pair is one row whichever
     student is enrolled second.
  5. Check: `alembic upgrade head` then `alembic check` reports no drift.

---
### Step 45: Human-in-the-loop columns on the AI-result tables
- **Full File Path:**
  - `marsad/backend/app/features/attendance/models.py` (`Attendance`)
  - `marsad/backend/app/features/proctoring/models.py` (`ExamSession`, `ExamPreAttendance`,
    `ProctoringEvent`)
  - `marsad/backend/app/features/proctoring/clips/models.py` (`ProctoringClip`,
    `ProctoringClipAccess`)
  - `marsad/backend/app/features/absence_automation/models.py` (`AbsenceAutomationConfig`,
    `AbsenceAutomationState`, `DropDecisionPrompt`)
- **Category:** AI / Automation
- **Dependencies:** Step 43. The ORM base, the reference models, and the enums in
  `core/enums.py`.
- **Simple Explanation:** These are the tables where AI results and automation decisions land.
  The rule that "the AI suggests and a person decides" is enforced by the database itself:
  - `Attendance`: `CHECK (marked_by <> 'ai' OR confidence IS NOT NULL)`, so every AI mark
    carries a confidence. `marked_by` is `"ai"` or `"instructor:<id>"`, and `review_status` is
    one of `unreviewed`, `confirmed` or `overridden`.
  - `ProctoringEvent`:
    - `review_status` is `unreviewed` exactly when `reviewed_by` is NULL;
    - a model event must have a confidence;
    - an `instructor_flag` must have `flagged_by`.
  - `ExamPreAttendance`: one row per student per exam. `first_detected_at` and `confidence` come
    from recognition, and `status` is one of `pending`, `present` or `absent`.
  - `ProctoringClip`: the clip status (`processing`, `ready`, `failed` or `expired`), the storage
    key, the marker, and `purge_after`. `ProctoringClipAccess` logs every byte range served.
  - Automation: per-course thresholds; per student + course + semester state (`warning_sent_at`,
    `count_at_last_no`, `dropped_at`); and drop prompts (`pending`, `yes`, `no` or
    `sis_failed`).
- **Input / Output:**
  - **Inputs:** ORM rows.
  - **Outputs:** Tables with CHECK constraints that refuse a row breaking the rules.
- **Implementation Goal & Logic Flow:**
  1. Add the columns and CHECK constraints listed above.
  2. Make the attendance row unique per `(session_id, student_id)`, so a student can have one
     record per session.
  3. Note that there is no absence-count column: the count is always computed (Step 73).
  4. Generate and review the migration.
  5. Check: inserting an AI attendance row with `confidence=None` fails with an integrity error.

---
### Step 46: Inference value types (`WorkerConfig`, `FaceVector`, `PhotoFaces`, `ObjectBox`, `SceneResult`, `ModelInfo`, `PoolStatus`, `MAX_IMAGE_PIXELS`)
- **Full File Path:** `marsad/backend/app/core/inference.py`
- **Category:** ML
- **Dependencies:** None (plain dataclasses).
- **Simple Explanation:** The model runs in separate worker processes (Step 53), so everything
  that crosses the process boundary must be plain, picklable values. These types are that
  contract:
  - `WorkerConfig` is what a worker needs to build its models.
  - `PhotoFaces` and `SceneResult` are what comes back from one image.
- **Input / Output:**
  - **Inputs:**
    - `WorkerConfig(checkpoint_path, source, margin, min_face_size, min_probability,
      torch_threads, yolo_weights, yolo_image_size, yolo_person_confidence,
      yolo_phone_confidence, quality_gate)`;
    - `FaceVector(box, probability, embedding)`;
    - `PhotoFaces(faces, error=None, quality_reasons=())`;
    - `ObjectBox(box, confidence)`;
    - `SceneResult(faces, people, phones, error=None)`;
    - `ModelInfo(source, model_version, dimensions)`.
  - **Outputs:**
    - `PoolStatus` is one of `"ready"`, `"not_started"`, `"not_configured"` or
      `"unavailable"`.
    - `MAX_IMAGE_PIXELS = 50_000_000`. A "photo" bigger than that is a resource attack, not a
      face.
- **Implementation Goal & Logic Flow:**
  1. Write each type as a frozen dataclass of plain values: tuples, floats and strings, never
     tensors.
  2. `error` is set only for an image that could not be decoded.
  3. Check: `pickle.dumps(PhotoFaces(...))` works.

---
### Step 47: Worker start-up (`_WorkerState`, `_initialise`, `_require_state`, `_model_info`)
- **Full File Path:** `marsad/backend/app/core/inference.py`
- **Category:** ML
- **Dependencies:** Steps 41, 42, 46.
- **Simple Explanation:** This code runs **inside each worker process**, once, when the process
  starts. It builds the `ModelLoader`, loads the face models immediately (so a bad checkpoint
  fails at startup), and keeps them in a per-process global. torch is imported only here, never
  in the API process.
- **Input / Output:**
  - **Inputs:** `_initialise(config: WorkerConfig)`.
  - **Outputs:**
    - the module global `_STATE = _WorkerState(models, info, config)`;
    - `_require_state()` returns it, or raises if the worker was never initialised;
    - `_model_info()` returns the `ModelInfo`.
- **Implementation Goal & Logic Flow:**
  1. Inside `_initialise`, import `mrsad_ml` and PIL, and set
     `Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS`.
  2. Build `ModelLoader(face_detector=FaceDetectorConfig(...), embedder=EmbedderConfig(...),
     object_detector=ObjectDetectorConfig(...))` from the config.
  3. Call `info = models.recognition().info`. This loads the embedder and MTCNN now.
  4. Store `_STATE` with a `ModelInfo` copy of the info.
  5. `_model_info` exists so the pool's first call proves that the initialiser ran and the strict
     load succeeded.

---
### Step 48: `_vectors`
- **Full File Path:** `marsad/backend/app/core/inference.py`
- **Category:** ML
- **Dependencies:** Steps 39, 46.
- **Simple Explanation:** Converts the pipeline's rich `EmbeddedFace` objects into the plain
  `FaceVector` values that can travel back to the API process.
- **Input / Output:**
  - **Inputs:** `found: Sequence[EmbeddedFace]`.
  - **Outputs:** `tuple[FaceVector, ...]`.
- **Implementation Goal & Logic Flow:**
  1. Map each face to `FaceVector(box, probability, embedding)`. Landmarks and quality stay
     behind; they are not needed outside the worker.

---
### Step 49: `_quality_reasons`
- **Full File Path:** `marsad/backend/app/core/inference.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 20, 42.
- **Simple Explanation:** With the enrollment quality gate on, this judges the one face in a
  photo and returns the reasons it is too poor, if any. A photo with zero or several faces is
  refused for that reason instead (Step 62), so it gets no quality reasons.
- **Input / Output:**
  - **Inputs:** `found: Sequence[EmbeddedFace]`.
  - **Outputs:** `tuple[str, ...]`, the reason codes. It is empty when the photo passes or the
    gate does not apply.
- **Implementation Goal & Logic Flow:**
  1. If the photo does not hold exactly one face, or that face has no quality measurement,
     return `()`.
  2. Otherwise return `judge_quality(found[0].quality, QualityConfig(enabled=True)).reasons`.

---
### Step 50: `_embed_photos`
- **Full File Path:** `marsad/backend/app/core/inference.py`
- **Category:** Computer Vision / ML
- **Dependencies:** Steps 47, 48, 49.
- **Simple Explanation:** The worker function that enrollment and live attendance call. It decodes
  each image, finds every face, embeds it, and (with the gate on) judges quality. The bytes are
  never written anywhere.
- **Input / Output:**
  - **Inputs:** `images: list[bytes]` (JPEG, PNG or similar).
  - **Outputs:** `list[PhotoFaces]`, one per image, in the same order.
- **Implementation Goal & Logic Flow:**
  1. `state = _require_state()` and `gate = state.config.quality_gate`.
  2. For each payload:
     1. `Image.open(BytesIO(payload)).convert("RGB")`. On `UnidentifiedImageError`, `OSError`
        or `ValueError`, append `PhotoFaces((), error="unreadable image: <ExceptionName>")` and
        continue.
     2. `found = state.models.recognition().faces(image, quality=gate)`.
     3. Append `PhotoFaces(faces=_vectors(found), quality_reasons=_quality_reasons(found) if
        gate else ())`.
  3. Check (`tests/test_quality_gate.py`): with the gate off, nothing is judged; with it on, a
     dark photo comes back with its reason.

---
### Step 51: `_detect_scene` and `_detect_scene_positional`
- **Full File Path:** `marsad/backend/app/core/inference.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 40, 41, 47, 48.
- **Simple Explanation:** The worker function the exam camera calls. From **one decode** of one
  frame, it returns the faces (embedded only when asked), the people and the phones. YOLO is
  built on the first exam frame and then kept.
- **Input / Output:**
  - **Inputs:** `payload: bytes` and `embed_faces: bool`. The positional wrapper exists because
    the pool sends calls through `functools.partial`.
  - **Outputs:** `SceneResult`. It holds `error` for an image that cannot be decoded.
- **Implementation Goal & Logic Flow:**
  1. Decode the image as in Step 50. On failure, return `SceneResult((), (), (), error=...)`.
  2. `scene = state.models.proctoring().scene(image, embed_faces=embed_faces)`.
  3. Return the faces through `_vectors`, and the people and phones as `ObjectBox` tuples.

---
### Step 52: `InferenceUnavailableError` and the `FaceInference` protocol
- **Full File Path:** `marsad/backend/app/core/inference.py`
- **Category:** ML
- **Dependencies:** Step 46.
- **Simple Explanation:**
  - `InferenceUnavailableError` means "the models could not be loaded". Callers turn it into
    HTTP 503 with the reason.
  - `FaceInference` is the small interface that features depend on, instead of the concrete
    process pool. This lets tests use a stand-in.
- **Input / Output:**
  - **Inputs:** None.
  - **Outputs:** `FaceInference` has `status`, `model_info`, `async start()`,
    `async embed_photos(images)` and `async detect_scene(payload, *, embed_faces=True)`.
- **Implementation Goal & Logic Flow:**
  1. Declare the exception as a `RuntimeError` subclass.
  2. Declare the `Protocol` with those five members.
  3. Check: mypy confirms that both `InferencePool` and the test double in
     `tests/fake_inference.py` satisfy it.

---
### Step 53: `InferencePool`
- **Full File Path:** `marsad/backend/app/core/inference.py`
- **Category:** ML
- **Dependencies:** Steps 46–52.
- **Simple Explanation:** Owns the pool of worker processes that run the models. Inference is
  CPU-heavy and would freeze the web server's event loop, so it runs in separate processes,
  started with **spawn** (the only safe method for torch, and the only one Windows has). Each
  worker loads the models once. The workers are **stateless**: bytes in, vectors out. Every
  decision stays in the API process, where the database and the audit trail are.
- **Input / Output:**
  - **Inputs:**
    - `InferencePool(config: WorkerConfig, *, workers=1, timeout_seconds=120)`;
    - `await start()`;
    - `await embed_photos(images)`;
    - `await detect_scene(payload, embed_faces=)`;
    - `shutdown()`.
  - **Outputs:**
    - `start` returns `ModelInfo`, or raises `InferenceUnavailableError`;
    - `status`, `failure_reason` and `model_info` report what happened;
    - the two inference calls return the worker results.
- **Implementation Goal & Logic Flow:**
  1. `status`:
     - `ready` once info exists;
     - `unavailable` after a failure;
     - `not_configured` when the source is `finetuned` with no path;
     - otherwise `not_started`.
  2. `start()`, under an `asyncio.Lock`, so it is safe to call many times:
     1. return the cached info, or re-raise the stored failure;
     2. for `finetuned`, check the path is set and the file exists (`asyncio.to_thread`);
        otherwise store the failure and raise;
     3. build a `ProcessPoolExecutor(max_workers, mp_context=get_context("spawn"),
        initializer=_initialise, initargs=(config,))`;
     4. run `_model_info` once. If it fails, shut the executor down, store
        `"<ExceptionName>: <message>"` and raise `InferenceUnavailableError`;
     5. keep the executor and the info, and log the source, the short version and the worker
        count.
  3. `_run(executor, fn, *args)`: `loop.run_in_executor(executor, partial(fn, *args))`, wrapped
     in `asyncio.wait_for(..., timeout)`.
  4. `embed_photos` and `detect_scene` call `await self.start()` first, then `_run(...)`.
  5. `shutdown()`: `executor.shutdown(wait=True, cancel_futures=True)`. Leaving worker
     processes behind is not acceptable.
  6. Check: with the stock weights cached, `await pool.start()` returns a 64-character
     `model_version`, and `/api/health` reports `face_recognition: ready`.

---

# Part G — Recognition search and enrollment

---
### Step 54: `best_per_student` (the pgvector search)
- **Full File Path:** `marsad/backend/app/features/enrollment/recognition.py`
- **Category:** ML
- **Dependencies:** Steps 7 (the same rule), 8 (`Candidate`), 44. Also `Student` and
  `StudentStatus`.
- **Simple Explanation:** The database half of matching. For one face vector, it scores every
  eligible student in a single ORM query and returns them closest first, one score per student.
  It always applies two filters:
  - **`model_version`**: vectors from a different model are never compared;
  - **scope**: the university and, for attendance, the session roster.
- **Input / Output:**
  - **Inputs:**
    - `session` and the keyword `university_id`, `model_version` and `embedding`;
    - the optional keywords `student_ids` (the roster), `limit=5`, `combine="max"`,
      `exclude_student_id`, `include_inactive=False` and `min_similarity`.
  - **Outputs:** `list[Candidate]`, sorted by similarity, highest first.
- **Implementation Goal & Logic Flow:**
  1. Build the distance expression with pgvector's `cosine_distance`. Cosine distance is
     1 − similarity.
     - **`max`:** `func.min(FaceEmbedding.embedding.cosine_distance(v))`, the student's best
       photo.
     - **`mean`:** `func.avg(...)` of the same distance.
     - **`centroid`:** `func.avg(embedding)` cast to `Vector(512)`, then `.cosine_distance(v)`.
  2. Run `select(student_id, distance)`, joined to `Student`, filtered on the university and
     `model_version`, grouped by student and ordered by distance.
  3. Add the optional filters:
     - active students only, unless `include_inactive`;
     - exclude the student being enrolled;
     - `HAVING distance <= 1 - min_similarity`;
     - `LIMIT`;
     - `student_id IN roster`. An empty roster returns `[]` at once.
  4. Convert each row to `Candidate(student_id, 1 - distance)`.
  5. The `GROUP BY` means the HNSW index is not used. That is deliberate: a roster is tens of
     people, and an exact search over it is fast and always right.
  6. Check: enroll two students, search with one student's vector, and that student comes first
     with a similarity close to 1.
     - `tests/test_recognition_service.py`: the roster, model-version and university filters.
     - `tests/test_recognition_combine.py`: the SQL scores equal `student_score` (Step 7) for
       all three combine rules.

---
### Step 55: `StaleEnrollments` and `stale_enrollments`
- **Full File Path:** `marsad/backend/app/features/enrollment/recognition.py`
- **Category:** ML
- **Dependencies:** Step 44.
- **Simple Explanation:** When the face model changes, every stored vector from the old model
  silently stops matching. The student looks enrolled but is never recognised. This counts how
  many students are affected, so the count can be logged loudly at startup (Step 141).
  Re-enrolling is the only fix, because photos are never kept.
- **Input / Output:**
  - **Inputs:** `session`, `model_version`, and optionally `university_id`.
  - **Outputs:** `StaleEnrollments(students, embeddings)`, which is truthy when
    `embeddings > 0`.
- **Implementation Goal & Logic Flow:**
  1. Count the distinct students and all rows where `model_version != current`, optionally
     joined to `Student` to filter by university.
  2. Check (`tests/test_recognition_service.py::test_stale_enrollments_counts_students_and_photos`):
     after inserting a row with a different version, the result is truthy.

---
### Step 56: Twin-pair lookups (`canonical_pair`, `confirmed_distinct_from`, `are_confirmed_distinct`)
- **Full File Path:** `marsad/backend/app/features/enrollment/recognition.py`
- **Category:** ML
- **Dependencies:** Step 44.
- **Simple Explanation:** Three small helpers for reading the `ConfirmedDistinctPair` table:
  - put a pair into stored order;
  - list everyone a student was confirmed distinct from;
  - ask whether two students are a confirmed pair.
- **Input / Output:**
  - **Inputs:** student UUIDs.
  - **Outputs:**
    - `canonical_pair` returns `(smaller, larger)`;
    - `confirmed_distinct_from` returns a `set[UUID]`;
    - `are_confirmed_distinct` returns a `bool`.
- **Implementation Goal & Logic Flow:**
  1. `canonical_pair`: compare the UUIDs and put the smaller first. Python's comparison matches
     Postgres's ordering.
  2. `confirmed_distinct_from`: select pairs where either column equals the student, and return
     the other member of each.
  3. `are_confirmed_distinct`: canonicalise the pair, then check that a row exists.

---
### Step 57: `guard_confirmed_twins`
- **Full File Path:** `marsad/backend/app/features/enrollment/recognition.py`
- **Category:** ML
- **Dependencies:** Steps 10, 56.
- **Simple Explanation:** Applies the twin rule (Step 10) during live recognition. It only queries
  the database when the rule *could* change the outcome: an accept whose runner-up is within the
  margin. When the rule fires, it also returns the other twin, so the instructor is shown both.
- **Input / Output:**
  - **Inputs:** `session`, `decision`, `candidates` (closest first), and the keyword `margin`.
  - **Outputs:** `(MatchDecision, Candidate | None)`. The second value is the other twin when
    the accept was turned into a review.
- **Implementation Goal & Logic Flow:**
  1. Return `(decision, None)` at once if any of these holds:
     - the margin is ≤ 0;
     - the decision is not an accept;
     - there are fewer than 2 candidates;
     - there is no runner-up;
     - the lead is already at least the margin.
  2. Otherwise ask `are_confirmed_distinct(best, second)`.
  3. Call `review_confirmed_twins(...)`. If the result is a different object, return it with the
     second candidate; otherwise return it with `None`.
  4. Check (`tests/test_twin_review.py`): confirmed twins that are too close produce a
     suggestion that names both students.

---
### Step 58: Duplicate-check helpers (`photo_sha256`, `thresholds_from`, `lock_enrollments`)
- **Full File Path:** `marsad/backend/app/features/enrollment/duplicates.py`
- **Category:** ML
- **Dependencies:** Steps 13, 43.
- **Simple Explanation:**
  - `photo_sha256` fingerprints a photo **file**. It is a hash of the bytes, never the image.
  - `thresholds_from` builds the duplicate tiers from the settings. When the duplicate-specific
    settings are not set, it reuses the matcher's accept and review thresholds.
  - `lock_enrollments` makes enrollments in one university happen one at a time, so two
    directors enrolling the same face at the same moment cannot both pass the check.
- **Input / Output:**
  - **Inputs:** bytes; `Settings`; `session` and `university_id`.
  - **Outputs:**
    - `photo_sha256` returns a hex string;
    - `thresholds_from` returns `DuplicateThresholds`;
    - `lock_enrollments` takes a transaction-scoped lock and returns nothing.
- **Implementation Goal & Logic Flow:**
  1. `photo_sha256`: `hashlib.sha256(payload).hexdigest()`.
  2. `thresholds_from`: `same_image = duplicate_same_image_similarity`. Each other tier uses its
     `duplicate_*` setting when set, and the matcher's value otherwise.
  3. `lock_enrollments`:
     1. derive a 32-bit key from the first 4 bytes of the university UUID;
     2. run `select(func.pg_advisory_xact_lock(0x4D525344, key))` through the ORM. The namespace
        spells "MRSD".
     3. The lock is released by the commit or rollback that ends the transaction. The unique
        hash constraint stays as the last safety net.

---
### Step 59: `DuplicateMatch` and `find_duplicates`
- **Full File Path:** `marsad/backend/app/features/enrollment/duplicates.py`
- **Category:** ML
- **Dependencies:** Steps 13, 14, 44, 54, 58.
- **Simple Explanation:** Compares each new enrollment photo with every **other** student of the
  same university, enrolled under the same model. Inactive students are included, because a
  readmitted person under a new record is still one face. It also checks for the identical file
  by hash. Every match is put into a tier, and the list is returned with the most severe first.
- **Input / Output:**
  - **Inputs:** `session` and the keyword `university_id`, `student_id` (excluded),
    `model_version`, `vectors`, `hashes` and `thresholds`.
  - **Outputs:** `list[DuplicateMatch(student_id, similarity, tier, same_file, photos)]`,
    sorted by tier and then by similarity, worst first.
- **Implementation Goal & Logic Flow:**
  1. **Same-file check:** select the `FacePhotoHash` rows in this university whose hash is among
     the new ones and whose student is someone else. For each other student, record which new
     photo indexes matched.
  2. **Similarity check:** for each new vector, call `best_per_student(limit=None,
     exclude_student_id=student_id, include_inactive=True, min_similarity=thresholds.review)`.
     Keep each student's best similarity and the indexes of the photos that matched.
  3. For each student found either way:
     1. similarity = their best score, or 1.0 if only the file matched (their vectors may
        belong to another model);
     2. tier = `duplicate_tier(similarity, thresholds, same_file=...)`;
     3. skip `none`.
  4. Sort by `(TIER_ORDER.index(tier), similarity)`, highest first.
  5. Check (`tests/test_enrollment_duplicates.py`): the same photos for a second student give
     `same_photo`.

---
### Step 60: Refusal helpers (`_visible_matches`, `_hidden_count`, `_audit`, `_possible_match_error`, `_refuse`)
- **Full File Path:** `marsad/backend/app/features/enrollment/duplicates.py`
- **Category:** ML / Automation
- **Dependencies:** Steps 15, 59. Also `ManualOverrideLog`, `can_view_student` and `APIError`.
- **Simple Explanation:** A refusal must say who matched, but only for students this director is
  already allowed to see; it says nothing more about anybody. Every refusal is also written to
  the audit log (who tried, which student, who they matched and how closely; never a vector or
  an image), and that audit row is committed even though the enrollment is refused.
- **Input / Output:**
  - **Inputs:** `session`, `principal`, `student`, `matches`, `tier`.
  - **Outputs:**
    - `_visible_matches` returns a list of dicts: id, name, number, similarity (rounded),
      tier, same_file and photos;
    - `_hidden_count` returns an int;
    - `_audit` returns a `ManualOverrideLog`;
    - `_possible_match_error` returns an `APIError` 409 `possible_duplicate_face`;
    - `_refuse` always raises an `APIError` 409 `duplicate_face`.
- **Implementation Goal & Logic Flow:**
  1. `_visible_matches`: keep the matches the director `can_view_student`, then load their names
     in one query.
  2. `_hidden_count`: count the rest. With no principal, every match is hidden.
  3. `_audit`: build a `ManualOverrideLog` with the action type, the target student, and
     `details` holding the tier and each match's id, rounded similarity, tier and same-file
     flag.
  4. `_refuse`:
     1. add the `BLOCKED` audit row and **commit**. Only the audit row exists at this point, and
        the commit also releases the lock.
     2. raise a 409 whose message depends on the tier. If every match is hidden, use the generic
        "already enrolled for another student".
     3. include `details` with `tier`, `matches`, `hidden_matches`, `can_confirm_distinct` (true
        only for `likely_same_person` with nothing hidden) and `can_confirm_possible_match`
        (false).
  5. `_possible_match_error`: a 409 with `can_confirm_possible_match=True`.
  6. Check (`tests/test_ml_duplicates.py::test_a_match_the_user_may_not_see_gets_the_generic_message`).

---
### Step 61: `Resolution` and `resolve`
- **Full File Path:** `marsad/backend/app/features/enrollment/duplicates.py`
- **Category:** ML / Automation
- **Dependencies:** Steps 56, 59, 60.
- **Simple Explanation:** Applies the director's answers to the duplicate questions:
  - **`same_photo`** is always refused.
  - **`likely_same_person`** is refused unless the director lists those students as "different
    people" and gives a written reason (identical twins, for example). That creates a
    `ConfirmedDistinctPair`.
  - **`possible_match`** needs a plain "this is a different person" confirmation.
  
  Pairs that were already confirmed are not asked about again, except for `same_photo`.
- **Input / Output:**
  - **Inputs:** `session` and the keyword `principal`, `student`, `matches`,
    `confirm_possible_match`, `confirm_distinct_from` and `distinct_reason`.
  - **Outputs:** `Resolution(pairs: list[ConfirmedDistinctPair], audit:
    list[ManualOverrideLog])`, to be saved with the enrollment. Otherwise it raises.
- **Implementation Goal & Logic Flow:**
  1. With no matches, return an empty `Resolution`.
  2. Load `already = confirmed_distinct_from(student)`, then split the matches into `same_photo`,
     `likely` (minus those already confirmed) and `possible` (minus those already confirmed).
  3. If there is any `same_photo`, call `_refuse(..., tier="same_photo")`.
  4. If there is any `likely`:
     1. refuse if any of them is not in `confirm_distinct_from`;
     2. require a stripped reason of at most 500 characters (422
        `distinct_reason_required` or `distinct_reason_too_long`);
     3. refuse if the principal cannot see every listed student;
     4. otherwise add a canonical `ConfirmedDistinctPair` (with the reason and similarity) and a
        `DISTINCT_CONFIRMED` audit row per match.
  5. If there is any `possible`: raise `_possible_match_error` unless `confirm_possible_match` is
     set; then add one `POSSIBLE_MATCH_CONFIRMED` audit row.
  6. Check (`tests/test_enrollment_duplicates.py`): the twin override needs a reason, and a
     second enrollment of a confirmed twin is not asked again.

---
### Step 62: Enrollment checks (`PhotoProblem`, `EnrollmentResult`, `EnrollmentError`, `_check_photos`, `_weakest_pair`)
- **Full File Path:** `marsad/backend/app/features/enrollment/service.py`
- **Category:** Computer Vision / ML
- **Dependencies:** Steps 18 (`QUALITY_ADVICE`), 46.
- **Simple Explanation:** Checks a batch of enrollment photos before anything is saved:
  - each photo must hold exactly one face;
  - with the gate on, the face must be good enough;
  - every pair of photos must agree.
  
  Problems are reported **by photo position**, never by content.
- **Input / Output:**
  - **Inputs:** `results: list[PhotoFaces]` and `vectors: list[tuple[float, ...]]`.
  - **Outputs:**
    - `_check_photos` returns `list[PhotoProblem(index, code, message)]`, with code
      `unreadable_photo`, `no_face_detected`, `multiple_faces` or `poor_quality`;
    - `_weakest_pair` returns a float;
    - `EnrollmentError(code, message, problems)` is a 422 `APIError` whose `details.photos`
      lists the problems.
- **Implementation Goal & Logic Flow:**
  1. `_check_photos`: for each index, check in this order:
     1. `error` set → `unreadable_photo`;
     2. no faces → `no_face_detected`;
     3. more than 1 face → `multiple_faces` (with the count);
     4. quality reasons present → `poor_quality`, whose message is the `QUALITY_ADVICE`
        sentences joined together.
  2. `_weakest_pair`: the minimum dot product over all pairs. The vectors have length 1, so the
     dot product is the cosine. This is the same rule as Step 11.
  3. Check (`tests/test_quality_gate.py::test_enrollment_refuses_a_poor_photo_by_index_with_what_to_do`).

---
### Step 63: `enroll_student`
- **Full File Path:** `marsad/backend/app/features/enrollment/service.py`
- **Category:** ML / Computer Vision
- **Dependencies:** Steps 43, 44, 52, 53 (through `FaceInference`), 58, 59, 61, 62.
- **Simple Explanation:** Turns 3–5 photos of one student into stored vectors, or refuses the
  whole batch and stores nothing. The order of the steps is what keeps it safe:
  1. check the batch;
  2. lock the university;
  3. run the duplicate check;
  4. only then replace the student's old vectors.
  
  A refused re-enrollment leaves the existing enrollment untouched.
- **Input / Output:**
  - **Inputs:**
    - `session`, `pool: FaceInference` and `settings`;
    - the keyword `student` and `photos: list[bytes]`;
    - optionally `principal`, `confirm_possible_match`, `confirm_distinct_from` and
      `distinct_reason`.
  - **Outputs:** `EnrollmentResult(student_id, photos_accepted, model_version, consistency)`.
    It raises `EnrollmentError`, `APIError` (503 if the model is unavailable, 409 for a
    duplicate) and so on.
- **Implementation Goal & Logic Flow:**
  1. Refuse a photo count outside `[enroll_min_photos, enroll_max_photos]`
     (`wrong_photo_count`).
  2. `results = await pool.embed_photos(photos)`. Turn `InferenceUnavailableError` into a 503
     `model_unavailable`.
  3. If `_check_photos` finds any problem, raise `EnrollmentError("photos_rejected", ...)`.
  4. Take each photo's single vector, and refuse any whose length is not 512 (500
     `bad_embedding`).
  5. If `consistency = _weakest_pair(vectors)` is below `enroll_consistency`, refuse
     `inconsistent_photos`. A mixed batch would permanently attach somebody else's face to this
     student.
  6. Compute the file hashes, then `lock_enrollments`, `find_duplicates` and `resolve`.
  7. Only now:
     1. delete the student's old `FaceEmbedding` and `FacePhotoHash` rows;
     2. add one `FaceEmbedding` per vector, with the current `model_version`;
     3. add one `FacePhotoHash` per **distinct** hash;
     4. add the resolution's pairs and audit rows.
  8. `flush()`. An `IntegrityError` here means the same file was enrolled for someone else in a
     race: convert it to a 409 `duplicate_face` with tier `same_photo`.
  9. Return the result. The **caller** commits.
  10. Check (`tests/test_api_enrollment.py`):
      - three photos of one face → 201;
      - a photo with no face, or two people → 422 naming that photo's index;
      - a batch mixing two people → refused entirely;
      - a failed re-enrollment leaves the existing one intact.

---
### Step 64: `enrollment_status`, `require_enrollable_student`, `clear_enrollment`
- **Full File Path:** `marsad/backend/app/features/enrollment/service.py`
- **Category:** ML
- **Dependencies:** Step 44.
- **Simple Explanation:** Three small enrollment helpers:
  - `enrollment_status`: how many vectors a student has, and from which model;
  - `require_enrollable_student`: the student must exist and belong to this director's
    university;
  - `clear_enrollment`: delete a student's biometric data, to re-enroll or to honour a deletion
    request. The photo hashes go too, so those files may later stand for somebody else.
- **Input / Output:**
  - **Inputs:** `session`, `student_id`, and `principal` where needed.
  - **Outputs:**
    - `enrollment_status` returns `(count, model_version | None)`;
    - `require_enrollable_student` returns a `Student`, or raises 404;
    - `clear_enrollment` returns the number of embeddings deleted.
- **Implementation Goal & Logic Flow:**
  1. `enrollment_status`: `count(id)` and `max(model_version)` over the student's rows.
  2. `require_enrollable_student`: if the student is missing or belongs to another university,
     return 404 `student_not_found`. It is a 404 rather than a 403 because whether that id exists
     elsewhere is not this director's business.
  3. `clear_enrollment`: delete the embeddings (and read the `rowcount`), then delete the
     hashes.

---
### Step 65: Enrollment endpoints (`_read_photos`, `create_face_enrollment`, `verify_face_enrollment`, `delete_face_enrollment`)
- **Full File Path:** `marsad/backend/app/features/enrollment/routes.py`
- **Category:** ML / Computer Vision
- **Dependencies:** Steps 9, 54, 57, 63, 64.
- **Simple Explanation:** The HTTP API that directors use:
  - **enroll** a student from photos held only in memory;
  - **verify** an enrollment with one fresh capture;
  - **delete** a student's biometric data.
  
  Verify is the honest "did enrollment work?" test. The capture is matched against the **whole
  university**, so a capture that looks more like someone else is reported as such.
- **Input / Output:**
  - **Inputs:** multipart uploads.
    - `POST /students/{id}/face-enrollment`: `photos[]`, plus the optional form fields
      `confirm_possible_match`, `confirm_distinct_from[]` and `distinct_reason`.
    - `POST /students/{id}/face-enrollment/verify`: one `photo`.
    - `DELETE /students/{id}/face-enrollment`.
  - **Outputs:**
    - enroll returns `EnrollmentResponse` (201);
    - verify returns `VerificationResponse(outcome, is_expected_student, best, runner_up,
      faces_detected, model_version)`;
    - delete returns 204, or 404 if the student was not enrolled.
- **Implementation Goal & Logic Flow:**
  1. `_read_photos`: read each upload into bytes, refusing any above `enroll_max_photo_bytes`.
     Never write it to disk.
  2. **Enroll:**
     1. `require_enrollable_student`;
     2. `_read_photos`;
     3. `enroll_student(...)` with the director's answers;
     4. `commit`.
  3. **Verify:**
     1. embed the one photo; refuse anything but exactly one face (422);
     2. call `best_per_student(university-wide, limit=2)`, then `decide`, then
        `guard_confirmed_twins`;
     3. set `is_expected_student = decision.student_id == student.id`. Use the decision, not the
        nearest row: with one student enrolled, the nearest row is always that student even when
        nothing was recognised.
     4. return the names of the best and runner-up candidates.
  4. **Delete:** call `clear_enrollment`; if it removed nothing, return 404; otherwise commit.
  5. All three require `DirectorUser`.
  6. Check (`tests/test_api_enrollment.py`).

---

# Part H — Notifications (how automation reaches people)
The absence automation (Part I) and exam-absence notices (Step 103) decide **who must be told**.
This part is how they are told. It implements the "fail loudly, exactly once" rule.

---
### Step 66: Message templates (`Message`, `absence_warning_student`, `absence_warning_instructor`, `drop_reminder_student`, `drop_prompt_text`, `exam_absence_student`, `exam_absence_instructor`)
- **Full File Path:** `marsad/backend/app/core/notifications/templates.py`
- **Category:** Automation
- **Dependencies:** None.
- **Simple Explanation:** The exact wording students and instructors receive, taken word for word
  from the spec. It is kept in one small module so that "what the student is told" can be
  reviewed in one place. The same text goes by email and WhatsApp; only email uses the subject.
- **Input / Output:**
  - **Inputs:** keyword arguments such as `student_name`, `count`, `course_name`,
    `course_code`, `student_number` and `exam_date`.
  - **Outputs:**
    - `Message(subject, body)`;
    - `drop_prompt_text` returns a plain string, because a drop prompt is in-platform only.
- **Implementation Goal & Logic Flow:**
  1. Write `Message` as a frozen dataclass.
  2. Write one function per notice, building the subject and body with f-strings.
  3. Check: `absence_warning_student(...).body` contains the count and the course code.

---
### Step 67: Delivery channels (`DeliveryError`, `NotConfiguredError`, `Channel`, `EmailChannel`, `WhatsAppChannel`, `Channels`)
- **Full File Path:** `marsad/backend/app/core/notifications/channels.py`
- **Category:** Automation
- **Dependencies:** Steps 43, 66.
- **Simple Explanation:** The real email (SMTP) and WhatsApp (Twilio) senders, behind one
  interface. When credentials are missing, the channel says exactly which settings are absent,
  and the attempt is logged as failed. Nothing is ever reported as sent when it was not.
- **Input / Output:**
  - **Inputs:** `Settings` (`SMTP_*`, `TWILIO_*`), then `send(to=, message=)`.
  - **Outputs:**
    - `send` returns nothing, or raises `DeliveryError` / `NotConfiguredError`;
    - `configured` is a bool;
    - `missing()` returns the names of the absent settings;
    - `Channels.by_name("email" | "whatsapp")`;
    - `warn_about_unconfigured()` logs once at startup.
- **Implementation Goal & Logic Flow:**
  1. The `Channel` ABC declares `configured`, `missing()` and `send()`. Its
     `require_ready(to)` raises `NotConfiguredError` when not configured, and `DeliveryError`
     when there is no address.
  2. `EmailChannel`:
     1. it is configured when `smtp_host` and `smtp_from` are set;
     2. `send` builds an `EmailMessage` and sends it with `aiosmtplib.send(...)` (STARTTLS,
        login and timeout from the settings);
     3. any failure is wrapped in `DeliveryError`.
  3. `WhatsAppChannel`:
     1. it is configured when the account SID, auth token and sender are set;
     2. the number must match E.164. The error message does not repeat the number.
     3. the synchronous Twilio client runs in `asyncio.to_thread`, under
        `asyncio.wait_for(timeout)`;
     4. log only the message SID.
  4. `Channels` holds both channels, is iterable, and offers `by_name` and
     `warn_about_unconfigured`.
  5. Check: with no SMTP settings, `send` raises `NotConfiguredError("email is not configured:
     SMTP_HOST, SMTP_FROM not set")`. See also `tests/test_notifications.py`, for example
     `test_a_phone_number_that_is_not_e164_is_refused_before_calling_twilio`.

---
### Step 68: Outbox types (`Recipient`, `Queued`, `dedupe_key`)
- **Full File Path:** `marsad/backend/app/core/notifications/outbox.py`
- **Category:** Automation
- **Dependencies:** Step 66. Also the enums `NotificationChannel`, `NotificationType` and
  `RecipientType`.
- **Simple Explanation:**
  - `Recipient` is who a notice goes to, and knows which address to use for each channel.
  - `Queued` is a log row that has been written but not yet attempted.
  - `dedupe_key` builds the unique key that makes "send exactly once" true at the database
    level.
- **Input / Output:**
  - **Inputs:**
    - `Recipient(type, id, name, email, phone)`;
    - `dedupe_key(type_=, channel=, recipient_id=, scope=)`.
  - **Outputs:**
    - `address_for(channel)` returns the email address for email and the phone number for
      WhatsApp;
    - `dedupe_key` returns the string `"type:channel:recipient:scope"`.
- **Implementation Goal & Logic Flow:**
  1. Write frozen dataclasses.
  2. Do **not** put a timestamp in the key. Re-running the same decision must produce the same
     key, so the second insert is refused.

---
### Step 69: `queue`
- **Full File Path:** `marsad/backend/app/core/notifications/outbox.py`
- **Category:** Automation
- **Dependencies:** Step 68. Also `NotificationLog`.
- **Simple Explanation:** Writes one `pending` log row per channel (email and WhatsApp) **inside
  the caller's transaction**. A notice that already exists, with the same dedupe key, is quietly
  skipped. That is the "exactly once" guarantee doing its job, not an error.
- **Input / Output:**
  - **Inputs:** `session` and the keyword `type_`, `recipient`, `message`, `scope`, and
    optionally `course_id` and `student_id`.
  - **Outputs:** `list[Queued]`, only the rows this call actually created.
- **Implementation Goal & Logic Flow:**
  1. For each channel in `(EMAIL, WHATSAPP)`:
     1. compute the key, and skip it if a row with that key exists;
     2. add a `NotificationLog(status=PENDING, recipient_address=address_for(channel),
        dedupe_key=key, ...)` and `flush`;
     3. on an `IntegrityError` (a race), roll back and skip;
     4. otherwise append `Queued(log_id, channel, recipient, message)`.
  2. Check (`tests/test_absence_automation.py::test_the_warning_never_fires_twice`): the same
     notice is queued once, however many times the decision runs.

---
### Step 70: `deliver`
- **Full File Path:** `marsad/backend/app/core/notifications/outbox.py`
- **Category:** Automation
- **Dependencies:** Steps 67, 68.
- **Simple Explanation:** Runs **after** the decision has been committed. It tries each queued
  notice and records what actually happened on its row: `sent`, or `failed` with the reason. A
  bounced email never undoes the absence that caused it. Logs name only the row id and the kind
  of failure, never an address.
- **Input / Output:**
  - **Inputs:** `sessionmaker`, `channels`, `queued: list[Queued]`, and optionally `now`.
  - **Outputs:** `list[NotificationStatus]`. Each log row is updated in its own short session.
- **Implementation Goal & Logic Flow:**
  1. For each item, call `channel.send(to=address, message=...)`:
     - on `NotConfiguredError`, keep its text (it names settings, never people) and log a
       warning;
     - on `DeliveryError`, keep the text on the row, and log only the row id and channel;
     - on any other exception, keep `"unexpected <Type>: <msg>"` and log the type only.
  2. Set the status to `FAILED` if there was an error and `SENT` otherwise.
  3. In a fresh session, load the row, set `status`, `error`, and `sent_at` (only if sent), then
     commit.
  4. Check: with no credentials, every row ends `failed` with a reason, and none says `sent`.
     - `tests/test_notifications.py::test_an_unconfigured_channel_records_failed_with_the_reason`
     - `tests/test_notifications.py::test_one_channel_failing_does_not_stop_the_other`

---
### Step 71: `commit_and_deliver`
- **Full File Path:** `marsad/backend/app/core/notifications/outbox.py`
- **Category:** Automation
- **Dependencies:** Step 70.
- **Simple Explanation:** The one function every caller ends with, so the order "commit first,
  then send" can never drift between features. A web request sends after its response has gone
  (as a background task). The ticker has no response to wait for, so it sends inline.
- **Input / Output:**
  - **Inputs:** `session`, `queued`, and the keyword `sessionmaker`, `channels`, and optionally
    `background: BackgroundTasks`.
  - **Outputs:** None. The caller's transaction is committed.
- **Implementation Goal & Logic Flow:**
  1. `await session.commit()`. If this fails, nothing is sent.
  2. If nothing was queued, return.
  3. Without `background`, `await deliver(...)`; with it,
     `background.add_task(deliver, sessionmaker, channels, queued)`.
  4. This replaced five hand-written copies of the same tail. One of them once left letters
     `pending` for ever (D-EXAM-3).

---

# Part I — Absence automation (the §4.6 state machine)
This is AI-driven automation: once camera marks have been reviewed and finalized, absences are
counted and the system acts on its own. It warns, prompts the instructor, and reminds the
student. The rules are in the root `CLAUDE.md` §4.

Worked example (warning = 3, drop = 6, re-ask = 1):
- absence 3 → a warning to the student and the instructor;
- absence 6 → a drop prompt;
- the instructor answers No → a reminder to the student, and a new prompt at absence 7;
- the instructor answers Yes → the student is dropped in the SIS, then in Mrsad.

---
### Step 72: Automation thresholds (`DEFAULT_*`, `Thresholds`, `thresholds_for`, `AutomationOutcome`)
- **Full File Path:** `marsad/backend/app/features/absence_automation/state_machine.py`
- **Category:** Automation
- **Dependencies:** Steps 45 (`AbsenceAutomationConfig`, `DropDecisionPrompt`), 68 (`Queued`).
- **Simple Explanation:** Each course can set its own warning threshold, drop threshold and re-ask
  interval. A course with no settings uses the spec's defaults (3, 6 and 1). `AutomationOutcome`
  records what the state machine did for one student in one course.
- **Input / Output:**
  - **Inputs:** `thresholds_for(session, course_id)`.
  - **Outputs:**
    - `Thresholds(warning, drop, re_ask)`;
    - `AutomationOutcome(student_id, course_id, count, warning_sent=False,
      prompt_created=None, queued=[])`.
- **Implementation Goal & Logic Flow:**
  1. Select the course's `AbsenceAutomationConfig`.
  2. If there is none, return the defaults; otherwise return its three values.

---
### Step 73: `final_absence_counts` and `final_absence_count`
- **Full File Path:** `marsad/backend/app/features/absence_automation/state_machine.py`
- **Category:** Automation / Feature Engineering
- **Dependencies:** Step 45 (`Attendance`, `AttendanceSession`, `ExamPreAttendance`). Also
  `CourseSection`.
- **Simple Explanation:** **The** definition of a student's absence count, used by the state
  machine and by every report. It is computed from final rows each time, never stored as a
  counter, so correcting a record changes the count and a draft never contributes. It counts
  two sources:
  - missed lectures in **finalized** attendance sessions;
  - missed exams (a closed grace window, with the student not recognised).
- **Input / Output:**
  - **Inputs:** `session` and the keyword `student_ids`, `course_id` and `semester_id`.
  - **Outputs:** `dict[student_id, int]`, where a student with no absences maps to 0. The
    single-student version returns an `int`.
- **Implementation Goal & Logic Flow:**
  1. Remove duplicate ids (keeping their order), and start every count at 0.
  2. **Lectures:** count `Attendance` rows with status `ABSENT`, joined to an `AttendanceSession`
     of this course that is `FINALIZED`, and to a `CourseSection` in this semester, grouped by
     student.
  3. **Exams:** count `ExamPreAttendance` rows with status `ABSENT` for this course, in this
     semester's sections, grouped by student.
  4. Add both results into the dict. That is two queries, however many students are asked for.
  5. `final_absence_count` is the one-student version.
  6. Check (`tests/test_absence_automation.py::test_the_count_comes_from_finalized_sessions_only`):
     an absence in a session that is not finalized is not counted.

---
### Step 74: `_state_row`
- **Full File Path:** `marsad/backend/app/features/absence_automation/state_machine.py`
- **Category:** Automation
- **Dependencies:** Step 45.
- **Simple Explanation:** Gets, or creates, the per student + course + semester record of what has
  already been *done*. It is **locked** (`SELECT … FOR UPDATE`) for the rest of the transaction,
  so two sessions finalized at the same moment cannot both decide to send the same warning.
- **Input / Output:**
  - **Inputs:** `session` and the keyword `student_id`, `course_id`, `semester_id` and
    `section_id`.
  - **Outputs:** `AbsenceAutomationState`.
- **Implementation Goal & Logic Flow:**
  1. Run a `select ... .with_for_update()` on the three keys, and return the row if found.
  2. Otherwise add a new row and `flush`.

---
### Step 75: `should_warn`
- **Full File Path:** `marsad/backend/app/features/absence_automation/state_machine.py`
- **Category:** Automation
- **Dependencies:** Step 72.
- **Simple Explanation:** The warning fires once ever, when the count reaches the warning
  threshold.
- **Input / Output:**
  - **Inputs:** `count`, `thresholds`, `state`.
  - **Outputs:** `bool`.
- **Implementation Goal & Logic Flow:**
  1. Return `state.warning_sent_at is None and count >= thresholds.warning`.
  2. Use `>=`, not `==`: if a director lowers the threshold mid-semester, `==` would silently
     skip students who are already past it.

---
### Step 76: `should_prompt`
- **Full File Path:** `marsad/backend/app/features/absence_automation/state_machine.py`
- **Category:** Automation
- **Dependencies:** Step 72.
- **Simple Explanation:** Decides whether to ask the instructor "drop this student?". It asks at
  the drop threshold, and again `re_ask_interval` absences after each "No". It never asks for a
  student who is already dropped, or while a prompt is still waiting.
- **Input / Output:**
  - **Inputs:** `count`, `thresholds`, `state`, and the keyword `has_open_prompt`.
  - **Outputs:** `bool`.
- **Implementation Goal & Logic Flow:**
  1. If `dropped_at` is set or a prompt is open, return False.
  2. If there has never been a "No", return `count >= drop`.
  3. Otherwise return `count - count_at_last_no >= re_ask`.
  4. Check: with drop = 6 and re-ask = 1, after a No at 6, absence 7 prompts again.

---
### Step 77: `_instructor_for`
- **Full File Path:** `marsad/backend/app/features/absence_automation/state_machine.py`
- **Category:** Automation
- **Dependencies:** Reference models `Instructor` and `InstructorAssignment`.
- **Simple Explanation:** Finds the instructor of the student's **own** section. That is who the
  notice is about, not whoever happened to run the session.
- **Input / Output:**
  - **Inputs:** `session`, `section_id`.
  - **Outputs:** `Instructor | None`.
- **Implementation Goal & Logic Flow:**
  1. Join `Instructor` to `InstructorAssignment` on the section, with `LIMIT 1`.

---
### Step 78: `run_for_absence` (the state machine)
- **Full File Path:** `marsad/backend/app/features/absence_automation/state_machine.py`
- **Category:** Automation
- **Dependencies:** Steps 66, 69, 72–77.
- **Simple Explanation:** Runs once for each absence that has just become **final**. It counts the
  student's absences, then:
  - sends the warning letter (once ever);
  - opens a drop prompt for the instructor if the rules say so.
  
  The notices are only *queued* here, inside the caller's transaction. They are sent after the
  commit (Step 71).
- **Input / Output:**
  - **Inputs:** `session` and the keyword `student_id`, `course_id`, `semester_id`,
    `section_id` and `now`.
  - **Outputs:** `AutomationOutcome`.
- **Implementation Goal & Logic Flow:**
  1. `count = final_absence_count(...)`. If it is 0, return an empty outcome.
  2. `state = _state_row(...)` (locked). If the student is already dropped, return, because
     dropped students stop being tracked.
  3. Load the thresholds, the student, the course and the section's instructor.
  4. If `should_warn`:
     1. set `warning_sent_at = now`;
     2. `queue(ABSENCE_WARNING)` to the student, with
        `scope = f"{student}:{course}:{semester}"`;
     3. do the same to the instructor, if there is one; otherwise log a warning (with no
        personal data).
     
     The student is part of the scope even for the instructor's copy. Otherwise only the first
     student to reach the threshold in a course would ever be reported.
  5. Find any open prompt (`PENDING` or `SIS_FAILED`) for this student, course and semester.
  6. If `should_prompt`, add a `DropDecisionPrompt(PENDING, absence_count=count)`, `flush`, and
     store it on the outcome.
  7. Never email a prompt. It is published live by the caller (Step 83).
  8. Check (`tests/test_absence_automation.py::test_the_specs_worked_example`): the worked
     example above, absence by absence.

---
### Step 79: `run_for_session`
- **Full File Path:** `marsad/backend/app/features/absence_automation/state_machine.py`
- **Category:** Automation
- **Dependencies:** Step 78.
- **Simple Explanation:** After an instructor finalizes a lecture, this runs the state machine
  once for every absence that the finalize created.
- **Input / Output:**
  - **Inputs:** `session`, `attendance: AttendanceSession`, and the keyword `now`.
  - **Outputs:** `list[AutomationOutcome]`.
- **Implementation Goal & Logic Flow:**
  1. Select `(student_id, section_id, semester_id)` for the session's `ABSENT` rows, joined to
     `CourseSection`.
  2. Call `run_for_absence` for each, with the session's `course_id`.

---
### Step 80: `mark_dropped_locally` and `prompt_message`
- **Full File Path:** `marsad/backend/app/features/absence_automation/state_machine.py`
- **Category:** Automation
- **Dependencies:** Steps 66, 74.
- **Simple Explanation:**
  - `mark_dropped_locally` is applied **only after the SIS has accepted a drop**. It marks the
    local enrollment dropped and stops tracking the student.
  - `prompt_message` is the in-platform prompt text.
- **Input / Output:**
  - **Inputs:** `session` and the keyword `student_id`, `course_id`, `semester_id`,
    `section_id` and `now`.
  - **Outputs:** None. The rows are updated and flushed.
- **Implementation Goal & Logic Flow:**
  1. Set the matching `SectionEnrollment` to `status = DROPPED` and `dropped_at = now`.
  2. Set `state.dropped_at = now` (through `_state_row`).
  3. `flush`.

---
### Step 81: `DecisionResult`, `_prompt_context`, `decide_yes`
- **Full File Path:** `marsad/backend/app/features/absence_automation/decisions.py`
- **Category:** Automation
- **Dependencies:** Step 80. The SIS client (`SISRosterWriter.drop_enrollment`, `SISError`),
  `ManualOverrideLog`, `Principal`.
- **Simple Explanation:** The instructor answers **Yes** to "drop this student?". This is the only
  place where Mrsad writes to the SIS, and the order is fixed:
  1. **the SIS first**;
  2. then Mrsad;
  3. then the audit log.
  
  If the SIS refuses, **nothing local changes**, the prompt becomes `sis_failed`, and the
  instructor sees the error and can retry. The SIS call is idempotent, so retrying is safe.
- **Input / Output:**
  - **Inputs:** `session`, `sis_client`, `prompt`, `principal`, and the keyword `reason` and
    `now`.
  - **Outputs:** `DecisionResult(prompt, dropped=True, queued=[])`. On SIS failure it raises
    `APIError` 502 `sis_drop_failed`.
- **Implementation Goal & Logic Flow:**
  1. `_prompt_context` loads the student, the course and the section, or raises 404.
  2. Call `sis_client.drop_enrollment(section.sis_section_id, student.sis_student_id,
     acting_user_token=principal.token)`. The SIS authorizes the drop itself.
  3. On `SISError`:
     1. set `status = SIS_FAILED` and `last_error = str(exc)`;
     2. `flush` and `commit`, so the failure is recorded;
     3. log the prompt id only;
     4. raise 502.
  4. On success:
     1. `mark_dropped_locally(...)`;
     2. set `status = YES`, `decided_by`, `decided_at` and `reason`, and clear `last_error`;
     3. add a `ManualOverrideLog("drop_enrollment", details={..., "order":
        "sis_first_then_mrsad"})`;
     4. `flush`.
  5. Note: this function commits on the failure path but leaves the commit to the caller on
     success. That is deliberate and recorded as R4 in `docs/ARCHITECTURE_REFACTOR.md`; do not
     "tidy" it.
  6. Check (`tests/test_api_automation.py::test_when_the_sis_refuses_nothing_changes_in_mrsad`):
     the local enrollment is unchanged and the prompt is `sis_failed`.

---
### Step 82: `decide_no`
- **Full File Path:** `marsad/backend/app/features/absence_automation/decisions.py`
- **Category:** Automation
- **Dependencies:** Steps 66, 69, 81 (`_prompt_context`).
- **Simple Explanation:** The instructor answers **No**:
  - keep the student;
  - send them a reminder by email and WhatsApp;
  - record the count at this "No", so the next prompt fires `re_ask_interval` absences later.
- **Input / Output:**
  - **Inputs:** `session`, `prompt`, `principal`, and the keyword `reason` and `now`.
  - **Outputs:** `DecisionResult(prompt, dropped=False, queued=[...])`.
- **Implementation Goal & Logic Flow:**
  1. Set the prompt's `status = NO`, `decided_by`, `decided_at` and `reason`.
  2. Set `state.count_at_last_no = prompt.absence_count`.
  3. `queue(DROP_REMINDER)` to the student with `scope = str(prompt.id)`. Answering a later
     prompt sends another reminder; answering the same prompt twice does not.
  4. Add a `ManualOverrideLog("drop_declined")` and `flush`.

---
### Step 83: `open_prompts_for`, `prompt_for`, `publish_prompt`
- **Full File Path:** `marsad/backend/app/features/absence_automation/decisions.py`
- **Category:** Automation
- **Dependencies:** Step 45. Also `visible_sections` and `EventHub`.
- **Simple Explanation:**
  - `open_prompts_for` lists the prompts waiting on this instructor (or every prompt in a
    director's university), including ones whose SIS drop failed.
  - `prompt_for` loads one prompt the user may answer.
  - `publish_prompt` sends the live alert. A drop prompt is a live alert **plus** a dashboard
    item, and **never** an email.
- **Input / Output:**
  - **Inputs:** `session`, `principal`, `prompt_id`; `hub`, `prompt`, `university_id`.
  - **Outputs:**
    - `open_prompts_for` returns a list of prompts;
    - `prompt_for` returns a prompt, or raises 404 / 409 `already_decided`;
    - `publish_prompt` publishes a `drop_prompt.created` event.
- **Implementation Goal & Logic Flow:**
  1. Restrict both queries to sections in `visible_sections(principal)`. Open means
     `PENDING` or `SIS_FAILED`.
  2. `prompt_for` refuses prompts already answered `YES` or `NO`.
  3. `publish_prompt` calls `hub.publish(Event("drop_prompt.created", {prompt_id, student_id,
     course_id, absence_count}, section_ids={section}, university_id))`.

---
### Step 84: Automation endpoints (`get_config`, `set_config`, `list_prompts`, `decide`)
- **Full File Path:** `marsad/backend/app/features/absence_automation/routes.py`
- **Category:** Automation
- **Dependencies:** Steps 71, 72, 81–83.
- **Simple Explanation:** The HTTP side of the automation:
  - read and set a course's thresholds;
  - list the open prompts;
  - answer one prompt.
  
  The answer is committed first, its reminder is sent afterwards, and the dashboard is told
  through a `drop_prompt.decided` event.
- **Input / Output:**
  - **Inputs:**
    - `GET/PUT /courses/{id}/automation-config`;
    - `GET /drop-prompts`;
    - `POST /drop-prompts/{id}/decision` with `{decision: "yes"|"no", reason}`.
  - **Outputs:** `DropDecisionResponse(prompt, dropped, notifications_queued)`. A Yes that the SIS
    refuses returns 502.
- **Implementation Goal & Logic Flow:**
  1. `decide`:
     1. `prompt_for`;
     2. call `decide_yes` with `app.state.sis_client`, or `decide_no`;
     3. `commit_and_deliver(result.queued, background=...)`;
     4. publish `drop_prompt.decided`.
  2. Check (`tests/test_api_automation.py`).

---

# Part J — Live attendance
A camera frame becomes, in order:
1. faces and vectors (in the worker);
2. a roster search per face;
3. accept, review or reject, with the twin rule applied;
4. a K-of-T count;
5. a stored mark, or a suggestion.

Nothing the camera does is final. The instructor reviews it and clicks Finalize, which is when
absences come into existence.

---
### Step 85: AI and human marks (`instructor_actor`, `mark_present_by_ai`, `confirm_ai_mark`, `set_record`)
- **Full File Path:** `marsad/backend/app/features/attendance/service.py`
- **Category:** AI
- **Dependencies:** Step 45. Also `session_roster` / `roster_section_for` (attendance sessions),
  `ManualOverrideLog`.
- **Simple Explanation:** These are the three ways an attendance record is written. Each records
  plainly who said what:
  - **The AI marks a student present.** The record says `marked_by="ai"`, carries the model's
    confidence, and starts `unreviewed`.
  - **The instructor agrees with an AI mark.** It stays `marked_by="ai"` (a human agreeing is
    not a human observation), but `review_status` becomes `confirmed`.
  - **The instructor sets a record by hand.** It becomes `marked_by="instructor:<id>"` with
    `overridden`, **drops the AI's confidence** (it described a mark that no longer exists), and
    is always written to the audit log with what it replaced.
- **Input / Output:**
  - **Inputs:** `session`, `attendance` and keyword arguments: `student_id`, `section_id`,
    `confidence`, `status`, `reason`, `now`. The human paths also take `principal`.
  - **Outputs:**
    - `mark_present_by_ai` returns the new `Attendance`, or `None` if the student already has a
      record;
    - `confirm_ai_mark` returns the record, or raises 404;
    - `set_record` returns the record, or raises 404 `not_on_roster`;
    - `instructor_actor(principal)` returns `"instructor:<sis_user_id>"`.
- **Implementation Goal & Logic Flow:**
  1. `mark_present_by_ai`:
     1. if a record exists for this session and student, return `None`. The instructor got
        there first.
     2. otherwise add `Attendance(status=PRESENT, confidence=..., marked_by="ai",
        review_status=UNREVIEWED)` and `flush`.
  2. `confirm_ai_mark`: load the record and set `review_status = CONFIRMED`.
  3. `set_record`:
     1. find the student's section in this session; refuse if they are not on the roster;
     2. capture the previous record as `{status, marked_by, confidence, review_status}`;
     3. create or update the record with `marked_by = instructor_actor`, `OVERRIDDEN`,
        `confidence = None` and the new time;
     4. add `ManualOverrideLog("attendance_override", details={from, to, ...})`.
  4. Check (`tests/test_api_attendance.py`):
     - `test_confirming_keeps_the_mark_attributed_to_the_ai`;
     - `test_overriding_an_ai_mark_records_what_it_replaced`.

---
### Step 86: `finalize_session`
- **Full File Path:** `marsad/backend/app/features/attendance/service.py`
- **Category:** AI / Automation
- **Dependencies:** Step 85. Also `end_session` and `session_roster`.
- **Simple Explanation:** The instructor's Finalize is **the moment an absence starts to exist**.
  Everyone on the roster without a record becomes `absent`. The absence is attributed to the
  instructor, not to the AI, because the AI only ever observed who it *did* see.
- **Input / Output:**
  - **Inputs:** `session`, `attendance`, `principal`, and the keyword `now`.
  - **Outputs:** `list[Attendance]`, the absences created. The session becomes `FINALIZED`.
- **Implementation Goal & Logic Flow:**
  1. Refuse a session that is already finalized (409). End an active session first.
  2. Load the roster and the ids of the students who already have a record.
  3. For every roster student without a record, add `Attendance(ABSENT, confidence=None,
     marked_by=instructor_actor, review_status=CONFIRMED)`.
  4. Set the status to `FINALIZED`, set `finalized_at` and `finalized_by`, then `flush`.
  5. The automation runs next, in the same transaction (Step 97).
  6. Check (`tests/test_api_attendance.py::test_finalize_writes_the_absences`).

---
### Step 87: Live session state (`Suggestion`, `TwinCandidate`, `LiveSession`)
- **Full File Path:** `marsad/backend/app/features/attendance/live_state.py`
- **Category:** AI
- **Dependencies:** Steps 8 (`Thresholds`), 17 (`AttendanceTracker`).
- **Simple Explanation:** The in-memory state of one running session, kept in the API process:
  - the K-of-T tracker;
  - the roster, with each student's own section, so a mark lands under the right one;
  - their names;
  - the borderline matches (suggestions) waiting for the instructor.
  
  It is **deliberately not saved**. Saving it would mean writing half-formed AI guesses to the
  database. A restart costs a few seconds of re-counting.
- **Input / Output:**
  - **Inputs:**
    - `LiveSession(session_id, university_id, section_ids, tracker, sections_by_student,
      names)`;
    - `note_suggestion(student_id, similarity, now, *, twin=None)`;
    - `resolve_suggestion(student_id)`.
  - **Outputs:**
    - `roster_ids()` returns `list[UUID]`;
    - `note_suggestion` returns the new or updated `Suggestion`;
    - counters `cameras`, `frames_processed` and `faces_seen`.
- **Implementation Goal & Logic Flow:**
  1. `Suggestion(student_id, name, similarity, first_seen, last_seen, sightings=1, twin=None)`.
     `TwinCandidate(student_id, name, similarity)` is the other twin.
  2. `note_suggestion`:
     - for a new student, create the suggestion, with the name looked up or `"unknown"`;
     - otherwise update `last_seen`, add 1 to `sightings`, keep the **highest** similarity
       (that is what the instructor is shown), and replace the twin if a new one is given.
  3. `resolve_suggestion` removes it.

---
### Step 88: `LiveSessionRegistry`
- **Full File Path:** `marsad/backend/app/features/attendance/live_state.py`
- **Category:** AI
- **Dependencies:** Steps 17, 87.
- **Simple Explanation:** Every attendance session currently taking frames, keyed by session id.
  Reopening a session (a second camera, or a page reload) keeps the counts already built up.
- **Input / Output:**
  - **Inputs:** `open(session_id=, university_id=, section_ids=, sections_by_student=, names=,
    already_present=, thresholds=, confirm_k=, window_seconds=)`, `get(id)`, `close(id)`.
  - **Outputs:** `LiveSession`, or `None`. `len()` gives the number of open sessions.
- **Implementation Goal & Logic Flow:**
  1. In `open`, if the session already exists, refresh its roster and names and return it.
  2. Otherwise create a `LiveSession` with a new `AttendanceTracker(thresholds, confirm_k,
     window_seconds, already_present=...)`. Students who already have a record are never
     counted again.
  3. The application keeps one registry, on `app.state.live_sessions`.

---
### Step 89: `thresholds_from` and `FrameResult`
- **Full File Path:** `marsad/backend/app/features/attendance/live.py`
- **Category:** ML
- **Dependencies:** Steps 8, 43.
- **Simple Explanation:**
  - `thresholds_from` builds the matcher's `Thresholds` from the settings.
  - `FrameResult` summarises one frame: how many faces, who was marked, who was suggested, and
    how many faces matched nobody (usually the instructor, or someone passing by).
- **Input / Output:**
  - **Inputs:** `Settings`.
  - **Outputs:**
    - `Thresholds(accept=match_accept, review=match_review, margin=match_margin)`;
    - `FrameResult(faces, marked, suggested, unmatched)`.
- **Implementation Goal & Logic Flow:**
  1. Write a plain constructor call and a frozen dataclass.

---
### Step 90: `_record_mark`
- **Full File Path:** `marsad/backend/app/features/attendance/live.py`
- **Category:** AI
- **Dependencies:** Steps 85, 87. Also `EventHub`.
- **Simple Explanation:** Saves an AI mark and announces it, **in that order**. A client that
  reacts to the announcement by reloading always finds the row it was told about.
- **Input / Output:**
  - **Inputs:** `session`, `attendance`, `live`, `sighting`, and the keyword `hub` and `now`.
  - **Outputs:** `bool`, true when a mark was stored. As side effects it commits and publishes
    `attendance.marked`.
- **Implementation Goal & Logic Flow:**
  1. Look up the student's section. If the student was dropped since the session opened, call
     `tracker.mark_externally` (stop counting them) and return False.
  2. Call `mark_present_by_ai(... confidence=sighting.confidence or sighting.similarity)`. If
     it returns `None`, an instructor marked them while the camera was counting: call
     `mark_externally` and return False.
  3. `commit`, then `live.resolve_suggestion(student)`.
  4. Publish `attendance.marked` with session, student, name, section, confidence, `marked_by`,
     `review_status` and time, scoped to the session's sections and university.

---
### Step 91: `_publish_suggestion`
- **Full File Path:** `marsad/backend/app/features/attendance/live.py`
- **Category:** AI
- **Dependencies:** Step 87.
- **Simple Explanation:** A borderline match becomes a live suggestion on the instructor's
  screen. It is **never** a mark on its own. For a confirmed twin, the payload also names the
  other twin, so the instructor can choose.
- **Input / Output:**
  - **Inputs:** `live`, `sighting`, and the keyword `hub`, `now` and `twin=(id, similarity) |
    None`.
  - **Outputs:** None. Publishes `attendance.suggestion`.
- **Implementation Goal & Logic Flow:**
  1. `suggestion = live.note_suggestion(...)`.
  2. Build the payload: session, student, name, best similarity, sightings and time.
  3. Add a `twin` object **only** for a twin suggestion, so every other payload stays exactly as
     before.
  4. Publish.

---
### Step 92: `process_frame`
- **Full File Path:** `marsad/backend/app/features/attendance/live.py`
- **Category:** AI / ML
- **Dependencies:** Steps 9, 17, 54, 57, 89, 90, 91.
- **Simple Explanation:** Handles one frame's faces from start to end. For each face vector:
  1. search **this session's roster only**, because a student cannot be marked present in a
     class they are not enrolled in;
  2. decide;
  3. apply the twin rule;
  4. feed the tracker;
  5. act on the result: store a mark, publish a suggestion, or count an unmatched face.
- **Input / Output:**
  - **Inputs:** `session`, and the keyword `attendance`, `live`, `embeddings`, `settings`,
    `model_version`, `hub` and `now`.
  - **Outputs:** `FrameResult`.
- **Implementation Goal & Logic Flow:**
  1. `thresholds = thresholds_from(settings)`.
  2. For each embedding:
     1. `candidates = best_per_student(university, model_version, embedding,
        student_ids=live.roster_ids(), limit=2, combine=settings.match_combine)`. `limit=2`
        because the decision only needs the best and the runner-up.
     2. `decision, twin = guard_confirmed_twins(session, decide(candidates, thresholds),
        candidates, margin=settings.twin_review_margin)`.
     3. `sighting = live.tracker.observe_decision(decision, now=now)`.
     4. `marked` → `_record_mark`; `suggested` → `_publish_suggestion`; `ignored` → add 1 to
        `unmatched`.
  3. Update `frames_processed` and `faces_seen`, and return the `FrameResult`.
  4. Check (`tests/test_api_attendance.py`):
     - `test_three_confirmations_mark_a_student_present`;
     - `test_one_frame_marks_nobody`;
     - `test_a_student_not_on_this_roster_is_never_marked`.

---
### Step 93: `publish_session_state`
- **Full File Path:** `marsad/backend/app/features/attendance/live.py`
- **Category:** AI
- **Dependencies:** `EventHub`.
- **Simple Explanation:** Tells every dashboard watching a session its current status and
  present count, for example when it ends or is finalized.
- **Input / Output:**
  - **Inputs:** `hub`, `attendance`, and the keyword `present` and `now`.
  - **Outputs:** Publishes `attendance.session_state`.
- **Implementation Goal & Logic Flow:**
  1. Publish `{session_id, status, present, at}`, scoped to the session's sections and
     university.

---
### Step 94: `_open_live`
- **Full File Path:** `marsad/backend/app/features/attendance/camera.py`
- **Category:** AI
- **Dependencies:** Steps 88, 89. Also `session_roster` and `records_for`.
- **Simple Explanation:** When a camera connects to a session, this opens (or reuses) its live
  state, seeded with the roster and with the students who already have a record.
- **Input / Output:**
  - **Inputs:** `session`, `attendance`, `settings`, `registry`.
  - **Outputs:** The `LiveSession`.
- **Implementation Goal & Logic Flow:**
  1. Load the roster and the existing records.
  2. Call `registry.open(...)` with `sections_by_student`, `names`, `already_present`,
     `thresholds_from(settings)`, `settings.confirm_k` and `settings.confirm_window_seconds`.

---
### Step 95: `_stream` (the attendance camera loop)
- **Full File Path:** `marsad/backend/app/features/attendance/camera.py`
- **Category:** Computer Vision / AI
- **Dependencies:** Steps 50/53 (`embed_photos`), 92, 94. Also `MAX_FRAME_BYTES` and
  `_is_close_request`.
- **Simple Explanation:** The loop behind `/ws/camera` for a lecture. It takes **one frame at a
  time**: receive a JPEG, embed its faces, process them, and send an acknowledgement. The
  browser sends the next frame only after the acknowledgement, so a slow CPU lowers the frame
  rate instead of building a queue of stale frames.
- **Input / Output:**
  - **Inputs:** `websocket`, and the keyword `sessionmaker`, `attendance_id`, `live`, `pool`,
    `settings`, `hub` and `model_version`.
  - **Outputs:** For each frame, a JSON acknowledgement:
    `{"type": "ack", "processed": true, "faces", "marked", "suggested", "unmatched"}`. It
    returns when the socket closes or the session stops.
- **Implementation Goal & Logic Flow:**
  1. Loop on `websocket.receive()`. Stop on a disconnect. Ignore text that is not a close
     request.
  2. Refuse an oversized frame with an ack whose `error` is `frame_too_large`, keeping the
     socket open.
  3. `now = datetime.now(UTC)`, then `photos = await pool.embed_photos([payload])`. If the
     model is unavailable, send an error message and stop.
  4. In a new database session, reload the `AttendanceSession`. If it is no longer `ACTIVE`,
     send `{"type": "session_closed"}` and stop.
  5. Call `process_frame(...)` and send the ack.
  6. Check (`tests/test_ws_and_ticker.py`):
     - `test_a_frame_is_acknowledged_so_the_client_paces_itself`;
     - `test_an_oversized_frame_is_refused_without_closing_the_socket`.

---
### Step 96: Instructor review endpoints (`_live_state` / `live_state`, `override`, `decide_suggestion`, `confirm`)
- **Full File Path:** `marsad/backend/app/features/attendance/routes.py`
- **Category:** AI
- **Dependencies:** Steps 85, 87, 88.
- **Simple Explanation:** The human-in-the-loop controls of live attendance:
  - see the roster, the marks, the waiting suggestions and who has not been seen yet;
  - override any record;
  - accept or dismiss a suggestion;
  - confirm an AI mark.
  
  Each action also updates the camera's tracker, so the camera and the instructor agree. A
  student the instructor marks absent can be counted again; one marked present stops being
  counted.
- **Input / Output:**
  - **Inputs:**
    - `GET /sessions/{id}/live`;
    - `PATCH /sessions/{id}/records/{student}` with `{status, reason}`;
    - `POST /sessions/{id}/suggestions/{student}` with `{decision: confirm|dismiss}`;
    - `POST /sessions/{id}/records/{student}/confirm`.
  - **Outputs:** `LiveSessionResponse(session, roster, records, suggestions, not_yet_seen,
    cameras, frames_processed)` or `AttendanceRecordResponse`.
- **Implementation Goal & Logic Flow:**
  1. `_live_state`:
     1. load the roster and records;
     2. refresh the live roster from the database, so a student who dropped can no longer be
        marked;
     3. list the suggestions for students without a record, with their twin when present;
     4. `not_yet_seen` = roster minus records.
  2. `override`:
     1. refuse a finalized session (409);
     2. `set_record` and commit;
     3. then `tracker.mark_externally` for present, or `unmark_externally` otherwise, and
        `resolve_suggestion`.
  3. `decide_suggestion`:
     1. on `confirm`, call `set_record(PRESENT, reason="confirmed a borderline match")` and
        commit;
     2. always `resolve_suggestion`, and `mark_externally` on confirm.
  4. `confirm`: `confirm_ai_mark` and commit.
  5. Check (`tests/test_api_attendance.py`):
     - `test_a_student_the_instructor_marked_absent_is_not_re_marked_immediately`;
     - `test_every_override_is_logged`.

---
### Step 97: The Finalize endpoint (`finalize`)
- **Full File Path:** `marsad/backend/app/features/attendance/routes.py`
- **Category:** Automation
- **Dependencies:** Steps 71, 79, 83 (`publish_prompt`, through `_publish_prompt`), 86, 88, 93.
- **Simple Explanation:** Where AI attendance hands over to the automation:
  1. write the absences;
  2. run the §4.6 state machine for each one, **in the same transaction**, so an absence and the
     decision it triggers cannot disagree;
  3. commit;
  4. send the notices after the response;
  5. announce any new drop prompt live;
  6. close the live state.
- **Input / Output:**
  - **Inputs:** `POST /sessions/{id}/finalize`.
  - **Outputs:** `FinalizeResponse(session_id, present, absent, finalized_at)`.
- **Implementation Goal & Logic Flow:**
  1. `absences = finalize_session(...)`.
  2. `outcomes = absence_automation.run_for_session(session, attendance, now=now)`.
  3. `commit_and_deliver(all outcome.queued, background=background)`. A mail server being down
     must never roll back an absence.
  4. Publish a prompt event for each outcome with `prompt_created`.
  5. `registry.close(id)`, then `publish_session_state(...)`.
  6. Check (`tests/test_api_automation.py::test_finalizing_a_session_runs_the_automation`).

---
### Step 98: `end_overdue_sessions` (scheduled job)
- **Full File Path:** `marsad/backend/app/features/attendance/jobs.py`
- **Category:** Automation
- **Dependencies:** Steps 88, 93. Also `end_session` and `present_count`.
- **Simple Explanation:** A class the instructor forgot to end must not keep recording people
  walking past the camera. This job ends every active session whose scheduled end has passed.
  It **decides nothing**: finalizing remains the instructor's act.
- **Input / Output:**
  - **Inputs:** `session`, and the keyword `hub`, `registry` and `now`.
  - **Outputs:** `list[AttendanceSession]`, the sessions it ended.
- **Implementation Goal & Logic Flow:**
  1. Select the `ACTIVE` sessions with `end_time <= now`, using
     `.with_for_update(skip_locked=True)`, so two ticks (or a tick racing the End button)
     cannot both apply it.
  2. Call `end_session` on each, then commit once.
  3. For each one: `registry.close`, `publish_session_state`, and log the session id.
  4. Check (`tests/test_ws_and_ticker.py`):
     - `test_the_ticker_never_applies_the_transition_twice`;
     - `test_the_ticker_never_finalizes_anything`.

---

# Part K — Exam lifecycle and live exam state
An exam has three phases:
1. **pre-attendance** (the grace window): cameras recognise arrivals and anchor seats;
2. **monitoring**: the per-seat checks run;
3. **ended**.

This part builds the state and the transitions. The frame path itself comes in Part M, after
the evidence clips (Part L) that it calls into.

---
### Step 99: Live exam state (`CameraView`, `LiveExam`, `LiveExamRegistry`)
- **Full File Path:** `marsad/backend/app/features/proctoring/live_state.py`
- **Category:** Computer Vision / AI
- **Dependencies:** Steps 5 (`Durations`), 22 (`PersonTracker`), 25 (`SeatMap`), 30
  (`ProctoringWatcher`).
- **Simple Explanation:** One entry per running exam, held in memory:
  - **Each camera** gets its own seat map and person tracker, because a seat is a position in
    one camera's picture.
  - **The watcher is shared across all cameras** in the exam. That is what merges duplicate
    sightings: a phone seen by the front and the back camera is one condition about one
    student, not two.
  - The live state also remembers who has already been recognised, so the roster search
    shrinks as the room fills.
- **Input / Output:**
  - **Inputs:**
    - `LiveExam(exam_id, university_id, section_ids, watcher, sections_by_student, names,
      recognised=set())`;
    - `view(camera_id, label="")`;
    - `LiveExamRegistry.open(exam_id=, university_id=, section_ids=, sections_by_student=,
      names=, recognised=, durations=)`.
  - **Outputs:**
    - `view` returns a `CameraView(camera_id, label, seats, tracker, frames)`, creating it on
      first use;
    - `roster_ids()`;
    - `unrecognised()` returns the roster minus those already recognised;
    - the registry offers `get`, `open`, `close` (which returns the closed exam) and `len`.
- **Implementation Goal & Logic Flow:**
  1. `view()` creates a `SeatMap(camera_id)` and a `PersonTracker()` the first time a camera
     appears.
  2. `open` refreshes the roster of an existing entry, or creates one with
     `ProctoringWatcher(durations)`.
  3. Like attendance, it is not persisted: half-observed conditions are not evidence.

---
### Step 100: `durations_from` and `ExamFrameResult`
- **Full File Path:** `marsad/backend/app/features/proctoring/live.py`
- **Category:** AI
- **Dependencies:** Steps 5, 43.
- **Simple Explanation:**
  - `durations_from` builds the watcher's `Durations` from the settings.
  - `ExamFrameResult` summarises one exam frame: counts of faces, people and phones, who
    arrived, and how many events opened, closed or are pending.
- **Input / Output:**
  - **Inputs:** `Settings`.
  - **Outputs:**
    - `Durations(face_not_visible, multiple_persons, phone_detected, cooldown)`;
    - `ExamFrameResult(faces, people, phones, arrived=[], events_opened=0, events_closed=0,
      pending=0)`.
- **Implementation Goal & Logic Flow:**
  1. Map the four `proctor_*` settings to the four fields.
  2. Write a frozen dataclass.

---
### Step 101: Exam start and arrivals (`RosterEntry`, `exam_roster`, `start_exam`, `grace_closes_at`, `record_recognition`)
- **Full File Path:** `marsad/backend/app/features/proctoring/lifecycle.py`
- **Category:** AI
- **Dependencies:** Step 45 (`ExamSession`, `ExamPreAttendance`). Also `visible_sections`.
- **Simple Explanation:**
  - **`start_exam`** opens an exam over one or more sections, and writes a `pending` register
    row for every student straight away. "Who has not arrived?" is then answerable at any
    moment. A student enrolled in two of the exam's sections is refused by name, because their
    result could not be attributed to one course.
  - **`record_recognition`** is how the camera writes an arrival. The **first** recognition sets
    the arrival time and confidence; later ones are ignored. The row stays `pending`, because
    nobody is "present" until the grace window closes.
- **Input / Output:**
  - **Inputs:**
    - `start_exam(session, principal, *, section_ids, duration_minutes, grace_minutes, now)`;
    - `record_recognition(session, exam, *, student_id, confidence, now)`.
  - **Outputs:**
    - `start_exam` returns an `ExamSession` in status `PRE_ATTENDANCE`;
    - `record_recognition` returns the row only on the first sighting, otherwise `None`;
    - `exam_roster` returns `list[RosterEntry]`;
    - `grace_closes_at` returns `start_time + grace_minutes`.
- **Implementation Goal & Logic Flow:**
  1. `start_exam`:
     1. refuse an empty section list, or any section the caller cannot see;
     2. create the exam with the sections de-duplicated (order kept), and `flush`;
     3. load `exam_roster`; if any student appears twice, raise 422
        `student_in_two_sections` naming them;
     4. add one `ExamPreAttendance(status=PENDING)` per student.
  2. `record_recognition`: load the row; if it is missing or already detected, return `None`;
     otherwise set `first_detected_at = now` and `confidence`, then `flush`.
  3. Check (`tests/test_api_exams.py`):
     - `test_a_recognised_student_is_an_arrival_not_yet_a_verdict`;
     - `test_the_first_recognition_wins`.

---
### Step 102: Settling and ending (`GraceResult`, `close_grace_window`, `end_exam`, `pre_attendance_counts`, `instructor_for_section`)
- **Full File Path:** `marsad/backend/app/features/proctoring/lifecycle.py`
- **Category:** AI / Automation
- **Dependencies:** Step 101.
- **Simple Explanation:**
  - **`close_grace_window`** settles the register: students who were recognised become
    present, and everyone else absent. For an exam this is done by the clock, not by a person,
    because the spec says the grace window decides. It is the moment an exam absence starts to
    exist.
  - **`end_exam`** stops monitoring. If the exam is ended during the grace window, the register
    is settled first, so nobody sits in `pending` for ever.
- **Input / Output:**
  - **Inputs:** `session`, `exam`, and the keyword `now`.
  - **Outputs:**
    - `close_grace_window` returns `GraceResult(exam, present: list[id], absent:
      list[ExamPreAttendance])`;
    - `end_exam` returns the exam, now `ENDED`;
    - `pre_attendance_counts` returns `{"present", "absent", "pending"}` counts;
    - `instructor_for_section` returns `Instructor | None`.
- **Implementation Goal & Logic Flow:**
  1. `close_grace_window`:
     1. refuse unless the status is `PRE_ATTENDANCE` (409);
     2. lock the register rows (`with_for_update`);
     3. set each row to `PRESENT` if it has `first_detected_at`, otherwise `ABSENT`;
     4. set `status = MONITORING` and `pre_attendance_closed_at = now`, then `flush`;
     5. log the counts only.
  2. `end_exam`:
     1. refuse an exam that has already ended;
     2. close the grace window if it is still open;
     3. set `status = ENDED` and `ended_at = now`.
  3. Check (`tests/test_api_exams.py`):
     - `test_the_grace_window_settles_the_register`;
     - `test_ending_during_the_grace_window_still_settles_the_register`.

---
### Step 103: Exam absences (`AbsenceFallout`, `_exam_date`, `handle_absences`, `run_automation_for`, `_semester_of`)
- **Full File Path:** `marsad/backend/app/features/proctoring/absences.py`
- **Category:** Automation
- **Dependencies:** Steps 66, 69, 78, 102.
- **Simple Explanation:** What happens to a student who misses an exam. Two separate things, both
  required:
  1. **An exam-absence notice, straight away**, by email and WhatsApp, to the student and to
     *that student's own* instructor. In a combined exam hall the instructor is found per
     student, never "whoever is invigilating".
  2. **The §4.6 automation**, because an exam absence counts like any other. It moves the
     student towards the warning letter and the drop prompt.
  
  There is no second notification path: everything goes through the same outbox (Part H).
- **Input / Output:**
  - **Inputs:** `session`, `exam`, `absent: list[ExamPreAttendance]`, and the keyword `now`.
  - **Outputs:** `AbsenceFallout(notified, queued, automation)`. `queued` includes any warning
    letters the automation decided on, so the same caller delivers them.
- **Implementation Goal & Logic Flow:**
  1. For each absent row:
     1. load the student and the course;
     2. `scope = f"{exam.id}:{student.id}"`, so retrying can never send the notice twice;
     3. queue `EXAM_ABSENCE` to the student;
     4. find `instructor_for_section(row.section_id)` and queue to them, or log a warning with
        no personal data;
     5. set `row.notified_at = now`.
  2. `flush`, then `run_automation_for`: for each row, find the section's semester
     (`_semester_of`) and call `run_for_absence`.
  3. Add each outcome's `queued` items to `fallout.queued`. Leaving them out once left a letter
     owed and never sent (D-EXAM-3).
  4. Check (`tests/test_api_exams.py`):
     - `test_every_absent_student_is_notified_on_both_channels`;
     - `test_an_exam_absence_can_trigger_the_warning_letter`.

---
### Step 104: Event review (`events_for`, `review_event`)
- **Full File Path:** `marsad/backend/app/features/proctoring/events.py` (re-exported by
  `proctoring/service.py`)
- **Category:** AI
- **Dependencies:** Step 45.
- **Simple Explanation:** Lists an exam's proctoring events, and lets an instructor **confirm or
  dismiss** one. That is the only act that moves an event out of `unreviewed`. The system never
  says that anybody cheated; it says "look at this", and a person decides.
- **Input / Output:**
  - **Inputs:**
    - `events_for(session, exam, *, unreviewed_only=False)`;
    - `review_event(session, exam, principal, *, event_id, review_status, now)`.
  - **Outputs:**
    - `events_for` returns `list[(ProctoringEvent, student_name | None)]`, newest first;
    - `review_event` returns the updated event. It raises 404 for an unknown event and 422 for
      an attempt to return it to `unreviewed`.
- **Implementation Goal & Logic Flow:**
  1. `events_for`: outer-join `Student`, so events with no student (an unattributed phone) are
     kept, and filter on `UNREVIEWED` when asked.
  2. `review_event`:
     1. load the event within this exam;
     2. refuse `UNREVIEWED`;
     3. set `review_status`, `reviewed_by` and `reviewed_at`, then `flush`.
  3. The route (Step 136) also adjusts how long the event's clip is kept (Step 122).
  4. Check (`tests/test_api_exams.py`):
     - `test_an_event_starts_unreviewed`;
     - `test_an_event_cannot_be_returned_to_unreviewed`.

---

# Part L — Evidence clips (video of each flagged moment)
When a proctoring event fires, the platform keeps a short video of it for the instructor to
judge. The clip runs from about 5 seconds before the condition **began** to about 5 seconds
after it **cleared**, capped at 45 seconds, and is cropped to the student's seat by default.
- The model never decides. The clip is evidence for a person.
- Clips are **never pushed** (no email, no WhatsApp) and never shown to students.

The code depends in one direction: ports → pure rules → buffer → recorder → encoder and
storage → service → worker → runtime → hooks.

---
### Step 105: Clip ports (`Frame`, `Crop`, `EncodedClip`, `ClipError` and subclasses, `FrameBuffer`, `ClipEncoder`, `ClipStorage`)
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/ports.py`
- **Category:** Computer Vision
- **Dependencies:** None.
- **Simple Explanation:** The three small interfaces that the rest of the clip code depends on,
  and the values they exchange. Because the logic depends only on these, storage could move to
  S3 or MinIO by writing one more `ClipStorage`, with nothing else changing.
- **Input / Output:**
  - **Inputs:** None.
  - **Outputs:**
    - **Values:**
      - `Frame(received_at, jpeg)`, with `.size`;
      - `Crop(x, y, width, height)`, in even whole pixels, because H.264 needs even sizes;
      - `EncodedClip(started_at, ended_at, duration_seconds, frames, fps)`.
    - **Errors:**
      - `ClipError`, whose message is shown to the instructor and never carries student data;
      - its subclasses `EncoderUnavailableError`, `ClipEncodingError` and `ClipMissingError`.
    - **Protocols:**
      - `FrameBuffer`: `append`, `covering(start)`, `latest`, `clear`;
      - `ClipEncoder`: `encode(frames, *, start, end, fps, crop, destination) -> EncodedClip`;
      - `ClipStorage`: `new_key`, `save`, `size`, `read(key, start, end)`, `delete`.
- **Implementation Goal & Logic Flow:**
  1. Write the frozen, slotted dataclasses, then the exception tree, then the three `Protocol`s,
     each with a docstring saying what the method promises.

---
### Step 106: `ClipPolicy` and `buffer_horizon`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/window.py`
- **Category:** Computer Vision
- **Dependencies:** Step 43. Also the enum `ClipScope`.
- **Simple Explanation:**
  - `ClipPolicy` holds the clip settings: pre-roll, post-roll, maximum length, frames per
    second, scope (seat or full frame), and the margin around a seat.
  - `buffer_horizon` works out how far back each camera's in-memory buffer must reach. An event
    is created only after its condition has held for its threshold (up to 25 seconds), and its
    clip starts a pre-roll **before** the condition began. So the buffer must hold the
    pre-roll, plus the longest threshold, plus a margin.
- **Input / Output:**
  - **Inputs:** `Settings`; `policy`, and the keyword `longest_persistence` and `margin`.
  - **Outputs:**
    - `ClipPolicy.from_settings(settings)`;
    - `buffer_horizon(...)` returns a `timedelta`.
- **Implementation Goal & Logic Flow:**
  1. `from_settings` maps the `clip_*` settings onto the fields.
  2. `buffer_horizon` returns `pre_roll + timedelta(seconds=longest + margin)`.
  3. Check (`tests/test_clips_logic.py::test_the_buffer_reaches_back_far_enough_for_the_longest_threshold`).

---
### Step 107: `Moment`, `Window`, `window_for`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/window.py`
- **Category:** Computer Vision
- **Dependencies:** Step 106.
- **Simple Explanation:** A *moment* is one event's part in a recording. A *window* is the span of
  time a recording covers:
  - it starts a pre-roll before the earliest moment began;
  - it ends a post-roll after the last moment cleared;
  - it never runs past a hard cap.
  
  While any moment is still going on, the window has no end yet, only its cap.
- **Input / Output:**
  - **Inputs:** `Moment(event_id, event_type, began_at, cleared_at=None)`; `window_for(moments,
    policy)`.
  - **Outputs:** `Window(start, cap, end | None)`. `deadline` is `end` or `cap`, and
    `is_due(now)` is `now >= deadline`.
- **Implementation Goal & Logic Flow:**
  1. Raise if there are no moments.
  2. `start = min(began_at) - pre_roll` and `cap = start + max_length`.
  3. If any moment has not cleared, the window has `end=None`. Otherwise
     `end = min(max(cleared_at) + post_roll, cap)`.
  4. Check (`tests/test_clips_logic.py`):
     - the pre-roll is measured from when the condition began, not when it was confirmed;
     - the hard cap cuts a condition that goes on and on.

---
### Step 108: `can_join`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/window.py`
- **Category:** Computer Vision
- **Dependencies:** Step 107.
- **Simple Explanation:** Overlapping events of the same student on the same camera share one
  clip. A new event joins an open recording only if both of these hold:
  - its own clip would start before the recording stops needing frames;
  - in the merged clip, its post-roll still fits inside the cap. A late event would otherwise be
    cut off at its own beginning, so it gets a clip of its own instead.
- **Input / Output:**
  - **Inputs:** `moments`, `new: Moment`, `policy`.
  - **Outputs:** `bool`.
- **Implementation Goal & Logic Flow:**
  1. If `new.began_at - pre_roll > window_for(moments).deadline`, return False.
  2. `merged = window_for(moments + [new])` and `newest = max(began_at)`.
  3. Return `newest + post_roll <= merged.cap`.
  4. Check (`tests/test_clips_logic.py`):
     - `test_overlapping_events_of_one_student_share_one_clip`;
     - `test_an_event_that_would_be_cut_off_by_the_cap_gets_its_own_clip`.

---
### Step 109: `FramePlan` and `plan_frames`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/window.py`
- **Category:** Computer Vision
- **Dependencies:** None.
- **Simple Explanation:** Camera frames arrive whenever the browser sends them, every 0.2 to
  1 second. A video needs a constant frame rate. This decides which received frame each output
  frame shows, using **sample-and-hold**: each output instant shows the latest frame received
  at or before it. A gap in the feed therefore becomes a held picture, not a jump in time.
- **Input / Output:**
  - **Inputs:** `received: Sequence[datetime]` (in order), and the keyword `start`, `end` and
    `fps`.
  - **Outputs:** `FramePlan(start, end, indices: tuple[int], fps)`, with
    `duration_seconds = len(indices) / fps`.
- **Implementation Goal & Logic Flow:**
  1. Refuse an empty list, `fps < 1`, or times that are out of order.
  2. `first = max(start, received[0])`. A camera that started late cannot supply pre-roll it
     never sent.
  3. `count = max(1, ceil((end - first) / step - 1e-9))`, where `step = 1/fps` seconds.
  4. For `k` in `range(count)`, at the instant `first + k*step`, move a pointer forward while
     the next frame's time is ≤ that instant, and record the pointer.
  5. Return the plan, with `end = first + count*step`.
  6. Check (`tests/test_clips_logic.py`):
     - `test_frames_arriving_irregularly_are_held_on_a_constant_rate`;
     - `test_a_gap_in_the_feed_is_a_held_picture_not_a_jump_in_time`.

---
### Step 110: `marker_seconds`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/window.py`
- **Category:** Computer Vision
- **Dependencies:** None.
- **Simple Explanation:** Where the flagged moment sits in the finished video: the moment the
  condition began, in seconds from frame 0. The player shows a marker there.
- **Input / Output:**
  - **Inputs:** `began_at`, `plan_start`, `duration_seconds`.
  - **Outputs:** `float`, clamped to `[0, duration]` and rounded to milliseconds.
- **Implementation Goal & Logic Flow:**
  1. `offset = (began_at - plan_start).total_seconds()`.
  2. Clamp it, then `round(..., 3)`.

---
### Step 111: `crop_for`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/window.py`
- **Category:** Computer Vision
- **Dependencies:** Step 105 (`Crop`).
- **Simple Explanation:** Crops a clip to the flagged student's seat zone, plus a generous margin
  (50% of the seat's size on each side by default). The crop is clamped to the frame and sized
  in even pixels. When the zone is not a usable rectangle, it returns `None`, and the whole
  frame is recorded instead of an invented crop.
- **Input / Output:**
  - **Inputs:** `zone: Box`, and the keyword `frame_width`, `frame_height` and `margin`.
  - **Outputs:** `Crop | None`.
- **Implementation Goal & Logic Flow:**
  1. Reject a zone with no width or height, or a frame smaller than 2 pixels.
  2. Expand each side by `width*margin` or `height*margin`, then clamp to the frame.
  3. Round x and y down to even numbers, and size the width and height to even numbers that
     stay inside the frame.
  4. Return `None` if the crop is narrower than `MIN_CROP_PIXELS = 16`.
  5. Check (`tests/test_clips_logic.py`):
     - `test_a_zone_crop_adds_a_generous_margin_in_even_pixels`;
     - `test_a_crop_never_leaves_the_frame`.

---
### Step 112: `jpeg_dimensions`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/window.py`
- **Category:** Computer Vision
- **Dependencies:** None.
- **Simple Explanation:** Reads a JPEG's width and height straight from its header, **without
  decoding the image**. This keeps the frame path cheap.
- **Input / Output:**
  - **Inputs:** `data: bytes`.
  - **Outputs:** `(width, height)`, or `None` for anything that is not a well-formed JPEG.
- **Implementation Goal & Logic Flow:**
  1. The data must start with `FF D8`.
  2. Walk the marker segments:
     - skip fill bytes and markers that have no length;
     - at the first start-of-frame marker (`C0`–`CF`, excluding `C4`, `C8` and `CC`), read the
       height at offset +5 and the width at +7, both big-endian;
     - stop with `None` at the start of scan data, or on a malformed length.
  3. Check (`tests/test_clips_logic.py::test_a_jpeg_says_its_size_without_being_decoded`).

---
### Step 113: `Retention` and `purge_after`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/window.py`
- **Category:** Automation
- **Dependencies:** Step 43. Also the enum `ProctoringReviewStatus`.
- **Simple Explanation:** How long evidence is kept depends on what a person decided:
  - **unreviewed:** kept for `kept` days (90 by default) from when it was recorded;
  - **confirmed:** kept for `kept` days from the confirmation;
  - **dismissed:** deleted `dismissed` days (7 by default) after the dismissal, because a flag a
    person rejected has no reason to keep video of a student for long.
  
  The defaults await the university's sign-off (`docs/PROGRESS.md`).
- **Input / Output:**
  - **Inputs:** `review_status`, and the keyword `recorded_at`, `reviewed_at` and `retention`.
  - **Outputs:** `datetime`, when the clip is due for deletion.
- **Implementation Goal & Logic Flow:**
  1. If the clip is unreviewed (or `reviewed_at` is missing), return `recorded_at + kept`.
  2. If dismissed, return `reviewed_at + dismissed`.
  3. Otherwise return `reviewed_at + kept`.
  4. Check (`tests/test_clips_logic.py::test_a_dismissed_flags_clip_goes_seven_days_after_the_dismissal`).

---
### Step 114: `RingFrameBuffer`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/buffer.py`
- **Category:** Computer Vision
- **Dependencies:** Step 105.
- **Simple Explanation:** The last few seconds of one camera's JPEG frames, **in memory only**.
  Frames age out continuously, and nothing in a buffer is ever written to disk. It has two
  limits:
  - **age:** the horizon from Step 106;
  - **memory:** a byte ceiling. A camera sending enormous frames loses old frames early, rather
    than eating the API's memory.
- **Input / Output:**
  - **Inputs:** `RingFrameBuffer(horizon=, max_bytes=)`, `append(frame)`, `covering(start)`.
  - **Outputs:**
    - `covering(start)` returns the frames from the one on screen at `start` onwards;
    - `latest()`, `clear()`, the `bytes` property and `evicted_for_memory`.
- **Implementation Goal & Logic Flow:**
  1. Refuse a horizon or size that is not positive.
  2. In `append`:
     1. if the new frame is older than the last one (the server clock was stepped back), stamp
        it with the last time, so the buffer stays in order;
     2. append it and add its size;
     3. drop frames from the left that are older than `newest - horizon`;
     4. drop more from the left while over `max_bytes` (keeping at least one), counting each in
        `evicted_for_memory`.
  3. `covering(start)`: find the last frame received at or before `start`, and return the list
     from there. That frame is the picture that was on screen at `start`.
  4. Check (`tests/test_clips_logic.py`):
     - `test_the_buffer_has_a_memory_ceiling_whatever_the_frames_weigh`;
     - `test_a_clock_stepped_backwards_never_reorders_the_buffer`.

---
### Step 115: `FrameBuffers`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/buffer.py`
- **Category:** Computer Vision
- **Dependencies:** Step 114.
- **Simple Explanation:** One ring buffer per (exam, camera). It is created on the camera's first
  frame and dropped when the camera leaves.
- **Input / Output:**
  - **Inputs:** `FrameBuffers(horizon=, max_bytes=)`.
  - **Outputs:** `for_camera(exam, cam)` (creates on first use), `get`, `drop`,
    `cameras(exam) -> sorted list`, and `len`.
- **Implementation Goal & Logic Flow:**
  1. Keep a dict keyed by `(exam_id, camera_id)`. `drop` clears the buffer before removing it.

---
### Step 116: `Recording` and `ClipJob`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/recorder.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 105, 107.
- **Simple Explanation:**
  - A `Recording` is a clip still collecting frames: its moments, the frames held so far, and
    how far the camera has covered.
  - A `ClipJob` is a finished recording, frozen, so it can safely be handed to the encoder
    thread.
- **Input / Output:**
  - **Inputs:** `Recording(id, exam_id, camera_id, student_id, zone)`.
  - **Outputs:**
    - `window(policy)`;
    - `add(frame)`;
    - `saw(instant)`;
    - `covered(instant)`, true once the camera's latest frame reaches `instant`;
    - `ClipJob(recording_id, exam_id, camera_id, scope, moments, frames, start, end, crop,
      note)`.
- **Implementation Goal & Logic Flow:**
  1. `add` appends the frame, adds to the byte count, and calls `saw(frame.received_at)`.
  2. `saw` keeps the newest instant seen.
  3. `note` records why a clip stopped early. It is shown with the clip, never hidden.

---
### Step 117: `ClipRecorder`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/recorder.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 105–116.
- **Simple Explanation:** Sits beside the live proctoring pipeline and never slows it down: every
  call is a few list operations, with no I/O. It:
  - feeds frames into the buffers and into open recordings;
  - opens or joins a recording when an event fires;
  - learns when a moment clears;
  - handles the instructor's own flag;
  - finishes recordings when the camera leaves or goes quiet.
  
  A finished recording becomes a `ClipJob`, which is handed to the encoder.
- **Input / Output:**
  - **Inputs:**
    - `ClipRecorder(buffers, policy, *, max_bytes, submit=None)` and `attach(submit)`;
    - `frame(exam, cam, jpeg, received_at)`;
    - `event_opened(...)`, `event_closed(...)` and `flag(...)`;
    - `camera_closed(exam, cam)` and `sweep(now)`.
  - **Outputs:**
    - `Recording` objects;
    - `ClipJob`s passed to `submit`;
    - `latest_frame_time`, `open_recordings` and `abandon_all`.
- **Implementation Goal & Logic Flow:**
  1. **`frame`:**
     1. append the frame to the camera's buffer;
     2. for each open recording on this camera: if the frame is within the deadline, add it,
        and finish with `MEMORY_LIMIT` if the recording is over `max_bytes`; otherwise just
        `saw()` it;
     3. finish any recording whose window is due.
  2. **`event_opened`:** build a `Moment` and call `_place`.
  3. **`_place`:**
     1. join an open recording of the **same student on the same camera** if `can_join` allows;
     2. otherwise create a new `Recording`, cropped to the seat only when the scope is `ZONE`
        and there is a student;
     3. seed it with `buffer.covering(window.start)`;
     4. finish it if it is already covered.
  4. **`_join`:** if the newcomer began earlier (for example a face-hidden event with its long
     threshold), back-fill the earlier frames from the buffer, which by construction still
     reaches that far back.
  5. **`event_closed`:**
     1. find this exam's recordings for the same student;
     2. set `cleared_at` on their uncleared moments of this type (never earlier than
        `began_at`);
     3. finish a recording if it is due and covered.
  6. **`flag`:** the instructor's press is the moment, with `began_at = cleared_at = at`.
  7. **`camera_closed`:** finish every recording on that camera (noting `CAMERA_STOPPED` if it
     was not covered), then drop the buffer.
  8. **`sweep(now)`:** finish recordings more than 2 seconds past their deadline (noting
     `CAMERA_QUIET` if not covered).
  9. **`_finish`:**
     1. pop the recording;
     2. keep the frames up to the deadline;
     3. if the camera stopped early, end one frame after the last picture rather than hold it
        over time nobody filmed;
     4. compute the crop from the first frame's JPEG size;
     5. build the `ClipJob` and `submit` it, or log a warning if no encoder is attached.
  10. Check (`tests/test_clips_logic.py`):
      - `test_a_phone_clip_runs_from_pre_roll_to_post_roll`;
      - `test_another_students_event_never_shares_a_clip`;
      - `test_a_camera_that_leaves_finishes_its_clip_with_what_arrived_and_says_so`.

---
### Step 118: Finding ffmpeg (`find_ffmpeg`, `check_ffmpeg`, `_low_priority`, `_nice_prefix`)
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/encoder.py`
- **Category:** Computer Vision
- **Dependencies:** Step 105.
- **Simple Explanation:** Finds the ffmpeg program used to encode clips. It is either the binary
  that ships inside the pinned `imageio-ffmpeg` package, or the one named by `CLIP_FFMPEG_PATH`.
  It then proves the binary runs and has the H.264 encoder. If anything is wrong, it fails with
  a message naming the fix, and nothing pretends to have recorded. The two priority helpers make
  ffmpeg run at low priority, so the inference pool keeps the CPU.
- **Input / Output:**
  - **Inputs:** `configured: Path | None`; `binary: Path`.
  - **Outputs:**
    - `find_ffmpeg` returns a `Path`, or raises `EncoderUnavailableError`;
    - `check_ffmpeg` returns ffmpeg's version line;
    - `_low_priority()` returns the Windows `creationflags` (below-normal priority, no window);
    - `_nice_prefix()` returns `["nice", "-n", "10"]` on other systems.
- **Implementation Goal & Logic Flow:**
  1. `find_ffmpeg`: a configured path must be an existing file. Otherwise use
     `imageio_ffmpeg.get_ffmpeg_exe()`, turning an import or runtime error into
     `EncoderUnavailableError` with the install advice.
  2. `check_ffmpeg`:
     1. run `ffmpeg -hide_banner -encoders` (with a fixed argument list, no shell, and a
        20-second timeout);
     2. require `libx264` in the output;
     3. run `-version` and return its first line.
  3. Check (`tests/test_clips_encoder.py`):
     - `test_a_missing_ffmpeg_fails_loudly_and_names_the_fix`;
     - `test_a_binary_without_libx264_is_refused`.

---
### Step 119: `FfmpegClipEncoder`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/encoder.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 109, 112, 118.
- **Simple Explanation:** Turns a recording's JPEG frames into an H.264 MP4 that plays in any
  browser:
  - a constant frame rate (from Step 109's plan);
  - cropped to the seat when asked;
  - `+faststart`, so the browser can start playing and seek before the whole file arrives;
  - no audio.
  
  Frames are piped straight into ffmpeg. Nothing is written to disk except the finished clip.
- **Input / Output:**
  - **Inputs:**
    - `FfmpegClipEncoder(ffmpeg, *, preset="veryfast", crf=28, timeout_seconds=120)`;
    - `command(fps=, crop=, size=, out=)`;
    - `encode(frames, *, start, end, fps, crop, destination)`.
  - **Outputs:**
    - `encode` returns `EncodedClip`, or raises `ClipEncodingError` / `EncoderUnavailableError`
      with a readable reason;
    - `command` returns the argument list.
- **Implementation Goal & Logic Flow:**
  1. `command` builds a filter chain:
     1. if the frames differ in size, scale every frame to the first frame's size, so one odd
        frame cannot break the encode;
     2. crop, if asked;
     3. `scale=trunc(iw/2)*2:trunc(ih/2)*2:out_range=tv`, for even sizes and the limited colour
        range that browsers expect;
     4. `format=yuv420p`.
     
     Then the arguments: `-f image2pipe -c:v mjpeg -framerate fps -i pipe:0`,
     `-c:v libx264 -preset -crf -pix_fmt yuv420p -threads 1 -r fps -movflags +faststart -an
     out`.
  2. `encode`:
     1. refuse an empty frame list;
     2. `plan = plan_frames(...)`;
     3. start ffmpeg with `Popen(stdin=PIPE, stderr=PIPE)` at low priority;
     4. read stderr on a separate thread, so a full pipe cannot stall ffmpeg;
     5. write `frames[i].jpeg` for each `i` in `plan.indices`, then close stdin;
     6. wait with a timeout. On timeout, kill ffmpeg, delete the partial file and raise.
     7. if ffmpeg returned an error, or the output is missing or empty, delete it and raise
        with the last line of ffmpeg's error (at most 300 characters);
     8. return `EncodedClip(plan.start, plan.end, plan.duration_seconds, len(indices), fps)`.
  3. Check (`tests/test_clips_encoder.py`):
     - `test_a_clip_is_browser_playable_h264_of_the_planned_length`;
     - `test_a_zone_clip_is_cropped_to_the_seat`.

---
### Step 120: `LocalClipStorage`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/storage.py`
- **Category:** Computer Vision
- **Dependencies:** Step 105.
- **Simple Explanation:** Keeps finished clips in a git-ignored folder (`var/clips` by default),
  under random, unguessable names. A key that is not exactly the expected shape is refused before
  it touches the file system, so a stored key can never point outside the folder. Nothing is
  served by key alone; every byte goes through the authenticated stream.
- **Input / Output:**
  - **Inputs:** `LocalClipStorage(root)`.
  - **Outputs:**
    - `new_key()` returns `"<2 hex>/<32 hex>.mp4"`;
    - `save(key, source)` returns the size;
    - `size(key)`;
    - `read(key, start, end)` returns a chunk iterator;
    - `delete(key)`.
- **Implementation Goal & Logic Flow:**
  1. `new_key` uses `secrets.token_hex(16)`, with its first two characters as the folder shard.
  2. `_path` checks the key with the regex `^[0-9a-f]{2}/[0-9a-f]{32}\.mp4$`, raising
     `ClipMissingError` otherwise.
  3. `save`: create the parent folder, then `os.replace` (atomic on one file system), falling
     back to `shutil.move`.
  4. `read` yields 64 KB chunks of the inclusive range.
  5. `delete` unlinks the file (`missing_ok`) and removes the shard folder if it is now empty.

---
### Step 121: Clip rows (`scope_of`, `new_clip_row`, `finish`, `fail`, `fail_abandoned`)
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/service.py`
- **Category:** Computer Vision / Automation
- **Dependencies:** Steps 45, 113, 116.
- **Simple Explanation:** The database record of each clip:
  - created as `processing` the moment its recording starts;
  - marked `ready` (pointing at the file, with its own marker) or `failed` (with a reason) when
    encoding ends;
  - rows left `processing` by a restart or shutdown are marked `failed`, because "processing"
    would wait for ever.
- **Input / Output:**
  - **Inputs:** `event`, `recording_id`, `camera_id`, `scope`, `retention`; `job`, `key`, `size`,
    `encoded`; `recording_id` and `reason`.
  - **Outputs:**
    - `new_clip_row` returns a `ProctoringClip`;
    - `finish` and `fail` return the updated rows;
    - `fail_abandoned` returns a count.
- **Implementation Goal & Logic Flow:**
  1. `scope_of(recording)` returns `ZONE` if it has a seat zone, otherwise `FULL`.
  2. `new_clip_row`: status `PROCESSING`, with
     `purge_after = purge_after(UNREVIEWED, recorded_at=event.timestamp)`. Do not read the
     event's review columns; a freshly flushed row may not have them loaded.
  3. `finish`: lock every `processing` row of this recording, and set `READY`, the storage key,
     the scope, the times, the duration, the size, the note, and each row's own
     `marker_seconds` (from its moment).
  4. `fail`: set `FAILED` and `failure_reason[:500]`.
  5. `fail_abandoned`: mark every `processing` row (at startup) or the given recordings (at
     shutdown) as `FAILED`, using `skip_locked`.
  6. Check (`tests/test_api_clips.py::test_clips_left_processing_by_a_restart_are_marked_failed`).

---
### Step 122: `apply_review` and `purge_due`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/service.py`
- **Category:** Automation
- **Dependencies:** Steps 113, 120, 121.
- **Simple Explanation:**
  - When an instructor confirms or dismisses an event, its clip's deletion date is recalculated.
  - The purge deletes evidence whose time is up. A file shared by several events is deleted only
    when none of them still needs it. The file goes **first** and the rows second, so a row is
    never marked deleted while the video still exists.
- **Input / Output:**
  - **Inputs:** `session`, `event`, `retention`; `session`, `storage`, and the keyword `now`.
  - **Outputs:**
    - `apply_review` returns the clip row, or `None`;
    - `purge_due` returns `PurgeResult(clips, files, deferred)`.
- **Implementation Goal & Logic Flow:**
  1. `apply_review`: unless the clip is missing or already expired, set
     `purge_after = purge_after(event.review_status, ...)`.
  2. `purge_due`:
     1. lock the `READY` rows whose `purge_after <= now` (with `skip_locked`);
     2. collect their keys, and remove any key still needed by another ready row not yet due;
     3. delete each remaining file in a thread, remembering which deletions failed;
     4. for each row whose file is gone: set `EXPIRED`, clear `storage_key`, and set
        `purged_at`;
     5. warn with a count if some deletions failed; they are retried next run.
  3. Check (`tests/test_api_clips.py`):
     - `test_a_shared_recording_is_deleted_only_when_no_event_still_needs_it`;
     - `test_a_file_that_cannot_be_deleted_is_retried_never_marked_gone`.

---
### Step 123: Who may watch (`ClipView`, `_my_section_ids`, `_sections_of`, `_allowed`, `can_watch`, `views_for`, `load_watchable`, `log_access`)
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/service.py`
  (byte ranges: `clips/streaming.py`, `parse_range` and `ByteRange`)
- **Category:** AI
- **Dependencies:** Steps 45, 121. Also `visible_sections`, `load_for`, `APIError`.
- **Simple Explanation:** Evidence is watched only by:
  - a **director** of the exam's university;
  - the **instructor of the flagged student's own section**;
  - for a flag tied to no student, any instructor of the exam's sections.
  
  **Never a student.** Another university's exam is simply not found. Every request that serves
  clip bytes is logged: who, when, and which bytes.
- **Input / Output:**
  - **Inputs:** `session`, `principal`, `exam`, `event` or `events`, `served: ByteRange`, `now`.
  - **Outputs:**
    - `can_watch` returns a bool;
    - `views_for` returns `{event_id: ClipView(clip, can_watch)}`, using two queries however
      many events there are;
    - `load_watchable` returns `(exam, event, clip)`, or raises 404 / 403 `clip_not_yours`;
    - `log_access` adds a `ProctoringClipAccess` row.
- **Implementation Goal & Logic Flow:**
  1. `_allowed`:
     - a different university → no;
     - a director → yes;
     - not an instructor → no;
     - an event with no student → the caller teaches any of the exam's sections;
     - otherwise → the student's section in this exam is one the caller teaches.
  2. `_sections_of` reads each student's section from the exam register.
  3. `load_watchable`:
     1. `load_for(principal, exam_id)` (404 across universities);
     2. load the event within the exam (404 if missing);
     3. `can_watch` (403 if not);
     4. load the clip (404 if missing).
  4. The route (`clips/routes.py`) parses `Range` with `parse_range`:
     - one range is served;
     - anything odd is answered with the whole file;
     - a range past the end gets 416.
     
     It streams `storage.read`, and calls `log_access` for every response.
  5. Check (`tests/test_api_clips.py`):
     - `test_a_student_gets_no_access_to_proctoring_evidence`;
     - `test_in_a_shared_hall_only_the_students_own_instructor_and_directors_watch`.

---
### Step 124: `publish_clip_state` and `ClipWorker`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/worker.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 117, 119, 120, 121. Also `EventHub`.
- **Simple Explanation:** Encodes finished recordings **one at a time**, in a thread, while the
  event loop goes on receiving frames. One at a time is deliberate: inference needs the CPU more
  than a clip needs to be ready a second sooner. Each clip ends `ready` or `failed` with a
  reason, and the instructor's page is told straight away. A file that no row points at is
  deleted on the spot, because no video is ever kept that the platform cannot account for.
- **Input / Output:**
  - **Inputs:**
    - `ClipWorker(*, sessionmaker, recorder, encoder | None, encoder_problem, storage, hub,
      work_dir, fps, clock)`;
    - `submit(job)`, `run(stop)`, `drain()`, `abandon()`, `process(job)`.
  - **Outputs:**
    - `process` returns `ClipStatus.READY` or `FAILED`;
    - each change publishes `proctoring.clip`.
- **Implementation Goal & Logic Flow:**
  1. The constructor makes an `asyncio.Queue` and calls `recorder.attach(self.submit)`.
     `submit` is `put_nowait`, which never blocks.
  2. `run`: until `stop` is set, wait up to 1 second for a job. On a timeout, `recorder.sweep(
     clock())`; otherwise `process(job)`, logging any exception and continuing, then sweep.
  3. `process`:
     1. with no encoder, `_fail(job, encoder_problem)`;
     2. otherwise encode to `work_dir/<id>.mp4` with `asyncio.to_thread(encoder.encode, ...)`,
        turning each kind of error into `_fail` with a readable reason;
     3. `key = storage.new_key()` and `size = storage.save(...)` (in a thread);
     4. in a session, `finish(...)`, load the exam, and commit;
     5. if no rows were updated, delete the file and return `FAILED`;
     6. otherwise publish the state and return `READY`.
  4. `abandon` returns the ids of the queued jobs plus `recorder.abandon_all()`, so the caller
     can mark them failed on shutdown.
  5. Check (`tests/test_api_clips.py`):
     - `test_an_encoder_failure_leaves_the_event_intact_with_the_clip_failed`;
     - `test_no_ffmpeg_means_every_clip_fails_with_the_reason`.

---
### Step 125: `run_purge`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/worker.py`
- **Category:** Automation
- **Dependencies:** Step 122.
- **Simple Explanation:** The scheduled retention purge. Every `CLIP_PURGE_INTERVAL_SECONDS`
  (an hour by default) it deletes the evidence that is due, using the injected clock. A failing
  run is logged, and the next one retries.
- **Input / Output:**
  - **Inputs:** `sessionmaker`, `storage`, and the keyword `clock`, `interval_seconds` and
    `stop`.
  - **Outputs:** None. Logs the counts when something was purged.
- **Implementation Goal & Logic Flow:**
  1. Loop until `stop`:
     1. open a session, call `purge_due(now=clock())`, and commit;
     2. log only the counts;
     3. catch anything except cancellation;
     4. wait on `stop` with the interval as the timeout.
  2. Check (`tests/test_api_clips.py::test_the_scheduled_purge_runs_on_the_injected_clock`).

---
### Step 126: `ClipRuntime` and `build_clip_runtime`
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/runtime.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 106, 113–124.
- **Simple Explanation:** The one place that chooses the clip implementations and wires them
  together. The result lives on `app.state.clips`. At startup, `verify_encoder` proves ffmpeg
  works, and says loudly if it does not.
- **Input / Output:**
  - **Inputs:** `build_clip_runtime(settings, *, sessionmaker, hub, clock)`.
  - **Outputs:**
    - `ClipRuntime(enabled, policy, retention, buffers, recorder, storage, worker, sessionmaker,
      hub, encoder_problem)`;
    - `encoder_available`;
    - `verify_encoder()`.
- **Implementation Goal & Logic Flow:**
  1. `policy = ClipPolicy.from_settings`.
  2. `horizon = buffer_horizon(policy, longest_persistence=max(the three proctor durations),
     margin=clip_buffer_margin_seconds)`.
  3. Build `FrameBuffers` and `ClipRecorder` with the memory ceiling, and `LocalClipStorage`.
  4. If clips are enabled, try to build `FfmpegClipEncoder(find_ffmpeg(...))`. On
     `EncoderUnavailableError`, keep the reason as `problem`.
  5. Build `ClipWorker(... work_dir=storage_dir/".staging")` and return the runtime.
  6. `verify_encoder`: if clips are enabled but there is no encoder, log the problem at error
     level. Otherwise run `check_ffmpeg`; on failure, disable the encoder with the reason.

---
### Step 127: The pipeline hooks (`on_frame`, `on_event_opened`, `on_event_closed`, `on_camera_closed`)
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/hooks.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 117, 121, 124, 126.
- **Simple Explanation:** The four points where the live proctoring pipeline calls into clips:
  - each received frame;
  - an event that was stored and announced;
  - a condition that cleared;
  - a camera that left.
  
  **A clip can never break proctoring.** Every hook catches and logs its own failures (with no
  student data), and does nothing when clips are off.
- **Input / Output:**
  - **Inputs:** `clips: ClipRuntime | None` and the event, frame or camera details.
  - **Outputs:** None. `on_event_opened` also commits a clip row in its **own** session and
    publishes the clip state.
- **Implementation Goal & Logic Flow:**
  1. Each hook returns at once if `clips is None or not clips.enabled`.
  2. `on_frame` calls `recorder.frame(...)`.
  3. `on_event_opened`:
     1. `recorder.event_opened(... began_at=event.timestamp, zone=...)`;
     2. `new_clip_row(...)`;
     3. add and commit it in a new session, so a failure cannot roll back the pipeline's
        session;
     4. `publish_clip_state`.
  4. `on_event_closed` calls `recorder.event_closed(...)`, and `on_camera_closed` calls
     `recorder.camera_closed(...)`.
  5. Wrap each body in `try/except Exception: logger.exception("evidence clips: ...")`.
  6. Check (`tests/test_clips_socket.py::test_a_phone_in_a_seat_becomes_a_clip_of_that_seat`).

---
### Step 128: Flag incident (`CameraFeed`, `camera_feeds`, `seated_students`, `Flagged`, `flag_incident`, `publish_flag`)
- **Full File Path:** `marsad/backend/app/features/proctoring/clips/flags.py`
  (route `POST /exams/{id}/flags` in `clips/routes.py`)
- **Category:** AI
- **Dependencies:** Steps 99, 117, 121, 126.
- **Simple Explanation:** The instructor's own flag, for anything the model cannot detect. They
  can flag a **seat** (a student some camera has placed) or a **whole camera**. Either way it
  becomes an `instructor_flag` event with a clip built from that camera's buffer:
  - it starts `unreviewed`;
  - it has **no confidence**, because a person's judgement is not a model score;
  - it records who raised it.
- **Input / Output:**
  - **Inputs:** `session`, `clips`, `principal`, `exam`, `live`, and the keyword `student_id`,
    `camera_id` and `note`.
  - **Outputs:**
    - `flag_incident` returns `Flagged(event, clip, student_name)`; the caller commits, then
      announces;
    - `camera_feeds` returns the cameras streaming right now, with their labels;
    - `seated_students` returns the students that a streaming camera has placed in a seat.
- **Implementation Goal & Logic Flow:**
  1. Refuse when:
     - the exam has ended;
     - clips are disabled;
     - neither a student nor a camera was given;
     - the student is not sitting this exam;
     - the camera is not streaming;
     - no streaming camera has placed this student in a seat.
  2. For a seat flag, choose the camera whose zone for the student was confirmed most recently,
     and use that zone's box.
  3. `at` = that camera's latest frame time: the picture the instructor's press refers to.
  4. Add a `ProctoringEvent(INSTRUCTOR_FLAG, confidence=None, timestamp=ended_at=at,
     flagged_by=..., details={camera, note})` and `flush`.
  5. `recorder.flag(...)`, then add the clip row and `flush`.
  6. `publish_flag` announces it exactly as the pipeline announces its own events, with
     `confidence: null`.
  7. Check (`tests/test_api_clips.py`):
     - `test_flagging_a_seat_crops_to_it`;
     - `test_flagging_a_camera_that_is_not_streaming_is_refused`.

---

# Part M — The live proctoring frame path
An exam camera frame becomes, in order:
1. faces from MTCNN, plus people and phones from YOLO (in the worker);
2. **pre-attendance:** recognised arrivals and anchored seat zones;
3. **monitoring:** the per-seat checks, then the watcher, then proctoring events and clips.

---
### Step 129: `_recognise_arrivals`
- **Full File Path:** `marsad/backend/app/features/proctoring/live.py`
- **Category:** AI / Computer Vision
- **Dependencies:** Steps 9, 25 (`SeatMap.anchor`), 28, 54, 99, 101 (`record_recognition`).
- **Simple Explanation:** During the grace window, this matches each face against the exam roster:
  - **Any** confident recognition anchors that student's seat to the body the face sits in.
    That is also how a seat follows a student who moves.
  - The **first** recognition of a student is stored as their arrival and announced live.
  
  Only an **accept** counts here. An exam has no suggestions.
- **Input / Output:**
  - **Inputs:** `session`, and the keyword `exam`, `live`, `view`, `faces: [(box, prob,
    embedding)]`, `people: [(box, conf)]`, `settings`, `model_version`, `hub` and `now`.
  - **Outputs:** `list[UUID]`, the students who arrived in this frame. Publishes
    `exam.pre_attendance`.
- **Implementation Goal & Logic Flow:**
  1. Build `Thresholds` from the settings, and set `looking_for = live.unrecognised()`.
  2. For each face:
     1. `candidates = best_per_student(roster=live.roster_ids(), limit=2, combine=...)`;
     2. `decision = decide(...)`; skip anything that is not an accept;
     3. `containing = seat_box_for_face(face_box, people)`; if found, call
        `view.seats.anchor(student, containing, now=now)`;
     4. skip students already recognised, or not being looked for;
     5. `row = record_recognition(... confidence=decision.similarity)`; skip if `None`;
     6. add the student to `live.recognised`, `commit`, and publish `exam.pre_attendance` with
        the name and confidence.
  3. Check (`tests/test_ws_and_ticker.py::test_pre_attendance_recognises_an_enrolled_student`).

---
### Step 130: `_close_event`
- **Full File Path:** `marsad/backend/app/features/proctoring/live.py`
- **Category:** AI
- **Dependencies:** Step 45.
- **Simple Explanation:** When the watcher reports a condition over, this stamps `ended_at` on the
  matching open event in the database.
- **Input / Output:**
  - **Inputs:** `session`, `exam`, `student_id | None`, `event_type`, `ended_at`.
  - **Outputs:** None. The row is updated and committed.
- **Implementation Goal & Logic Flow:**
  1. Select the newest event of this exam with the same student and type, and with
     `ended_at IS NULL`.
  2. If found, set `ended_at` and commit.

---
### Step 131: `_watch_seats`
- **Full File Path:** `marsad/backend/app/features/proctoring/live.py`
- **Category:** AI / Computer Vision
- **Dependencies:** Steps 26, 30, 99, 127 (clip hooks), 130.
- **Simple Explanation:** During monitoring, this runs the three spec checks over every seat the
  camera knows about. It calls the **same** `seat_observations` the evaluation harness scores.
  It feeds the results to the shared watcher, then:
  - for each event that **opened**: store it as `unreviewed`, commit, announce it live, and only
    then start its evidence clip. The live alert never waits for a clip.
  - for each event that **closed**: stamp it, and tell the clip recorder.
- **Input / Output:**
  - **Inputs:** `session`, and the keyword `exam`, `live`, `camera_id`, `faces`, `people`,
    `phones`, `hub`, `now` and `clips`.
  - **Outputs:** `(opened, closed, pending)` counts. Publishes `proctoring.event`.
- **Implementation Goal & Logic Flow:**
  1. `observations = seat_observations(view.seats, faces=[face boxes], people=people,
     phones=phones)`.
  2. `outcome = live.watcher.observe(observations, now=now)`.
  3. For each opened event:
     1. add `ProctoringEvent(exam, student, camera_id, ProctoringEventType(type), confidence,
        timestamp=started_at, details={held_seconds, camera label})`, then `flush` and
        `commit`;
     2. publish `proctoring.event`. The name is `"unidentified"` when there is no student.
     3. call `clip_hooks.on_event_opened(clips, exam, event, zone=seat box or None)`.
  4. For each closed event: `_close_event(...)`, then `clip_hooks.on_event_closed(...)`.
  5. Check (`tests/test_ws_and_ticker.py::test_a_second_person_in_a_seat_becomes_an_event_for_review`).

---
### Step 132: `process_exam_frame`
- **Full File Path:** `marsad/backend/app/features/proctoring/live.py`
- **Category:** AI / Computer Vision
- **Dependencies:** Steps 22, 99, 100, 129, 131.
- **Simple Explanation:** Handles one frame from one exam camera from start to end. It updates the
  person tracker, then runs the arrival half or the monitoring half depending on the exam's
  status. Nothing here decides that anybody cheated. Every event it writes starts `unreviewed`.
- **Input / Output:**
  - **Inputs:** `session`, and the keyword `exam`, `live`, `camera_id`, `faces`, `people`,
    `phones`, `settings`, `model_version`, `hub`, `now` and `clips=None`.
  - **Outputs:** `ExamFrameResult`.
- **Implementation Goal & Logic Flow:**
  1. `view = live.view(camera_id)`, and update the frame, face and people counters.
  2. `view.tracker.update(person_boxes, now=now)`.
  3. If the status is `PRE_ATTENDANCE`, `arrived = _recognise_arrivals(...)`.
  4. If the status is `MONITORING`, `(opened, closed, pending) = _watch_seats(...)`.
  5. Return the result.

---
### Step 133: `publish_exam_state`
- **Full File Path:** `marsad/backend/app/features/proctoring/live.py`
- **Category:** AI
- **Dependencies:** `EventHub`.
- **Simple Explanation:** Tells the exam page its status and its present and absent counts, for
  example after the grace window closes.
- **Input / Output:**
  - **Inputs:** `hub`, `exam`, and the keyword `present`, `absent` and `now`.
  - **Outputs:** Publishes `exam.state`.
- **Implementation Goal & Logic Flow:**
  1. Publish `{exam_id, status, present, absent, at}`, scoped to the exam's sections and
     university.

---
### Step 134: `_open_live_exam`
- **Full File Path:** `marsad/backend/app/features/proctoring/camera.py`
- **Category:** AI
- **Dependencies:** Steps 99, 100, 101 (`exam_roster`).
- **Simple Explanation:** When a camera connects to an exam, this opens (or reuses) the exam's
  live state. It is seeded with the roster, and with the students already recognised (from
  their `first_detected_at`), so they are not searched for again.
- **Input / Output:**
  - **Inputs:** `session`, `exam`, `settings`, `exams: LiveExamRegistry`.
  - **Outputs:** `LiveExam`.
- **Implementation Goal & Logic Flow:**
  1. Load the roster.
  2. Select the student ids with `first_detected_at IS NOT NULL`.
  3. Call `exams.open(..., durations=durations_from(settings))`.

---
### Step 135: `_stream_exam` (the exam camera loop)
- **Full File Path:** `marsad/backend/app/features/proctoring/camera.py`
- **Category:** Computer Vision / AI
- **Dependencies:** Steps 51/53 (`detect_scene`), 127 (`on_frame`), 132.
- **Simple Explanation:** The loop behind `/ws/camera` for an exam. It takes one frame at a time:
  1. put the frame in the camera's clip buffer **before** inference, so the frame that confirms
     an event is already there when its clip starts;
  2. detect;
  3. process;
  4. acknowledge.
  
  Faces are embedded only during pre-attendance. Monitoring only needs to know a face is
  *there*, and embedding a full room is the most expensive step.
- **Input / Output:**
  - **Inputs:** `websocket`, and the keyword `sessionmaker`, `exam_id`, `live`, `camera_id`,
    `pool`, `settings`, `hub`, `model_version` and `clips`.
  - **Outputs:** For each frame, a JSON acknowledgement:
    `{"type": "ack", "processed": true, "faces", "people", "phones", "arrived",
    "events_opened", "pending"}`.
- **Implementation Goal & Logic Flow:**
  1. The receive, close and size handling is the same as Step 95.
  2. In a new database session, reload the exam. If it has ended, send `session_closed` and
     stop.
  3. `clip_hooks.on_frame(...)`.
  4. `embed = exam.status is PRE_ATTENDANCE`, then `scene = await pool.detect_scene(payload,
     embed_faces=embed)`:
     - if the model is unavailable, send an error and stop;
     - if `scene.error` is set, send an ack with `processed: false` and continue.
  5. Call `process_exam_frame(...)`, passing the faces as `(box, prob, embedding)` and the
     objects as `(box, conf)` tuples. Then send the ack.
  6. Check (`tests/test_ws_and_ticker.py::test_monitoring_does_not_embed_faces`).

---
### Step 136: Exam endpoints that settle, end and review (`close_grace`, `end`, `review`, `_publish_prompts`)
- **Full File Path:** `marsad/backend/app/features/proctoring/routes.py`
- **Category:** AI / Automation
- **Dependencies:** Steps 71, 83, 99, 102, 103, 104, 122, 133.
- **Simple Explanation:**
  - **Close the grace window early, or end the exam.** Each settles the register, sends the
    absence notices and runs the automation (after the commit), announces any drop prompts and
    the new exam state, and on end closes the watcher.
  - **Review an event.** Records the instructor's decision, and recalculates how long its clip
    is kept, in the same transaction, so the two can never disagree.
- **Input / Output:**
  - **Inputs:**
    - `POST /exams/{id}/close-grace`;
    - `POST /exams/{id}/end`;
    - `PATCH /exams/{id}/events/{event}` with `{review_status: confirmed|dismissed}`.
  - **Outputs:** `LiveExamResponse` or `ProctoringEventResponse` (the latter including the clip
    view).
- **Implementation Goal & Logic Flow:**
  1. `close_grace`:
     1. `close_grace_window`, then `handle_absences`;
     2. `commit_and_deliver(fallout.queued, background)`;
     3. `_publish_prompts` (one `publish_prompt` per new prompt);
     4. `publish_exam_state`.
  2. `end`:
     1. if still in pre-attendance, settle the register first;
     2. `end_exam`, then `handle_absences`, then `commit_and_deliver`;
     3. `live = exams.close(id)`, and `live.watcher.close_all(now)`;
     4. publish the prompts and the state.
  3. `review`:
     1. `review_event`, then `clip_service.apply_review(...)`, then `commit`;
     2. return the event with `views_for` (whether this caller may watch its clip).
  4. Check (`tests/test_api_exams.py`):
     - `test_an_instructor_can_close_the_window_early`;
     - `test_an_instructor_confirms_an_event`.
     
     And `tests/test_api_clips.py::test_the_review_decides_how_long_the_evidence_is_kept`.

---
### Step 137: `close_due_grace_windows` (scheduled job)
- **Full File Path:** `marsad/backend/app/features/proctoring/jobs.py`
- **Category:** Automation
- **Dependencies:** Steps 71, 83, 102, 103, 133.
- **Simple Explanation:** For exams, the spec says the clock decides. On every tick, any exam
  whose grace window has run out settles its register. That creates exam absences, so it also
  starts their notices and the §4.6 automation, through the same services as the button.
- **Input / Output:**
  - **Inputs:** `session`, and the keyword `hub`, `channels`, `sessionmaker` and `now`.
  - **Outputs:** `list[ExamSession]`, the exams it closed.
- **Implementation Goal & Logic Flow:**
  1. Lock the `PRE_ATTENDANCE` exams with `with_for_update(skip_locked=True)`.
  2. For each one whose `grace_closes_at(exam) <= now`:
     1. `close_grace_window`, then `handle_absences`;
     2. collect the queued notices and the prompts;
     3. log the counts.
  3. If any exam closed, `commit_and_deliver(... no background)`. The ticker waits for
     delivery, because there is no response to send first.
  4. Publish each prompt, then each exam's state.
  5. Check (`tests/test_api_exams.py::test_the_grace_window_settles_the_register`).

---
### Step 138: `end_overdue_exams` (scheduled job)
- **Full File Path:** `marsad/backend/app/features/proctoring/jobs.py`
- **Category:** Automation
- **Dependencies:** Steps 99, 102, 133.
- **Simple Explanation:** Stops monitoring any exam past its scheduled end. If the grace window
  never closed, the register is settled first.
- **Input / Output:**
  - **Inputs:** `session`, and the keyword `hub`, `exams` and `now`.
  - **Outputs:** `list[ExamSession]`, the exams it ended.
- **Implementation Goal & Logic Flow:**
  1. Lock the exams in pre-attendance or monitoring with `scheduled_end <= now`
     (`skip_locked`).
  2. `end_exam` each, then commit once.
  3. For each: `exams.close`, `watcher.close_all`, `publish_exam_state`, and log the exam id.
  4. Check (`tests/test_api_exams.py::test_the_ticker_ends_an_exam_past_its_scheduled_end`).

---

# Part N — Composition: the ticker, the camera socket, and startup

---
### Step 139: `run_ticker`
- **Full File Path:** `marsad/backend/app/ticker.py`
- **Category:** Automation
- **Dependencies:** Steps 98, 137, 138.
- **Simple Explanation:** One background loop that applies the transitions nobody clicks. Every
  15 seconds by default it:
  - ends overdue lectures;
  - closes due grace windows;
  - ends overdue exams.
  
  It holds no state of its own, so it is safe across restarts. Each transition is guarded by
  row locks, so it is applied once. One failing tick never stops the loop.
- **Input / Output:**
  - **Inputs:** `sessionmaker`, and the keyword `hub`, `registry`, `exams`, `channels`,
    `interval_seconds=15` and `stop`.
  - **Outputs:** None. It runs until `stop` is set.
- **Implementation Goal & Logic Flow:**
  1. Loop while `stop` is not set:
     1. `now = datetime.now(UTC)`;
     2. in one session, call the three jobs in order;
     3. catch every exception except cancellation and `logger.exception` it;
     4. wait on `stop` with the interval as the timeout.
  2. It never finalizes a lecture. Writing lecture absences is the instructor's act.

---
### Step 140: The camera socket (`camera_socket`, `_Binding`, `_authenticate_camera`, `_bind`)
- **Full File Path:** `marsad/backend/app/ws.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 53, 94, 95, 127 (`on_camera_closed`), 134, 135. Also the realtime
  protocol helpers, `redeem_camera_code`, and the attendance and exam `can_manage` functions.
- **Simple Explanation:** `/ws/camera` is where every camera frame enters. Credentials go in
  **messages, never the URL**, which would end up in logs. There are two kinds of credential:
  - **an instructor's or director's token**, then a second `bind` message naming an attendance
    session or an exam they may manage;
  - **a paired room camera's code**, which can stream into exactly one exam and do nothing else.
    It is rate-limited per device.
  
  Once bound, the socket says which model is loaded and runs the right loop.
- **Input / Output:**
  - **Inputs:** A WebSocket. The first message is `{"type": "auth", "token"}` or `{"type":
    "camera_code", "code"}`; with a token, the second is `{"type": "bind", "session_id",
    "session_kind": "attendance"|"exam"}`. Binary JPEG frames follow.
  - **Outputs:**
    - `{"type": "bound", "kind", "session_id", "camera_id", "model_version"}`, then the acks;
    - on refusal, a close with a reason code.
- **Implementation Goal & Logic Flow:**
  1. Accept only from an allowed origin.
  2. `_authenticate_camera`:
     1. for a camera code: check the rate limiter, `redeem_camera_code`, reset the limiter, then
        `_open_live_exam`; the camera id is `paired:<token id>`;
     2. otherwise authenticate the token, refuse students, and call `_bind`;
     3. for an exam, `_open_live_exam`; for a lecture, `_open_live` and add 1 to
        `live.cameras`. The camera id is `user:<sis id>`.
  3. `_bind` checks the message shape and the UUID, then loads the target. It must exist, be
     manageable by this user, and still be running.
  4. `info = await pool.start()`. If the model is unavailable, refuse with `model_unavailable`.
  5. Send `bound`, then run `_stream` or `_stream_exam`.
  6. In `finally`: for attendance, subtract 1 from `live.cameras`; for an exam, call
     `clip_hooks.on_camera_closed`.
  7. Check (`tests/test_ws_and_ticker.py`):
     - `test_the_camera_socket_binds_to_a_session_and_reports_the_model`;
     - `test_the_camera_socket_refuses_a_session_that_is_not_the_callers`.

---
### Step 141: Application wiring (`create_app` and `_warn_about_stale_enrollments` in `main.py`)
- **Full File Path:** `marsad/backend/app/main.py`
- **Category:** ML / Automation
- **Dependencies:** Steps 43, 53, 55, 67, 88, 99, 121, 124–126, 139.
- **Simple Explanation:** The composition root: it builds the shared AI services once, puts them
  on `app.state`, and manages their lifetime.
  - **Startup:**
    1. refuse a database schema that is behind the code;
    2. load the models now, so problems show at startup;
    3. warn loudly about stale enrollments;
    4. verify ffmpeg, and fail clips left `processing` by a restart;
    5. start the clip worker, the purge and the ticker.
  - **Shutdown:** stop everything, mark unfinished clips failed, and shut the inference
    workers down. No orphaned processes.
- **Input / Output:**
  - **Inputs:** `Settings`. `create_app(...)` also accepts an injected clock and a flag
    controlling background tasks (tests use both).
  - **Outputs:** A FastAPI app with these on `app.state`:
    - `inference_pool`;
    - `live_sessions` and `live_exams`;
    - `clips`;
    - `channels`;
    - `event_hub`;
    - `settings`.
- **Implementation Goal & Logic Flow:**
  1. Build `InferencePool(WorkerConfig(...), workers=, timeout_seconds=)` from the settings, mapping
     the `face_checkpoint_*`, `mtcnn_*`, `inference_torch_threads`, `yolo_*` and
     `enroll_quality_gate` settings onto the worker config.
  2. Build `build_clip_runtime(settings, sessionmaker, hub, clock)` and `Channels(settings)`.
  3. In the lifespan:
     1. `ensure_schema_current`;
     2. `channels.warn_about_unconfigured()`;
     3. if warmup is on: `await pool.start()` (suppressing `InferenceUnavailableError`); if the
        pool is not ready, log a warning; otherwise `_warn_about_stale_enrollments`;
     4. if clips are on: `verify_encoder()`, `fail_abandoned(...)`, then start the
        `worker.run(stop)` task and, if configured, the `run_purge(...)` task;
     5. start `run_ticker(...)`.
  4. On shutdown:
     1. set `stop`, then cancel and await each task (the SIS sync, the ticker and the clip
        tasks);
     2. `fail_abandoned(worker.abandon(), reason=STOPPED)`;
     3. `inference_pool.shutdown()`.
  5. `_warn_about_stale_enrollments`: if `stale_enrollments(...)` is truthy, log the student and
     embedding counts and the short model version, never names.
  6. Check: start the API and read the startup log. The model loaded line shows the source and
     version, and there is no stale-enrollment warning on a fresh database.

---
### Step 142: Health report (`health`)
- **Full File Path:** `marsad/backend/app/features/health/routes.py`
- **Category:** ML / Automation
- **Dependencies:** Steps 53, 67.
- **Simple Explanation:** `GET /api/health` reports, honestly:
  - whether the database and the SIS are reachable;
  - whether face recognition is ready;
  - whether email and WhatsApp are configured.
  
  For example:
  `{"status": "ok", "checks": {"database": "ok", "sis": "ok", "face_recognition": "ready",
  "email": "not_configured", "whatsapp": "not_configured"}}`.
- **Input / Output:**
  - **Inputs:** none (a GET request).
  - **Outputs:** `HealthResponse(status: ok|degraded|error, checks)`.
- **Implementation Goal & Logic Flow:**
  1. Run `select(1)` against the database, and call `sis_client.check_health()`.
  2. `face_recognition = pool.status` (Step 53).
  3. For each channel, report `configured` or `not_configured`.
  4. The overall status is `error` if the database is down, `degraded` if the SIS is down, and
     `ok` otherwise.

---

# Part O — The browser side
The dashboard captures webcam frames, streams them, and shows the AI's output for a human to
act on. Files live in `marsad/frontend/src`. Tests are run with `npx vitest run` from
`marsad/frontend`.

---
### Step 143: `useCamera`
- **Full File Path:** `marsad/frontend/src/shared/hooks/useCamera.js`
- **Category:** Computer Vision
- **Dependencies:** None (React only).
- **Simple Explanation:** Starts the browser webcam (`getUserMedia`), shows it in a `<video>`, and
  grabs the current picture as a JPEG. Cameras only work on `localhost` or HTTPS, and the user
  can refuse permission, so every failure becomes a readable message instead of a dead black box.
- **Input / Output:**
  - **Inputs:** `useCamera({ width = 1280, height = 720 })`.
  - **Outputs:** `{ videoRef, state: idle|starting|live|error, error, start, stop, capture }`.
    `capture()` returns a JPEG `Blob` (quality 0.92), or `null` when the camera is not running.
- **Implementation Goal & Logic Flow:**
  1. `start`:
     1. if `navigator.mediaDevices?.getUserMedia` is missing, set an error explaining HTTPS or
        localhost;
     2. otherwise request `{video: {width, height, facingMode: 'user'}, audio: false}`;
     3. attach the stream to `videoRef` and call `play()`;
     4. map `NotAllowedError` to "permission was refused".
  2. `stop`: stop every track and clear `srcObject`.
  3. `capture`:
     1. draw the video onto a canvas the size of the video;
     2. `canvas.toBlob(resolve, 'image/jpeg', 0.92)`.
  4. Call `stop` on unmount, so the camera light goes off.

---
### Step 144: `openCameraStream`
- **Full File Path:** `marsad/frontend/src/shared/api/ws.js`
- **Category:** Computer Vision
- **Dependencies:** Step 140 (the server protocol).
- **Simple Explanation:** Streams JPEG frames to `/ws/camera`, sending the next frame only after
  the server acknowledges the previous one. A slow CPU therefore slows the capture rate instead of
  building a queue of stale frames, because attendance gains nothing from a ten-second-old frame.
  The token goes in the first message, never the URL.
- **Input / Output:**
  - **Inputs:** `{ token | cameraCode, sessionId, sessionKind = 'attendance', grabFrame, onAck,
    onStatus, intervalMs = 400 }`.
  - **Outputs:** A `stop()` function. It calls `onStatus('streaming' | 'closed' | 'error',
    message)` and `onAck(ack)`.
- **Implementation Goal & Logic Flow:**
  1. Open `new WebSocket(WS_URL + '/ws/camera')`.
  2. On open: send `{type: 'camera_code', code}` for a paired camera; otherwise send `auth`,
     then `bind`.
  3. On a message:
     - `bound` → set the status to streaming, then `sendNext()`;
     - `ack` → `onAck`, then `setTimeout(sendNext, intervalMs)`;
     - `session_closed` → closed;
     - `error` → error.
  4. `sendNext`:
     1. `blob = await grabFrame()`. If there is no blob, retry after the interval.
     2. otherwise `socket.send(await blob.arrayBuffer())`.
  5. `stop` sets a flag, clears the timer and closes the socket.

---
### Step 145: `openEventStream`
- **Full File Path:** `marsad/frontend/src/shared/api/ws.js`
- **Category:** AI
- **Dependencies:** The server's `/ws/events` socket (the realtime hub).
- **Simple Explanation:** Receives the live events: marks, suggestions, arrivals, proctoring
  events, clip states and drop prompts, for the sections this user can see. It reconnects with a
  growing delay, because a lecture outlasts a flaky wifi connection.
- **Input / Output:**
  - **Inputs:** `{ token, onEvent, onStatus }`.
  - **Outputs:** A `stop()` function.
- **Implementation Goal & Logic Flow:**
  1. Connect, then send `{type: 'auth', token}`.
  2. `ready` → live; `error` → error; anything else → `onEvent(event)`.
  3. On close (unless stopped): reconnect after `min(1000·2^attempt, 15000)` ms.

---
### Step 146: `useCameraStream`
- **Full File Path:** `marsad/frontend/src/shared/hooks/useCameraStream.js`
- **Category:** Computer Vision
- **Dependencies:** Steps 143, 144.
- **Simple Explanation:** Joins the webcam and the stream into one hook, used by live attendance,
  the live exam view and the paired room camera. It starts both together and stops both
  together: on pause, when the session closes, and when the page goes away.
- **Input / Output:**
  - **Inputs:** `{ cameraOptions, connection, onAck, onError }`.
  - **Outputs:** `{ videoRef, cameraError, streaming, startStreaming, stopStreaming }`.
- **Implementation Goal & Logic Flow:**
  1. `startStreaming`:
     1. `await startCamera()` and `onError(null)`;
     2. set the status to connecting;
     3. `openCameraStream({...connection, grabFrame: capture, onAck, onStatus})`, where a
        status of `error` calls `onError` and `closed` stops the camera.
  2. `stopStreaming` stops the stream and the camera. It also runs on unmount.
  3. Check (`src/features/cameraStream.characterization.test.jsx`).

---
### Step 147: Enrollment screen (`StudentEnrollment`, `DuplicateNotice`, `VerificationResult`, plus `enrollFaces`, `verifyFace`, `deleteFaces`)
- **Full File Path:** `marsad/frontend/src/features/enrollment/pages/EnrollmentPage.jsx` and
  `marsad/frontend/src/features/enrollment/components/` (`StudentEnrollment`, `DuplicateNotice`, `VerificationResult`)
  (API calls in `features/enrollment/services/enrollment.service.js`)
- **Category:** Computer Vision / ML
- **Dependencies:** Steps 65, 143.
- **Simple Explanation:** Where a director enrolls a student:
  - capture 3–5 shots from the camera, or pick files;
  - send them for enrollment;
  - answer any duplicate-face question;
  - verify the enrollment with one fresh capture, or delete it.
  
  The preview images are local blob URLs, released when the panel closes. Nothing is uploaded
  until the director clicks Enroll.
- **Input / Output:**
  - **Inputs:** The selected student row, camera shots and files.
  - **Outputs:** The enrollment result, an inline duplicate notice with its buttons, and a
    verification result.
- **Implementation Goal & Logic Flow:**
  1. `takeShot`: call `capture()` and keep up to the maximum number of `{id, blob, url}` shots.
  2. Enroll: `enrollFaces(request, studentId, blobs, answers)` posts multipart `photos`, plus the
     director's answers to any earlier duplicate question.
  3. On a 409 `duplicate_face` or `possible_duplicate_face`, `DuplicateNotice` shows who matched
     (when visible) and offers only what the server allows in its details:
     - "different person" (`can_confirm_possible_match`);
     - "twins, with a reason" (`can_confirm_distinct`);
     - otherwise nothing.
  4. Verify: capture one frame, call `verifyFace`, and show `VerificationResult` with the
     outcome, the best and runner-up names, and whether it was the expected student.
  5. Delete: `deleteFaces`, then refresh the list.
  6. Check (`src/features/enrollment/pages/EnrollmentPage.test.jsx`).

---
### Step 148: `LiveAttendance`
- **Full File Path:** `marsad/frontend/src/features/attendance/components/LiveAttendance.jsx`
  (API calls in `features/attendance/services/attendance.service.js`)
- **Category:** AI
- **Dependencies:** Steps 96, 97, 145, 146.
- **Simple Explanation:** The instructor's screen while the camera takes attendance. It says
  plainly that **nothing is final** until Finalize, and keeps the instructor in charge:
  - borderline matches appear as suggestions to accept or dismiss (with both twins shown when
    relevant);
  - every mark can be overridden or confirmed;
  - the whole roster is visible, including who has not been seen.
- **Input / Output:**
  - **Inputs:** `{ sessionId, onClosed }`.
  - **Outputs:** The rendered session, the camera preview, and the buttons for
    `overrideRecord`, `confirmRecord`, `answerSuggestion`, `endAttendanceSession` and
    `finalizeAttendanceSession`.
- **Implementation Goal & Logic Flow:**
  1. `useAttendanceSession(id)` loads `{session, records, suggestions, not_yet_seen}`.
  2. `openEventStream`: on any event for this session, invalidate the query (refresh).
  3. `useCameraStream({connection: {token, sessionId}})`. Its `onAck` refreshes when an ack
     reports marks or suggestions.
  4. Each mutation refreshes on success. Finalize also stops the stream and calls `onClosed`.
  5. Check (`src/features/attendance/components/LiveAttendance.test.jsx`,
     `src/features/attendance/components/TwinSuggestion.test.jsx`).

---
### Step 149: Exam screens (`LiveExam`, `PairedCameras`, `CameraStation`)
- **Full File Path:**
  - `marsad/frontend/src/features/proctoring/pages/ProctoringPage.jsx`, with `components/LiveExam.jsx`,
    `components/PairedCameras.jsx` and `components/StartExam.jsx`
  - `marsad/frontend/src/features/proctoring/pages/CameraStationPage.jsx` and `components/Streaming.jsx`
  - API calls in `features/proctoring/services/proctoring.service.js`
- **Category:** Computer Vision / AI
- **Dependencies:** Steps 128, 136, 140, 145, 146.
- **Simple Explanation:**
  - **`LiveExam`** streams the exam page's own camera, shows arrivals and flags live, and offers:
    - close grace;
    - end;
    - confirm or dismiss for each flag;
    - "Flag incident" on a seat or a camera.
  - **`PairedCameras`** issues pairing codes for extra room cameras.
  - **`CameraStation`** is the page a tablet at the back of the hall opens. The pairing code is
    its whole credential, and it shows **no roster, no names and no events**.
- **Input / Output:**
  - **Inputs:** `examId`; for the station, a pairing code.
  - **Outputs:** Rendered screens; calls to `closeGraceWindow`, `endExam`, `reviewEvent`,
    `useFlagIncident`, `issueCameraCode` and `pairCamera`.
- **Implementation Goal & Logic Flow:**
  1. `LiveExam`:
     1. `useExam(id)`;
     2. `openEventStream`, refreshing on this exam's events;
     3. `useCameraStream({connection: {token, sessionId: examId, sessionKind: 'exam'}})`,
        refreshing when an ack reports arrivals or opened events.
  2. Flag incident: `flag.mutate(target)`, then show "Its clip appears under Flagged for review
     once recorded".
  3. `CameraStation`: `pairCamera(code)`, then render `Streaming`, which uses
     `useCameraStream({cameraOptions: 1280×720, connection: {cameraCode: code}})`.
  4. Check (`src/features/proctoring/pages/ProctoringPage.test.jsx`).

---
### Step 150: Clip review (`clip-state.js`, `clips.service.js`, the clip components)
- **Full File Path:** `marsad/frontend/src/features/proctoring/`: `utils/clip-state.js`,
  `services/clips.service.js`, `components/{ClipPanel,ClipCell,Decision,ReportClip}.jsx`,
  `hooks/useClipVideo.js` (one file until 2026-10-26: `clips/ClipPlayer.jsx`)
- **Category:** Computer Vision / AI
- **Dependencies:** Steps 123, 136, 149.
- **Simple Explanation:** Plays an evidence clip inside the platform, next to the Confirm and
  Dismiss buttons, with a marker where the flagged moment began.
  - The video is fetched with the token in the `Authorization` header, in byte ranges, and played
    from a local `blob:` URL that dies with the page. There is no public link to a clip anywhere.
  - Every state is described honestly: none, withheld, processing, failed, expired or ready.
  - Nothing here ever calls anything "cheating".
- **Input / Output:**
  - **Inputs:** a clip's metadata and the event.
  - **Outputs:**
    - **`utils/clip-state.js`:**
      - `clipView(clip)` returns `{kind, text}`;
      - `secondsLabel` returns text like `"1:02"`;
      - `markerPercent` returns the marker's position;
      - `keptUntil` returns the deletion date;
      - `streamPath`, `totalFromContentRange` and `recordingNotice`.
    - **`services/clips.service.js`:**
      - `fetchClipBlob` returns a `Blob`;
      - `useClip`, `useClipPolicy`, `useReviewFlag` and `useFlagIncident`.
    - **`components/`:** `Decision`, `ClipCell`, `ClipPanel` and `ReportClip`, one per file, with
      `hooks/useClipVideo.js`.
- **Implementation Goal & Logic Flow:**
  1. `clipView`:
     - no clip → `none`;
     - `!can_watch` → `withheld`;
     - otherwise switch on the status, giving a plain-English line for each.
  2. `fetchClipBlob`:
     1. loop on `fetch(url, {Authorization, Range: bytes=start-end})`;
     2. stop when the status is not 206, or the `Content-Range` total is reached;
     3. join the parts into a `video/mp4` Blob.
  3. `useClipVideo`: download once per opening (`gcTime: 0`), so each viewing is a fresh,
     logged request.
  4. `Decision` shows the Confirm and Dismiss buttons only while the event is `unreviewed`.
  5. Check (`utils/clip-state.test.js`, `services/clips.service.test.js`,
     `components/ReportClip.test.jsx`, `pages/ProctoringClips.test.jsx`).

---
### Step 151: `DropPrompts`
- **Full File Path:** `marsad/frontend/src/features/automation/components/DropPrompts.jsx`
  (API calls in `features/automation/services/automation.service.js`)
- **Category:** Automation
- **Dependencies:** Steps 84, 145.
- **Simple Explanation:** The dashboard item for drop decisions. It is **in the platform only**,
  never emailed, because it is a decision someone has to actively make. Prompts are grouped by
  course, and each decision is per student. There is no "drop all", because each Yes removes a
  person from a course at the registrar. When the SIS refuses a Yes, the error is shown and the
  prompt stays, so it can be retried.
- **Input / Output:**
  - **Inputs:** `useDropPrompts()` and `answerDropPrompt(request, id, {decision, reason})`.
  - **Outputs:** A rendered list, or nothing at all when there are no prompts.
- **Implementation Goal & Logic Flow:**
  1. `byCourse(prompts)` groups the prompts in the order the API returned them.
  2. Each prompt has Yes and No buttons and an optional reason.
  3. On success, invalidate the prompts and the notification log.
  4. Check (`src/features/automation/pages/Automation.test.jsx`).

---

# Part P — Offline evaluation (measuring the models)
Nothing in the running platform imports this part. It is how the team measured the models and
**set the thresholds** that Parts B, C and F use. It always runs the platform's own `mrsad_ml`
code, so what it measures is what the API runs.
- It never trains a model and never writes an image.
- Caches go to `~/.cache/mrsad_eval`, outside the repo.
- The results are in `marsad/docs/ML_EVALUATION.md`, `ML_PIPELINE.md` and `docs/*.json`.

Run it by hand from `marsad/ML`, using the backend's venv. The test suite never runs it.

---
### Step 152: Verification metrics (`_pair_scores`, `_tar_at_far`, `_eer`, `verification`)
- **Full File Path:** `marsad/ML/mrsad_ml/evaluation/metrics.py`
- **Category:** ML
- **Dependencies:** None (numpy only).
- **Simple Explanation:** How well does the model tell people apart? It compares every
  same-person pair of photos (genuine) with every different-person pair (impostor). It reports:
  - the **true-accept rate at a fixed false-accept rate** (FAR 0.01%, 0.1% and 1%);
  - the **equal error rate**;
  - what the platform's own accept and review thresholds mean on this data.
- **Input / Output:**
  - **Inputs:** `vectors (N,512)`, `mask` (which images have a face), `identities`,
    `enrollable`, and the keyword `accept` and `review`.
  - **Outputs:** A dict of counts, rates and thresholds.
- **Implementation Goal & Logic Flow:**
  1. `_pair_scores`:
     1. take the masked vectors and compute `V @ Vᵀ`;
     2. keep the upper triangle;
     3. genuine = the pairs with the same name, among the people who may be enrolled; impostor =
        the pairs with different names.
  2. `_tar_at_far`:
     1. sort the impostor scores, and allow `floor(far·n)` of them above the threshold;
     2. the threshold is the score just below those;
     3. TAR = the share of genuine scores above it.
  3. `_eer`: binary-search the threshold (60 iterations) until the false-accept rate equals the
     false-reject rate, and return their average.
  4. `verification` assembles every number, including `tar_at_accept`, `far_at_accept`,
     `tar_at_review` and `far_at_review`.

---
### Step 153: Simulated enrollment (`Enrolled`, `Gallery`, `_weakest_pair`, `build_gallery`)
- **Full File Path:** `marsad/ML/mrsad_ml/evaluation/metrics.py`
- **Category:** ML
- **Dependencies:** None.
- **Simple Explanation:** Enrolls every test person **the way the platform would**:
  - their first N photos with exactly one face;
  - the batch must pass the weakest-pair rule (Step 11);
  - their remaining photos become test queries.
  
  It also records why the others could not be enrolled.
- **Input / Output:**
  - **Inputs:** `vectors`, `mask`, `identities`, `enrollable`, `single_face`, and the keyword
    `photos` and `consistency`.
  - **Outputs:** `Gallery(enrolled: [Enrolled(name, student_id, enrollment, queries)],
    too_few_single_face_photos, refused_inconsistent, no_query_left,
    skipped_photos_not_single, weakest_pairs)`.
- **Implementation Goal & Logic Flow:**
  1. Group the image indexes by person.
  2. For each person:
     1. take the first `photos` single-face images, and count the skipped multi-face images;
     2. refuse the person if there are too few;
     3. refuse them if `_weakest_pair` is below `consistency`;
     4. skip them if they have no photos left over as queries;
     5. otherwise build `Enrolled`, with a stable `uuid5` id.

---
### Step 154: Roster identification (`_candidates`, `Tally`, `_classify_genuine`, `identification`)
- **Full File Path:** `marsad/ML/mrsad_ml/evaluation/metrics.py`
- **Category:** ML
- **Dependencies:** Steps 7, 9, 153.
- **Simple Explanation:** Simulates class rosters (for example 30 students). Each query photo is
  scored and decided exactly as the platform does it. The run counts:
  - correct accepts, wrong-person accepts, reviews and false rejects for enrolled students;
  - how often a face that is **not on the roster** (a stranger, or another class's student) is
    accepted as somebody.
- **Input / Output:**
  - **Inputs:** `vectors`, `gallery`, `unknown_pool`, `thresholds`, and the keyword
    `roster_size`, `rosters`, `unknown_per_roster`, `limit=2`, `seed=2026` and `combine`.
  - **Outputs:** `(Tally, rosters_used)`. `Tally.as_dict()` spells out the rates: true accept,
    wrong-person accept, genuine-to-review, false reject, unknown accept and unknown review.
- **Implementation Goal & Logic Flow:**
  1. `_candidates`: score each roster student with `student_score`, sort, and keep the top
     `limit`. This mirrors `best_per_student`.
  2. For each roster:
     1. draw it with a seeded random generator;
     2. build the outsiders: strangers, plus one photo each of enrolled people not on this
        roster;
     3. score every genuine query, counting rank-1 accuracy and the outcome class from
        `_classify_genuine`;
     4. score the sampled unknown faces.

---
### Step 155: `sessions` (K-of-T simulation)
- **Full File Path:** `marsad/ML/mrsad_ml/evaluation/metrics.py`
- **Category:** ML
- **Dependencies:** Steps 17, 154.
- **Simple Explanation:** Puts each roster student "in front of the camera" at 5 frames a second
  for 60 seconds, each frame one of their own photos chosen at random, and runs the platform's
  `AttendanceTracker`. It does the same for one outsider per roster. This measures:
  - how long marking takes (median and 95th percentile);
  - how often the wrong student is marked;
  - how often an outsider is marked as somebody.
- **Input / Output:**
  - **Inputs:** `vectors`, `mask`, `rosters`, `identities`, `thresholds`, and the keyword
    `confirm_k`, `window_seconds`, `fps=5`, `seconds=60`, `limit`, `seed` and `combine`.
  - **Outputs:** A dict: `students`, `marked_correctly`, `marked_as_someone_else`,
    `not_marked_in_60s`, `seconds_to_mark_median` and `p95`, `outsider_sessions`, and
    `outsiders_marked_as_a_student`.
- **Implementation Goal & Logic Flow:**
  1. Cache each `(roster, query)` decision.
  2. For each student, build a new tracker, then for each frame call
     `observe_decision(decided(...), now=start + frame/fps)`. Stop at `marked` and record the
     time and who was marked.
  3. Repeat for one outsider per roster.
  4. Summarise with `nanmedian` and `nanpercentile`.

---
### Step 156: The LFW test set (`lfw_dir`, `EvalSet`, `build`)
- **Full File Path:** `marsad/ML/evaluation/harness/lfw.py`
- **Category:** ML
- **Dependencies:** None.
- **Simple Explanation:** A fixed, public test set taken from LFW (Labeled Faces in the Wild):
  - people with at least 4 photos (at most 10 each), who may be enrolled;
  - 1,000 one-photo "strangers".
  
  It is fingerprinted, so a cache is never reused for a different selection.
- **Input / Output:**
  - **Inputs:** `build(*, min_images=4, cap=10, strangers=1000, folders_limit=None)`. Set
    `MRSAD_LFW_DIR` if LFW is somewhere else.
  - **Outputs:** `EvalSet(paths, identities, enrollable)`, with a `fingerprint` (16 hex
    characters) and a length.
- **Implementation Goal & Logic Flow:**
  1. `lfw_dir` defaults to `~/scikit_learn_data/lfw_home/lfw_funneled`. Exit with advice if it
     is missing; `evaluate_lfw_aligned.py` downloads it with no credentials.
  2. Go through the identity folders in sorted order and add the qualifying people.
  3. Pick strangers evenly from the one-photo identities.
  4. The fingerprint is the SHA-256 of `"identity/filename/enrollable"` lines.

---
### Step 157: Cached detection and embedding (`FaceRecord`, `ImageDetections`, `default_cache_dir`, `_subject_index`, `detect_image`, `detections`, `platform_crop`, `embeddings`, `check_against_platform`)
- **Full File Path:** `marsad/ML/evaluation/harness/faces.py`
- **Category:** Computer Vision / ML
- **Dependencies:** Steps 33, 37, 156.
- **Simple Explanation:** Runs the platform's detector and embedder over the test set, in two
  stages that are cached separately because they cost very different amounts:
  - **detection:** the boxes, probabilities and landmarks of every kept face;
  - **embedding:** one vector per image, for its subject (the face nearest the centre).
  
  `check_against_platform` re-runs the real pipeline on a sample, to prove the cached vectors are
  exactly what the API would compute.
- **Input / Output:**
  - **Inputs:** an `EvalSet`, the detector, crop and embed functions, and a cache folder.
  - **Outputs:**
    - `list[ImageDetections]`;
    - `(vectors (N,512), mask)`;
    - a dict of mismatch counts.
- **Implementation Goal & Logic Flow:**
  1. `detect_image`: call `detector.detect(rgb)`, record each `FaceRecord`, and pick the subject
     with `_subject_index` (the box centre nearest the image centre).
  2. `detections`: build a cache key from the format version, the set's fingerprint and the
     detector settings. Read the JSON if present; otherwise detect every image and write it.
  3. `embeddings`:
     1. use the cache key `emb-<variant>-<fingerprint>-<version>.npz`;
     2. crop the subject face of every image that has one, and embed in batches of 64;
     3. images with no face get a zero row and `mask=False`.
  4. `check_against_platform`: for about 40 images, run `detector.detect` and `embedder.embed`
     afresh and compare boxes and vectors, with a tolerance of 1e-5.

---
### Step 158: Per-frame cost (`_timed`, `lecture_frame`, `hall_frame`, `measure`)
- **Full File Path:** `marsad/ML/evaluation/harness/latency.py`
- **Category:** Computer Vision
- **Dependencies:** Steps 33, 35, 37, 156.
- **Simple Explanation:** What one frame costs on this CPU, stage by stage, with torch limited to
  the platform's 2 threads. It builds realistic frames: one face for a lecture, and N faces in
  rows for an exam hall. It then reports:
  - attendance = detect + embed;
  - exam pre-attendance = detect + embed + YOLO;
  - exam monitoring = detect + YOLO.
- **Input / Output:**
  - **Inputs:** photos, a seat count, and the warm-up and run counts.
  - **Outputs:** The median and 95th-percentile milliseconds per stage and per path.
- **Implementation Goal & Logic Flow:**
  1. `_timed`: run the warm-up calls, then time `runs` calls with `perf_counter`.
  2. `lecture_frame` puts one LFW face on a 640×480 frame; `hall_frame` lays out N faces on
     1280×720.
  3. `measure` times each stage and sums the three paths.

---
### Step 159: Proctoring evaluation (`Options`, `Label`, `Clip`, `Raised`, `ClipResult`, `_video_frames`, `_folder_frames`, `load_manifest`, `run_clip`, `score`, `summarise`)
- **Full File Path:** `marsad/ML/evaluation/harness/proctoring.py`
- **Category:** Computer Vision / AI
- **Dependencies:** Steps 22, 23, 25–27, 30.
- **Simple Explanation:** Runs the platform's seat checks and watcher over **labelled video
  clips** and scores the events raised, giving precision, recall and false alerts per hour, by
  event type.
  - **There is no labelled proctoring footage in the repo yet.** The harness is ready for it,
    and a synthetic smoke clip (Step 160) proves it runs.
  - It is also where the options (exclusive seats, `clear_after`, `min_hits`, and skipping YOLO
    on some frames) are compared.
- **Input / Output:**
  - **Inputs:**
    - a manifest JSON listing clips (a video file or a folder of frames) with labelled
      `{type, start, end}` events;
    - the face-box and scene functions;
    - `durations`, `process_fps` and `Options`.
  - **Outputs:** `ClipResult` per clip (raised, matched, false alerts, missed), and a summary
    dict.
- **Implementation Goal & Logic Flow:**
  1. `_video_frames` (OpenCV) and `_folder_frames` yield `(seconds, PIL image)` at the processing
     frame rate.
  2. `load_manifest` validates the event types against `ALL_TYPES`.
  3. `run_clip`, for each frame:
     1. faces;
     2. objects, reused between frames if `object_interval > 1`;
     3. the tracker, then `confirmed_people`;
     4. before `anchor_seconds`, give every track its own seat (a stand-in for
        pre-attendance);
     5. after that: `seat_observations`, then `watcher.observe(evaluated=seat_keys(seats))`,
        recording opened and closed events;
     6. at the end, `close_all`.
  4. `score`: an event matches the first unmatched label of the same type whose span (± a
     tolerance) contains its start. Anything left over is a false alert or a miss.
  5. `summarise`: precision, recall and false alerts per hour per type, plus the median delay
     from the label's start to the alert.

---
### Step 160: Evaluation scripts (`evaluate_lfw_aligned.py`, `derive_alignment_template.py`, `recognition_benchmark.py`, `quality_benchmark.py`, `proctoring_benchmark.py`, `measure_proctoring_throughput.py`)
- **Full File Path:** `marsad/ML/evaluation/` (one file per script)
- **Category:** ML / Computer Vision
- **Dependencies:** Steps 31–42, 152–159.
- **Simple Explanation:** The command-line tools that produced the platform's numbers. Each one's
  docstring says how to run it.

  | Script | What it measures | What it produced |
  |---|---|---|
  | `evaluate_lfw_aligned.py` | The standard LFW 10-fold verification, with real MTCNN detection and alignment, comparing the fine-tuned checkpoint with stock VGGFace2 | Decision D-ML-7 (use stock VGGFace2) and the accept threshold |
  | `derive_alignment_template.py` | Where MTCNN's landmarks sit in the platform crop, on LFW people the benchmark never uses | `MTCNN_TEMPLATE` (Step 31), copied in by hand |
  | `recognition_benchmark.py` | Verification, rosters and K-of-T for a pipeline *variant* (`baseline`, `flip-tta`, `align-arcface`, `align-mtcnn`, `align-mtcnn+flip`), optionally with latency | `docs/ml_pipeline_results.json`, experiments R-TTA and R-COMBINE |
  | `quality_benchmark.py` | The quality gate on ordinary photos and on six synthetic degradations, and what a bad photo costs a roster | The `QualityConfig` bounds (R-QUALITY) |
  | `proctoring_benchmark.py` | `--manifest` (labelled clips), `--throughput`, or `--smoke` (a synthetic 110-second clip with known events, which proves the harness runs; it is **not** an accuracy number) | The proctoring entry in the results JSON |
  | `measure_proctoring_throughput.py` | Frames per second for 1–16 seats, pre-attendance against monitoring | `docs/proctoring_throughput.json` |
- **Input / Output:**
  - **Inputs:** Command-line flags (`--out`, `--variant`, `--limit`, `--models`,
    `--margin-scan`, `--seats`, `--threads`, `--cache-dir` and so on).
  - **Outputs:** JSON merged into the results files under `marsad/docs`.
- **Implementation Goal & Logic Flow:**
  1. `evaluate_lfw_aligned.py`:
     1. `read_pairs` reads the standard LFW pairs;
     2. `align` uses the most confident MTCNN face, or a counted centre-crop fallback;
     3. `similarities`: detect once, then embed with every model;
     4. `ten_fold` takes each fold's threshold from the other nine folds;
     5. it also computes `equal_error_rate` and `tar_at_far`, and `margin_scan` picks the crop
        margin.
  2. `recognition_benchmark.variant_pipeline(name, detector, embedder)` returns the crop
     function, the embed function, a function to embed a frame's faces, and the
     `model_version`. Aligned or flipped variants get a derived version (Step 4).
  3. Each script merges its results into the JSON file keyed by variant or label, so one file
     holds every experiment.
  4. Run them from `marsad/ML`, for example:
     ```bash
     ../backend/.venv/Scripts/python evaluation/recognition_benchmark.py --variant baseline --out ../docs/ml_pipeline_results.json
     ```

---

# Part Q — Offline training (Colab only)
> **Never run this on the development machine.** It has no usable GPU. Model work means
> handing this notebook to the team to run in Google Colab, then waiting for them to return the
> weights. Weights (`*.pth`, `*.pt`) are never committed. The full rule is in `marsad/CLAUDE.md`,
> "Training and fine-tuning: never run locally".

The notebook `marsad/ML/senior.ipynb` fine-tunes the face embedder with an ArcFace head on a
250-identity subset of the WebFace dataset (Kaggle `yakhyokhuja/webface-112x112`). It is kept as the record of that experiment. The
fine-tuned checkpoint measured **worse** than stock VGGFace2 on aligned LFW, so the platform
uses stock weights by default (decision D-ML-7). Cells 0–2 are an earlier first attempt; cell 3
is the consolidated pipeline that the steps below describe.

---
### Step 161: The first attempt (cells 0–2: `build_subset`, `ArcMarginProduct`, `load_image`, `get_embedding`, `parse_pairs_file`, `compute_similarities`, `evaluate`, `false_accept_reject_at_thresholds`)
- **Full File Path:** `marsad/ML/senior.ipynb` (cells 0, 1, 2)
- **Category:** ML
- **Dependencies:** None inside the platform. It needs Colab, facenet-pytorch and Kaggle.
- **Simple Explanation:** The original two-script workflow: train, then evaluate on LFW. It is
  kept for the record.
  - Its LFW numbers (87.90% accuracy, EER 12.32%) were measured **without face detection or
    alignment**: images were resized straight to 160×160. They are therefore not a valid basis
    for thresholds, which is why `evaluate_lfw_aligned.py` (Step 160) exists.
  - Cell 1 only checks that facenet-pytorch imports.
- **Input / Output:**
  - **Inputs:** The WebFace and LFW downloads.
  - **Outputs:** A checkpoint and printed metrics.
- **Implementation Goal & Logic Flow:**
  1. Do not extend these cells. Cell 3 replaces them with one consistent pipeline.

---
### Step 162: Set-up (`Config`, `set_seed`, `setup_environment`, `build_subset`)
- **Full File Path:** `marsad/ML/senior.ipynb` (cell 3, sections 1–3)
- **Category:** ML
- **Dependencies:** None.
- **Simple Explanation:**
  - `Config` holds every training setting in one place: paths, a 250-identity subset with at
    least 20 images each and 4 validation images per identity, 160-pixel images, batch size 64,
    15 epochs, learning rates, AMP, and the ArcFace scale (32) and margin (0.35, warmed up over
    3 epochs).
  - The helpers fix the random seed, mount Google Drive, fetch the Kaggle WebFace dataset, and
    copy the identities with the most images into a training subset.
- **Input / Output:**
  - **Inputs:** `Config()` and a `kaggle.json` uploaded in Colab. Never commit that file; it is a
    credential.
  - **Outputs:** The resolved raw data folder, and the number of identities selected.
- **Implementation Goal & Logic Flow:**
  1. `set_seed` seeds `random`, `numpy` and torch (including CUDA).
  2. `setup_environment`:
     1. mount Drive and create the checkpoint folder;
     2. put `kaggle.json` in place with mode 600;
     3. download `yakhyokhuja/webface-112x112` if it is not already present;
     4. resolve the dataset root.
  3. `build_subset`: count the images per identity, keep those with at least `min_images`,
     sort by count, take the top N, and copy them into the subset folder. If a valid subset
     already exists, reuse it.

---
### Step 163: Augmentation (`SimulateLowResolution`, `build_transforms`)
- **Full File Path:** `marsad/ML/senior.ipynb` (cell 3, section 4)
- **Category:** Computer Vision / Feature Engineering
- **Dependencies:** Step 162.
- **Simple Explanation:** Makes the training images look like classroom webcam frames:
  - different lighting;
  - slightly turned heads;
  - blur;
  - low resolution;
  - partly hidden faces (hair, a hand).
  
  The validation transform only resizes and normalises. The normalisation is `(x/255 − 0.5) /
  0.5`, exactly what the platform's embedder uses (Step 37).
- **Input / Output:**
  - **Inputs:** `cfg` and `train: bool`.
  - **Outputs:** A `transforms.Compose`.
- **Implementation Goal & Logic Flow:**
  1. `SimulateLowResolution(min_scale=0.35, max_scale=0.8, p)`: with probability `p`, shrink the
     image by a random scale, then enlarge it back to its original size.
  2. The training transform, in order:
     1. resize to 160;
     2. horizontal flip (p 0.5);
     3. colour jitter (p 0.6);
     4. rotation up to 12° (p 0.4);
     5. Gaussian blur (p 0.25);
     6. low resolution (p 0.25);
     7. `ToTensor`;
     8. `Normalize(0.5, 0.5)`;
     9. random erasing (p 0.2).

---
### Step 164: Data split (`build_datasets_and_loaders`, `check_identity_overlap`)
- **Full File Path:** `marsad/ML/senior.ipynb` (cell 3, section 5)
- **Category:** ML
- **Dependencies:** Steps 162, 163.
- **Simple Explanation:**
  - Holds out a few images **of each identity** for validation, so every epoch gets a real
    in-distribution check.
  - Confirms that no training identity also appears in LFW. Overlap would make the LFW score a
    lie (data leakage).
- **Input / Output:**
  - **Inputs:** `cfg`; the training identity names and the LFW folder.
  - **Outputs:** `(train_loader, val_loader, num_classes, class_names)`; a printed overlap check.
- **Implementation Goal & Logic Flow:**
  1. Group the `ImageFolder` samples by class. With a seeded shuffle, hold out
     `min(val_per_identity, max(1, n // 10))` images per class.
  2. Make two `ImageFolder` views of the same files, with the training and validation
     transforms, wrapped in `Subset`s.
  3. Build `DataLoader`s: the training loader shuffles and uses `drop_last`; both use
     `pin_memory`.
  4. `check_identity_overlap`: intersect the training names with the LFW folder names, and warn
     if any are shared.

---
### Step 165: `ArcMarginProduct` (the ArcFace head)
- **Full File Path:** `marsad/ML/senior.ipynb` (cell 3, section 6)
- **Category:** ML
- **Dependencies:** None (torch).
- **Simple Explanation:** A training-only layer that teaches the embedder to cluster each person
  tightly. It adds an angle margin `m` to the correct class before the softmax, so the model must
  separate identities by a clear angle. It is thrown away after training; the platform loads only
  the backbone (Step 36 strips its `logits.*` keys).
- **Input / Output:**
  - **Inputs:** `ArcMarginProduct(in_features=512, out_features=num_classes, s=32, m)`, then
    `forward(embeddings, labels)`.
  - **Outputs:** Scaled logits, shape `(B, num_classes)`.
- **Implementation Goal & Logic Flow:**
  1. The weight has shape `(classes, 512)`, with Xavier initialisation.
  2. `set_margin(m)` precomputes `cos m`, `sin m`, `th = cos(π − m)` and `mm = sin(π − m)·m`.
     It is called once per epoch, for the margin warm-up.
  3. In `forward`:
     1. `cosine = normalize(emb) · normalize(W)ᵀ` and `sine = sqrt(clamp(1 − cos², 1e-9))`;
     2. `phi = cos·cos_m − sin·sin_m`, which is `cos(θ + m)`;
     3. use `phi` where `cos > th`, otherwise `cos − mm` (the standard stability guard);
     4. one-hot mix: `phi` for the true class and `cos` for the others, then multiply by `s`.

---
### Step 166: Model and embedding helpers (`build_model`, `l2_normalize`, `embed_batch`, `embed_image_path`)
- **Full File Path:** `marsad/ML/senior.ipynb` (cell 3, sections 6–7)
- **Category:** ML
- **Dependencies:** Steps 162, 165.
- **Simple Explanation:**
  - `build_model` starts from the pretrained VGGFace2 InceptionResnetV1 and **unfreezes only its
    last block** (`block8`, `last_linear`, `last_bn`). Small nudges preserve what the network
    already knows.
  - The embedding helpers are the single definition of "how to embed an image", shared by the
    validation loop and the LFW evaluation.
- **Input / Output:**
  - **Inputs:** `cfg`, `num_classes`; `backbone`, images or a file path, a transform, a device.
  - **Outputs:**
    - `build_model` returns `(backbone, arc_head with m=0, trainable backbone params)`;
    - `l2_normalize` and `embed_batch` return unit vectors;
    - `embed_image_path` returns a numpy vector.
- **Implementation Goal & Logic Flow:**
  1. Freeze every parameter, then unfreeze those whose name contains `block8`, `last_linear` or
     `last_bn`. Print the trainable count.
  2. `embed_batch`: `eval()`, then `l2_normalize(backbone(images))`, under `no_grad`.

---
### Step 167: `build_optimizer_and_scheduler`
- **Full File Path:** `marsad/ML/senior.ipynb` (cell 3, section 8)
- **Category:** ML
- **Dependencies:** Step 166.
- **Simple Explanation:** Uses two learning rates: tiny for the pretrained backbone (1e-5) and
  larger for the new head (4e-4). The schedule is a linear warm-up followed by a cosine decay.
- **Input / Output:**
  - **Inputs:** the backbone params, the head params, `cfg`, `steps_per_epoch`.
  - **Outputs:** `(AdamW optimizer, SequentialLR scheduler)`.
- **Implementation Goal & Logic Flow:**
  1. Create `AdamW` with two parameter groups and weight decay.
  2. Warm up with `LinearLR(start_factor=0.1)` for `warmup_epochs × steps`.
  3. Then use `CosineAnnealingLR` for the remaining steps, joined with `SequentialLR` at the
     milestone.

---
### Step 168: `Trainer`
- **Full File Path:** `marsad/ML/senior.ipynb` (cell 3, section 9)
- **Category:** ML
- **Dependencies:** Steps 164–167.
- **Simple Explanation:** Runs the training. It uses:
  - mixed precision and gradient clipping;
  - the margin warm-up (0 → 0.35 over 3 epochs);
  - a validation pass every epoch;
  - checkpoints saved every epoch, with `best.pth` chosen by validation loss;
  - resume from the latest epoch if Colab disconnects.
- **Input / Output:**
  - **Inputs:** `Trainer(backbone, arc_head, optimizer, scheduler, cfg)`, then
    `fit(train_loader, val_loader)`.
  - **Outputs:** The path of `best.pth`. It also writes a metrics `.jsonl` and per-epoch
    checkpoints to Drive.
- **Implementation Goal & Logic Flow:**
  1. `_current_margin(epoch)`: `m_final × (epoch+1) / warmup_epochs` during the warm-up, then
     `m_final`.
  2. `train_one_epoch`:
     1. `set_margin`;
     2. for each batch, run under autocast: `l2_normalize(backbone(x))`, then the head, then the
        cross-entropy loss;
     3. scale the loss, unscale the gradients, clip them to 5.0, step, update the scaler, and
        step the scheduler.
  3. `validate`: the same forward pass under `no_grad`, returning the loss and accuracy.
  4. `_save_checkpoint` saves `{epoch, backbone_state_dict, arc_head_state_dict,
     optimizer_state_dict, val_loss}`. The platform's `_unwrap` (Step 36) accepts this shape.
  5. `resume_if_available` loads the latest `epoch_*.pth`. If the optimizer's structure changed,
     it keeps going with a fresh optimizer state.

---
### Step 169: Notebook evaluation and entry point (`locate_lfw_dataset`, `parse_pairs_file`, `compute_similarities`, `evaluate_verification`, `compute_far_frr`, `compute_eer`, `run_lfw_evaluation`, `main`)
- **Full File Path:** `marsad/ML/senior.ipynb` (cell 3, sections 10–11)
- **Category:** ML
- **Dependencies:** Steps 162–168.
- **Simple Explanation:** After training, this loads the **best** checkpoint, exports a bare
  backbone `state_dict` (`finetuned_facenet_arcface_final.pth`), checks for identity overlap, and
  runs a 10-fold LFW verification with the EER and FAR/FRR at fixed thresholds. Like cells 0–2,
  it uses no detection or alignment. The authoritative comparison is Step 160's
  `evaluate_lfw_aligned.py`.
- **Input / Output:**
  - **Inputs:** `main(cfg=CFG)`.
  - **Outputs:** The exported weights on Drive, and a dict with `mean_acc`, `std_acc`, `eer`,
    `eer_threshold` and `far_frr`.
- **Implementation Goal & Logic Flow:**
  1. `main`:
     1. set up and build the subset;
     2. build the loaders, the model, the optimizer and the trainer;
     3. `fit`;
     4. load `best.pth`;
     5. `torch.save(backbone.state_dict(), .../finetuned_facenet_arcface_final.pth)`;
     6. `check_identity_overlap`, then `run_lfw_evaluation`.
  2. `locate_lfw_dataset`: download with kagglehub, find `pairs.txt` (falling back to a mirror
     copy) and the image folder.
  3. `evaluate_verification`: `KFold(10)`. For each fold, scan thresholds from −1 to 1 in steps
     of 0.01 on the training part, then score the test part.
  4. `compute_eer`: scan in steps of 0.001 for the smallest |FAR − FRR|.

---
### Step 170: Hand-off: from a trained checkpoint to the running platform
- **Full File Path:**
  - `marsad/backend/.env` (`FACE_CHECKPOINT_SOURCE`, `FACE_CHECKPOINT_PATH`)
  - `marsad/ML/mrsad_ml/embedding/facenet.py` (`FaceEmbedder.from_checkpoint`)
- **Category:** ML
- **Dependencies:** Steps 36, 37, 41, 53, 55, 141, 160, 169.
- **Simple Explanation:** How newly trained weights reach production, safely:
  1. The team runs the notebook in Colab and hands back the `.pth` file. It is never committed.
  2. Someone evaluates it **with the platform's own pipeline** (Step 160) against the current
     model.
  3. Only if it is better, set `FACE_CHECKPOINT_SOURCE=finetuned` and `FACE_CHECKPOINT_PATH`.
  4. On startup, the strict load either succeeds or fails loudly. The new `model_version` (the
     file's SHA-256) means **every student must be re-enrolled**: old vectors are never compared
     with new ones, and the startup warning (Step 141) says how many students are affected.
- **Input / Output:**
  - **Inputs:** A `.pth` file and two environment variables.
  - **Outputs:** A running platform on the new model, or a clear 503 with the reason.
- **Implementation Goal & Logic Flow:**
  1. Confirm that `.gitignore` covers `*.pth` before the file lands in the repo folder.
  2. Run `evaluate_lfw_aligned.py --models finetuned,vggface2`, and compare TAR at
     FAR 0.1% / 1% and the thresholds.
  3. If the thresholds move, update `MatchingConfig` (Step 5) **and** the backend's `MATCH_*`
     defaults (Step 43) together; the tests pin them to each other.
  4. Switch the settings and restart. Check that `/api/health` says `face_recognition: ready`,
     and read the stale-enrollment warning.
  5. Re-enroll the students. Photos are never stored, so there is nothing to re-embed from.

---

## The build order on one page

| # | Build | Steps | You can test it when |
|---|---|---|---|
| 1 | ML foundations and pure logic | 1–30 | always: these need no model and no database |
| 2 | The models and pipelines | 31–42 | the weights are cached (VGGFace2 and YOLO11n download once) |
| 3 | Model serving | 43–53 | `pool.start()` returns a `model_version` |
| 4 | Recognition and enrollment | 54–65 | the enroll, verify and duplicate API tests pass |
| 5 | Notifications and automation | 66–84 | the worked example passes (Step 78) |
| 6 | Live attendance | 85–98 | three frames of an enrolled face mark the student |
| 7 | Exams, clips and live proctoring | 99–138 | a phone in a seat for 3 s raises an event with a clip |
| 8 | Composition | 139–142 | the API starts, `/api/health` is `ok`, and the ticker runs |
| 9 | The browser | 143–151 | the webcam streams, and the marks and flags appear live |
| 10 | Offline evaluation and training | 152–170 | only when the models or thresholds change |

## Where the numbers come from

| Number | Value | Measured by |
|---|---|---|
| Accept / review / margin | 0.47 / 0.39 / 0.05 | `evaluate_lfw_aligned.py`, `recognition_benchmark.py` (`docs/ML_EVALUATION.md`, `docs/ML_PIPELINE.md`) |
| K-of-T | 3 within 10 s | `metrics.sessions` (Step 155) |
| Enrollment agreement | 0.60 (weakest pair) | `metrics.build_gallery` (Step 153) |
| Same-photo duplicate | 0.97 | `docs/ARCHITECTURE.md` §5.9 |
| Quality-gate bounds | see Step 5 | `quality_benchmark.py` (R-QUALITY) |
| Proctoring durations | 25 / 6 / 3 s, cooldown 60 s | Phase 8 design (`docs/ARCHITECTURE.md` §8); labelled footage is still needed to measure them |
| Frames per second | 2–7 on CPU | `measure_proctoring_throughput.py` |
