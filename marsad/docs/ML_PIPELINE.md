# ML pipelines — architecture, measurements and experiments

**Started:** 2026-10-14. **Scope:** the `mrsad_ml` package and the backend's call sites into it.
The decided model is unchanged: stock VGGFace2 InceptionResnetV1 (D-ML-7,
[ML_EVALUATION.md](ML_EVALUATION.md), which stays the record of that decision and is not edited).
Nothing was trained; every number below comes from CPU inference on public data.

**Raw numbers:** [ml_pipeline_results.json](ml_pipeline_results.json), one entry per run.

---

## 1. The pipelines as they run

### Recognition (attendance, and exam arrivals)
1. A JPEG frame reaches an inference worker process (spawned; 1 worker, 2 torch threads).
2. **Detection** (`MtcnnFaceDetector`): every face of at least 40 px with probability ≥ 0.95,
   with its five landmarks.
3. **Crop**: MTCNN's box plus a 20 px margin, resized to 160×160. No rotation correction.
4. **Embedding** (`FaceEmbedder`, stock VGGFace2): `(x/255 − 0.5)/0.5`, a 512-d unit vector.
   `model_version` is the SHA-256 of the weights.
5. **Search** (backend, pgvector): this session's roster only, the same `model_version` only;
   each student's best enrollment photo; the top two students kept.
6. **Decision** (`decide`): accept at ≥ `MATCH_ACCEPT` (0.47) when the top student leads the
   runner-up by ≥ `MATCH_MARGIN` (0.05); review (an instructor suggestion) at ≥ `MATCH_REVIEW`
   (0.39); otherwise nothing.
7. **K-of-T** (`AttendanceTracker`): `CONFIRM_K` (3) accepts within `CONFIRM_WINDOW_SECONDS` (10)
   mark the student present, `marked_by=ai`, with the best similarity as its confidence. A review
   never counts toward K.

Enrollment: 3–5 photos, each with exactly one face; every pair of photos must agree at
≥ `ENROLL_CONSISTENCY` (0.60); one vector per photo is stored with its `model_version`.

### Proctoring (exams)
1. Each frame: MTCNN faces (embedded only during pre-attendance), and YOLO11n people
   (≥ 0.35) and phones (≥ 0.25) at 640 px.
2. **Seat zones**: a face recognised during pre-attendance anchors its student's seat to the
   person box that holds it; later recognitions re-anchor it, smoothed.
3. **Per-seat checks** (`proctoring/checks.py`, run by the API and the harness alike): more than
   one person in the seat; a person in the seat with no face inside them; a phone overlapping the
   seat. A phone in no seat is reported with no student.
4. **Watcher**: a condition becomes an event after 25 s (face not visible), 6 s (two people) or
   3 s (phone); gaps up to 5 s are tolerated; 60 s of quiet follows a closed event.
5. Events are stored `unreviewed`: flagged for review, for an instructor to confirm or dismiss.
   Nothing decides that anybody cheated.

## 2. The evaluation harness (`ML/evaluation/`)

| | |
|---|---|
| `recognition_benchmark.py` | verification, roster identification and K-of-T sessions on a fixed LFW subset, plus per-frame latency |
| `proctoring_benchmark.py` | event precision, recall and false alerts per hour on labelled clips (manifest format in `harness/proctoring.py`); per-frame cost |
| `harness/` | the data set, cached detection and embedding, latency frames, the clip runner |
| `mrsad_ml/evaluation/metrics.py` | the metrics themselves, computed with the platform's own `decide` and `AttendanceTracker` |

- **Data**: 4,989 LFW images — 610 people with at least 4 photos (capped at 10 each) and 1,000
  single-photo strangers who can never be enrolled. Chosen deterministically.
- **Fidelity**: the harness's detections and vectors are checked against the platform's own
  `detect` and `embed` on a sample every baseline run (0 differences; vectors equal to 6e-8).
- **Rosters**: a student is enrolled from their first three single-face photos and must pass the
  0.60 consistency rule; their other photos are queries. Each roster also sees faces of people not
  on it (strangers, and enrolled people from other rosters).
- **Sessions**: a student sits in front of the camera for 60 s at 5 frames a second, each frame
  one of their photos; then one outsider per roster does the same.
- **Caches** live in `~/.cache/mrsad_eval`, outside the repository; no image is written anywhere.
- **What LFW is not**: press photos of adults, often years apart. A classroom differs (angle,
  distance, one sitting), so these numbers rank pipelines; they do not predict a classroom.

There is **no labelled proctoring footage** in the repository, so there is no proctoring
precision, recall or false-alerts-per-hour number here. The harness is ready for it.

## 3. Baseline (before any change)

**Verification**, all pairs: 12,856 genuine, 12.4 million impostor.

| | |
|---|---|
| TAR @ FAR 0.01% / 0.1% / 1% | 84.8% / 95.9% / 99.2% |
| Thresholds at those FARs | 0.674 / **0.563** / 0.420 |
| EER | 0.89% |
| At `MATCH_ACCEPT` 0.47 | TAR 98.6%, **FAR 0.48%** |
| At `MATCH_REVIEW` 0.39 | TAR 99.3%, FAR 1.5% |

`MATCH_ACCEPT` was set as "the FAR = 0.1% threshold" from LFW's 3,000 listed impostor pairs
(ML_EVALUATION.md). With 12.4 million pairs the FAR = 0.1% point is 0.563, and at 0.47 the FAR is
0.48%. The tail is not label noise: single-face photos alone give the same 0.47%, and it is spread
over almost every image, densest among similar-looking people of one demographic.

**Identification** (rosters of 30 students × 400, and 200 × 50):

| | 30 | 200 |
|---|---|---|
| Rank-1 | 99.82% | 99.59% |
| Genuine accepted as the right student | 99.58% | 99.16% |
| Genuine accepted as another student | 8 of 42,581 | 37 of 35,998 |
| Genuine to review / rejected | 0.22% / 0.19% | 0.69% / 0.04% |
| **Unknown face auto-accepted as a roster student** | **16.3%** | **32.5%** |
| Unknown face to review | 32.9% | 61.2% |

**K-of-T sessions**: 2,999 of 3,000 students marked (median 0.4 s, none as another student);
**30 of 100 outsiders got a roster student marked present**. Matching one face against
30 students × 3 photos is 90 comparisons, which turns 0.48% per comparison into 16% per frame.

**Enrollment**: 530 of 610 people enroll; 64 are refused by the consistency rule (LFW photos span
years; one enrollment sitting does not), 16 lack three single-face photos.

**Latency** (2 threads, median ms): lecture frame (1 face, 640×480) detect 78 + embed 82 = 160;
exam monitoring 151 (6.6 fps). Hall of 16 faces (1280×720): attendance frame 1,116; monitoring
562 (1.8 fps). YOLO is about 70 ms regardless.

## 4. Step 1 — the architecture (no behaviour change)

```
mrsad_ml/
  __init__.py        the one public surface (model-backed names load lazily: no torch in the API)
  config/            every threshold, duration and model name as typed settings
  protocols.py       FaceDetector, Embedder, Matcher, ObjectDetector
  detection/         faces.py (MtcnnFaceDetector), objects.py (YoloObjectDetector)
  alignment/         similarity.py (five-point alignment; an option, see below)
  embedding/         facenet.py (FaceEmbedder), versions.py (derived_version),
                     tta.py (flip averaging; an option)
  quality/           checks.py (enrollment quality measurements and verdict; ENROLL_QUALITY_GATE)
  matching/          decision.py (decide, ThresholdMatcher), confirmation.py (K-of-T),
                     scoring.py (max / mean / centroid; MATCH_COMBINE)
  proctoring/        events, geometry, seats, tracker, rules, checks, watcher
  pipelines/         recognition.py, proctoring.py (composition only; typed results)
  loader.py          ModelLoader: each model built once, lazily, logged
  evaluation/        metrics.py (used by ML/evaluation/, never by the API)
```

- **Batch S1a** moved every definition into the layers verbatim (66 of 66 identical syntax
  trees) and made the backend and its tests import only `from mrsad_ml import ...`.
- **Batch S1b** added the config, the protocols, the loader, the pipelines and typed results, and
  moved the per-seat checks out of the backend (`_watch_seats`), so the API and the harness run
  one implementation. The concrete detectors became `MtcnnFaceDetector` and
  `YoloObjectDetector`; detection now also returns MTCNN's five landmarks (same boxes, same crops).
- **Proved unchanged** after each batch: backend pytest (the 561 existing ids, same outcomes, plus
  20 new tests), OpenAPI and the route table byte-identical, the golden accuracy check (19,069
  numbers through the real backend path) identical, and the harness's baseline numbers identical.

## 5. Step 2 — the experiments, one change at a time

**The rule** (from the brief): a change is accepted only if no baseline metric gets worse and at
least one target metric gets better. It is read strictly here. Where two settings were close, a
**paired** comparison decided: the same 400 rosters and the same 42,581 genuine and 24,000
unknown queries, decided both ways, counting every query whose outcome changes.

Every experiment is switchable: a setting in `mrsad_ml/config` (and the backend's environment
where the platform uses it) or a harness `--variant`. Rejected ones stay available for a
re-measurement on classroom data, and are off.

### 5.1 The decision rule (R-THRESH, R-MARGIN, R-COMBINE): vectors unchanged

These change only how stored vectors are compared, so they need no re-enrollment.

Rosters of 30 students × 400 and 200 × 50; K-of-T sessions of 3,000 students and 100 outsiders.
"Outsiders marked" = outsiders who got a roster student marked present within 60 s.

| Run | Accept / review | Genuine accepted | Wrong student accepted | Genuine below review | Unknown accepted | Unknown to review | Unknown accepted, 200 roster | Rank-1 (30 / 200) | Not marked in 60 s | Outsiders marked |
|---|---|---|---|---|---|---|---|---|---|---|
| **baseline (max)** | 0.47 / 0.39 | 99.58% | 8 | 0.19% | 16.3% | 32.9% | 32.5% | 99.82 / 99.59 | 1 | 30 |
| max | 0.50 | 99.45% | 4 | 0.19% | 11.4% | 37.8% | 27.6% | same | 2 | 25 |
| max | 0.53 | 99.27% | 3 | 0.19% | 7.2% | 42.0% | 20.6% | same | 9 | 15 |
| max | 0.563 (FAR 0.1%) | 98.99% | 1 | 0.19% | 4.2% | 45.0% | 14.2% | same | 13 | 6 |
| max | 0.60 | 98.82% | 1 | 0.19% | 2.3% | 47.0% | 7.9% | same | 16 | 3 |
| max, margin 0.10 | 0.47 | 99.28% | 5 | 0.19% | 11.8% | 37.5% | 12.2% | same | 1 | 26 |
| **mean** | 0.47 / 0.39 | 99.51% | 3 | 0.28% | **7.4%** | **18.0%** | 21.0% | 99.84 / 99.69 | 2 | **14** |
| mean | 0.46 / 0.37 | 99.56% | 3 | 0.23% | 8.6% | 23.9% | 22.9% | 99.84 / 99.69 | 2 | 14 |
| mean | 0.45 / 0.37 | 99.56% | 4 | 0.23% | 9.8% | 22.6% | 24.7% | 99.84 / 99.69 | 2 | 16 |
| mean | 0.44 / 0.36 | 99.56% | 6 | 0.23% | 11.3% | 25.2% | 26.7% | 99.84 / 99.69 | 2 (1 marked as someone else) | 20 |
| mean | 0.50 | 99.21% | 1 | 0.28% | 4.6% | 20.8% | 14.8% | 99.84 / 99.69 | 9 | 8 |
| mean | 0.53 | 98.86% | 1 | 0.28% | 2.7% | 22.7% | 9.7% | 99.84 / 99.69 | 18 | 6 |
| centroid | 0.47 / 0.39 | 99.59% | 10 | 0.22% | 11.6% | 23.3% | 27.9% | 99.84 / 99.71 | 2 | 19 |
| centroid | 0.53 | 99.39% | 2 | 0.22% | 5.0% | 30.0% | 16.3% | 99.84 / 99.71 | 9 | 8 |

- **Thresholds alone** (R-THRESH) trade genuine students for strangers one for one: every stricter
  `MATCH_ACCEPT` leaves more students unmarked. **Not changed.** The finding is recorded instead:
  0.47 is FAR 0.48% per comparison, not 0.1%.
- **A wider margin** (R-MARGIN, 0.10) costs 1.4 points of genuine accepts in a 200-student roster
  (99.16% → 97.77%) for less than the gain of `accept 0.50`. **Rejected.**
- **Scoring by the mean of a student's photos** (R-COMBINE) is the best measured rule: at equal
  unknown-accept rates it keeps more genuine accepts than "max" (7.4% unknowns accepted: 99.51%
  against 99.27%; about 4.5%: 99.21% against 98.99%), rank-1 improves, wrong-student accepts fall
  from 8 to 3, and the instructor sees half as many false suggestions.

**Paired, max against mean at 0.47 / 0.39:**

| Genuine queries (42,581) | | Unknown queries (24,000) | |
|---|---|---|---|
| accepted → review | 45 | accepted → rejected | 416 |
| **wrong student accepted → review** | 5 | accepted → review | 1,843 |
| review → accepted (right student) | 15 | review → accepted | 122 |
| review → rejected | 40 | review → rejected | 5,307 |
| accepted → rejected | **0** | unchanged | 16,312 |

At 0.45 / 0.37 the genuine side moves less (22 accepted → review, 15 review → accepted, 17 review
→ rejected; 18 people touched) and unknown accepts still fall from 16.3% to 9.8%. Centroid at
0.47 gains 7 genuine accepts net but adds 2 wrong-student accepts.

**Decision.** Nothing passes the strict rule: every setting that cuts unknown accepts also moves a
few genuine frames (0.02–0.07% of them) from accept to review, and leaves one more student in
3,000 unmarked after 60 s. So **the platform's default stays `max` at 0.47 / 0.39**, and the
rule is a setting, `MATCH_COMBINE` (`max` | `mean` | `centroid`; `MatchingConfig.combine`),
computed in the pgvector query and pinned to the numpy reference by a test.

**Recommended for the team's decision:** `MATCH_COMBINE=mean` with the current thresholds. It
halves the unknown faces auto-accepted (16.3% → 7.4%) and the outsiders who get a student marked
(30 → 14 in 100), and cuts wrong-student accepts from 8 to 3, at the cost above: about 1 genuine
frame in 1,400 goes to the instructor's review list instead of being accepted. No re-enrollment.
LFW makes that cost look larger than a classroom will: its enrollment photos span years, so a
query often matches only one of them, which "mean" penalises and one sitting does not.

### 5.2 Changing the vector (R-TTA, R-ALIGN)

| Variant | TAR @ FAR 0.01% / 0.1% / 1% | EER | Enrolled (of 610) | Genuine accepted (30) | Wrong student (30) | Unknown accepted (30) | Outsiders marked |
|---|---|---|---|---|---|---|---|
| **baseline** (box crop) | 84.8 / 95.9 / 99.17 | 0.89% | 530 | 99.58% | 8 | 16.3% | 30 |
| flip-TTA (box crop + mirror image) | 86.1 / 96.3 / 99.23 | 0.85% | 536 | 99.60% | 8 | 16.9% | 26 |
| five-point, MTCNN template | 81.7 / 94.8 / 99.14 | 0.94% | 503 | 99.59% | 13 | 17.0% | 25 |
| five-point, ArcFace template | 83.0 / 94.8 / 99.11 | 0.95% | 511 | 99.46% | 18 | 17.6% | 27 |
| five-point (MTCNN) + flip-TTA | 83.0 / 95.2 / 99.16 | 0.93% | 511 | 99.55% | 20 | 17.4% | 32 |

- **Flip averaging** (R-TTA, `FlipAveragingEmbedder`, variant `flip-tta`) improves verification
  slightly but not the platform's decisions (unknown accepts 16.3% → 16.9%, within roster
  noise), doubles the embedding cost per face, and changes every stored vector, so every student
  would have to enroll again. **Rejected.**
- **Five-point alignment** (R-ALIGN, `align_face`, variants `align-mtcnn` / `align-arcface`) is
  worse on every verification number. The stock model was trained on unrotated MTCNN box crops,
  and LFW-funneled photographs are already upright; warping a turned face onto a frontal template
  distorts it. The MTCNN template (`evaluation/derive_alignment_template.py`, 893 faces outside
  the benchmark set) keeps the trained framing and still loses. **Rejected** — worth one
  re-measurement on classroom footage, where heads tilt more.
- Both would need their own `model_version`; `derived_version(base, tag)` gives one (64 hex
  characters, so it fits the column) and the harness records it per variant.

### 5.3 Temporal smoothing (R-TEMPORAL)

Not changed, and not measurable here. K-of-T exists to stop *uncorrelated* single-frame errors;
the harness's sessions draw each frame from a person's photographs at random, which makes errors
far less correlated than consecutive video frames of one face. Any K or window measured on it
would look better than it is in a room. It needs labelled classroom video, and the session
metrics are ready for it (`metrics.sessions`).

### 5.4 Proctoring (P-*): options, off, waiting for labelled footage

No labelled proctoring footage exists, so **no proctoring accuracy number is claimed**. Each idea
from the brief is implemented as an option that is off by default (the default is exactly the
platform), unit-tested (`backend/tests/test_ml_options.py`), and switchable in the harness, so
the day clips exist one command scores it.

| Id | Option | Setting (default) | Harness flag | What it changes |
|---|---|---|---|---|
| P-CLEAR | end a condition on clear evidence | `WatcherConfig.clear_after` (None) | `--clear-after` | Today a student who looks up for less than the 5 s gap tolerance keeps the 25 s "face not visible" clock running, so steady writing with short glances up can be flagged. With it, a seat checked and found clear for `clear_after` seconds ends the condition (`seat_keys` says which seats a frame checked). |
| P-SEAT | exclusive seats | `SeatConfig.exclusive` (False) | `--exclusive-seats` | A person box counts in the one seat it overlaps most, so a student leaning towards a neighbour is not a second person in the neighbour's seat; two people inside one seat still are. |
| P-TRACK | track confirmation | `TrackerConfig.min_hits` (1) | `--min-track-hits` | A person counts only once their IoU track has been matched in this many frames, so a one-frame false detection never counts. The tracker now counts hits; the API still updates it every frame. |
| P-SIZE | minimum box size | `ObjectDetectorConfig.min_person_size`, `min_phone_size` (0) | `--min-person-size`, `--min-phone-size` | Drops person or phone boxes whose shorter side is below the minimum. |
| P-SKIP | object detector on every Nth frame | harness only | `--object-interval` | See below. |

**Evidence kept:** every event is still stored `unreviewed` with its confidence, camera and held
duration, and its clip; nothing in these options decides anything about a student.

**Wiring check (not accuracy):** the synthetic smoke clip with every option on raises the same
four events as without; the second person is seen one frame later (track confirmation), and the
second phone event opens 3 s sooner because the first one ended as soon as its seat was clear.

**P-SKIP (frame skipping) is not worth building.** From the measured stage costs, running YOLO on
every other frame would lift monitoring from 6.6 to 8.7 frames a second on a one-face frame, but
only from 1.78 to 1.89 (+6%) in a 16-face hall, where MTCNN takes 494 of the 562 ms. The full
hall is where the frame rate matters, and there the cost is face detection.

### 5.5 The enrollment quality gate (R-QUALITY)

`ML/evaluation/quality_benchmark.py`. The gate (`mrsad_ml/quality/`) measures the one face in an
enrollment photo with no model — sharpness (variance of the Laplacian), brightness, contrast,
face size, how far the head is turned (nose against the eyes) and tilted (the eye line), and
MTCNN's confidence — and refuses the photo with a reason the director can act on ("This photo is
blurred; hold the camera still and retake it").

**Calibration.** Each threshold sits beyond the 0.5th percentile of the 4,517 ordinary
single-face photos (the 99.5th for upper bounds) and short of most of the matching synthetic
degradation:

| Measure | Ordinary photos (0.5th / 99.5th pct) | Degraded (95th / 5th pct) | Threshold (`QualityConfig`) |
|---|---|---|---|
| face size, px | 74.7 | small: 45.6 | ≥ 60 |
| sharpness | 7.0 | blurred: 2.4 | ≥ 4 |
| brightness | 68.3 / 173.0 | dark: 30.4; overexposed: 180 (median 214) | 45 – 190 |
| contrast | 26.5 | dark: 12.9; washed out: 16.0 | ≥ 18 |
| turn (yaw) | — / 0.44 | (no synthetic turn) | ≤ 0.6 |
| tilt (roll), ° | — / 17.2 | tilted 35°: 28.1 | ≤ 25 |
| detector confidence | 0.993 | — | ≥ 0.98 |

**Ordinary photos:** 15 of 4,517 refused (0.33%: 6 turned away, 4 blurred, 3 tilted, 2 too
bright), 4 of the 1,590 the benchmark enrolls from. They are worse photos, not unlucky ones:
their mean similarity to the same person's other photos is 0.685, against 0.775 for the rest.

**Degraded photos.** Each enrolled student's first enrollment photo was degraded and run through
the platform's own detection and embedding; the platform's existing rules refuse some (no face
found, or the batch fails the 0.60 consistency rule), and the gate is judged on the rest:

| Degradation | Not exactly one face / batch inconsistent | Platform would enroll it | Gate catches |
|---|---|---|---|
| blurred (Gaussian, radius 3) | 5 / 218 | 307 | **100%** |
| dark (brightness × 0.2) | 11 / 89 | 430 | **100%** |
| overexposed (× 2.6) | 220 / 129 | 181 | 85.6% |
| washed out (contrast × 0.25) | 19 / 78 | 433 | 99.8% |
| small (photo × 0.4) | 434 / 4 | 92 | 98.9% |
| tilted 35° | 22 / 88 | 420 | 99.0% |

**What a bad photo that gets through costs** (one degraded photo per enrolled student; rosters of
30 × 200, sessions of 1,500 students and 50 outsiders):

- with `max` scoring (the default), a blurred photo raises unknown faces accepted from 16.2% to
  17.0% and outsiders marked from 12 to 15 in 50; a dark one moves 0.06% of genuine frames out of
  accept and adds a wrong-student accept; a washed-out one adds two;
- with `mean` scoring, a tilted photo moves 0.16% of genuine frames out of accept and leaves 3 of
  1,500 students unmarked after 60 s;
- with the gate on, every one of these returns to the clean numbers.

**Decision: kept, as a switch that is off** (`ENROLL_QUALITY_GATE`, `QualityConfig.enabled`).
On the baseline harness it can only refuse photos (4 of 1,590), so it cannot pass the strict rule
by itself, and its thresholds were calibrated on LFW press photographs, not on the enrollment
camera. **Recommended:** turn it on after checking a sample of real enrollment captures against
it; it never refuses a photo silently — the director sees which photo and why, exactly as for a
photo with no face.

## 6. Where it ended up

### What the platform runs by default: unchanged
Same model, crop, vectors, thresholds (0.47 / 0.39 / 0.05), scoring (`max`), K-of-T (3 in 10 s),
enrollment rules and proctoring durations and checks. Nothing that decides who is marked present
or flagged behaves differently unless a setting is changed.

### What the team can switch on

| Setting | Default | Measured | Recommendation |
|---|---|---|---|
| `MATCH_COMBINE` | `max` | §5.1: `mean` halves unknown faces auto-accepted (16.3% → 7.4%) and outsiders marked (30 → 14 in 100), cuts wrong-student accepts 8 → 3; 1 genuine frame in 1,400 goes to review instead | `mean` |
| `ENROLL_QUALITY_GATE` | `false` | §5.5: refuses 0.33% of ordinary photos; catches 86–100% of degraded ones | on, after a look at real captures |
| `MATCH_ACCEPT` / `MATCH_REVIEW` | 0.47 / 0.39 | §5.1: 0.47 is FAR 0.48% per comparison | unchanged; any stricter value costs genuine students |

In `mrsad_ml` only, off, for re-measurement on real data: flip averaging and five-point alignment
(harness `--variant`), and the proctoring options of §5.4 (`clear_after`, `exclusive`,
`min_hits`, minimum box sizes). Nothing in the API turns them on.

**Fixed on the way:** the backend's `YOLO_*` settings never reached the inference worker
(`main.py` built the worker's config without them, and the worker's own defaults happen to be the
same values). They are passed now; a test checks it.

### `model_version`: unchanged, and no re-enrollment
Every vector the platform stores is computed exactly as before, so `model_version` stays the
SHA-256 of the stock weights (`281cebca8662…`) and **no stored embedding needs re-embedding or
re-enrolling**. `MATCH_COMBINE` changes the search, not the vectors.

A variant that would change the vectors (flip averaging, alignment) gets its own version from
`derived_version(base, tag)` (`flip-tta-v1`, `five-point-v1:<template>`): 64 hex characters, so
it fits `face_embeddings.model_version` with no migration, and `best_per_student` never compares
it with the base version's vectors (the startup warning and `stale_students` count the old ones).
Re-embedding is impossible by design — enrollment photos are never stored (spec §4.3) — so
switching to such a variant means every student enrolls again. That cost is one more reason the
two rejected variants stay off.

### Latency (2 torch threads, median ms per frame)

| Frame | Before (Step 0) | After (Step 2, defaults) | flip-TTA | five-point (MTCNN) |
|---|---|---|---|---|
| lecture, 1 face: attendance | 160 | 165 | 231 | 166 |
| lecture: exam monitoring (fps) | 151 (6.6) | 154 (6.5) | 168 (6.0) | 169 (5.9) |
| hall, 4 faces: attendance | 345 | 335 | 510 | 362 |
| hall, 9 faces: attendance | 658 | 667 | 957 | 749 |
| hall, 16 faces: attendance | 1,116 | 1,095 | 1,796 | 1,188 |
| hall, 16 faces: monitoring (fps) | 562 (1.78) | 600 (1.67) | 654 (1.53) | 605 (1.65) |

The default path is the same code, so "before" and "after" differ by run-to-run variation
(−3% to +7%, in both directions); MTCNN computes the landmarks on every pass whether or not they
are returned. Flip averaging costs 1.6–2.2× the embedding time.

### How it was proved, after every batch
- ruff, ruff format and mypy `--strict` clean (the backend's mypy follows the imports into
  `mrsad_ml`);
- backend pytest: the 561 existing test ids all present with the same outcomes, plus the new
  ones (`test_ml_package.py`, `test_ml_options.py`, `test_recognition_combine.py`,
  `test_quality_gate.py`), all passing — 612 in the last batch (561 + 51);
- OpenAPI and the route table byte-identical;
- the golden accuracy check — fixed images through the real backend path, 19,069 numbers —
  identical;
- the harness's baseline numbers identical (88 values, the platform check included);
- no machine sleep during a run.

### What still needs real data
1. **Labelled proctoring clips** — every proctoring accuracy number (precision, recall, false
   alerts per hour), the §5.4 options, and the durations. The manifest format is in
   `ML/evaluation/harness/proctoring.py`; one command scores them.
2. **Classroom recognition video** — temporal smoothing (K, window), alignment where heads tilt,
   and the `MATCH_COMBINE` recommendation on enrollment photos taken in one sitting.
3. **A sample of real enrollment captures** — the quality gate's thresholds before it is on.
4. **A decision, not data:** whether 0.48% per-comparison FAR is acceptable, or worth some
   genuine students (the §5.1 table prices each step).

### Reproducing
```
cd marsad/ML
python evaluation/recognition_benchmark.py --variant baseline --latency --out <file>
python evaluation/recognition_benchmark.py --variant baseline --combine mean --label mean --out <file>
python evaluation/recognition_benchmark.py --variant flip-tta --out <file>          # or align-mtcnn, align-arcface
python evaluation/quality_benchmark.py --rosters 200 --out <file>
python evaluation/derive_alignment_template.py
python evaluation/proctoring_benchmark.py --manifest <clips.json> [--clear-after 2 --exclusive-seats ...]
```
LFW comes from `evaluation/evaluate_lfw_aligned.py`'s download (no credentials); detection and
vectors are cached in `~/.cache/mrsad_eval`, so a decision-only run takes about three minutes.
