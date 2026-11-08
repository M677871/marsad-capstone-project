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

> **Since 2026-11-01** this is the earlier layout. The package is now organised by feature and
> layer, with the same behaviour: [ML_ARCHITECTURE.md](ML_ARCHITECTURE.md) §4 has the tree and §5
> every definition's new place.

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

---

# Part 2 — Measurably better, judged on held-out data (2026-11-02)

*Added 2026-11-02. Part 1 (above) stays the record of 2026-10-14. Here the recognition and
proctoring pipelines were measured again, with a held-out TEST set and confidence intervals, and
changed where the measurements said so. Nothing was trained: every number is CPU inference on
public data. The data plan for proctoring footage is [ML_DATA_COLLECTION.md](ML_DATA_COLLECTION.md);
how a student is marked, step by step, is [RECOGNITION_FLOW.md](RECOGNITION_FLOW.md). Raw numbers:
[ml_improvement_results.json](ml_improvement_results.json).*

## 7. How it was measured

| | |
|---|---|
| Data | The Part 1 benchmark set: 4,989 LFW images (610 people with at least four photos, capped at ten, and 1,000 one-photo strangers). |
| DEV and TEST | Split **by person** (a salted SHA-256 of the name, `ML/evaluation/harness/splits.py`): DEV 2,489 images (263 people the platform would enroll, 497 strangers), TEST 2,500 images (267 people, 503 strangers). Every choice was made on DEV; TEST was run once per accepted change. |
| Intervals | 95% identity-cluster bootstrap (whole people resampled, 1,000 times), and **paired** differences: two rules decided on the same queries and resampled together. A difference is "beyond noise" when its interval excludes zero (marked \*). |
| Rosters | Per split, 400 random classes of 30 and 50 of 120, enrolled by the platform's own rule (three single-face photos agreeing at 0.60). Every query is decided by `mrsad_ml.decide`, exactly as the backend passes the top of its pgvector search. |
| Sessions | K-of-T with the platform's `AttendanceTracker` (3 in 10 s): 3,000 student sittings and 1,000 outsider sittings of 60 s, at **1 frame a second** (the live page sends the next frame 400 ms after each acknowledgement, and a 1280×720 frame with nine faces costs about 580 ms) and at Part 1's 5 fps. |
| Conditions | The same rosters with each **query** photo changed and enrollment left clean: dim, dark (with sensor noise), blur, motion blur, small (a face about 38 px), a synthetic mask; and natural pose from MTCNN's landmarks. Synthetic conditions say how the pipeline degrades, not how often a classroom looks like that. LFW has no glasses or mask labels. |
| Cost | Per stage at the platform's 2 torch threads, on the frame the live page really sends (1280×720) and on hall frames; resident and peak memory. |
| Repeatability | The whole baseline run twice from empty caches: 2,096 of 2,096 result values identical, and every cache file byte-identical. |

The scripts are `ML/evaluation/recognition_eval.py` (recognition on DEV and TEST: conditions,
sessions, cost) and `ML/evaluation/proctoring_eval.py` (labelled clips per split with intervals,
the scripted fixture scenarios, cost). The 2026-10-14 scripts are unchanged.

**The acceptance rule, fixed before any TEST run.** A change may be on by default only if all of
the following hold on TEST:
- false accepts do not increase (unknown faces auto-accepted, wrong-student accepts, outsiders
  marked, wrong marks);
- genuine accepts and students marked drop by no more than the baseline's own interval half-width
  (for a rate of exactly 0% or 100%, the exact Clopper-Pearson half-width);
- at least one target metric improves beyond its paired interval, or it is faster at equal
  accuracy;
- latency stays within +10%;
- with its switch off, the output is identical to before.

## 8. The baseline (TEST)

| | Value (95% interval) |
|---|---|
| TAR at FAR 0.1% / 1%; EER | 96.6% [95.0, 97.9] / 99.3% [98.7, 99.8]; 0.80% [0.50, 1.21] |
| Class of 30: genuine accepted as the right student | 99.648% [99.181, 99.957] |
| … accepted as the wrong student / sent to review / rejected | 0.059% / 0.146% / 0.146% |
| … **unknown face auto-accepted as a student** | **15.89% [14.74, 16.98]** |
| … unknown face sent to the instructor as a suggestion | 32.6% |
| Class of 120: genuine accepted / unknown auto-accepted | 99.52% / **28.87%** |
| Sessions (1 fps): students marked / marked as someone else | 3,000 of 3,000 (median 2 s) / 0 |
| Sessions: **outsiders who got a student marked within 60 s** | **19.9% [17.1, 22.6]** |

**By condition** (class of 30):

| Condition | Genuine accepted | Wrong-student accepts | Unknown auto-accepted | Note |
|---|---|---|---|---|
| Clean | 99.65% | 0.02% | 15.9% | |
| Dim | 99.55% | 0.04% | 15.2% | |
| Dark | 93.95% | 0.34% | 14.4% | 4% of faces lost by the detector |
| Blur | 98.52% | 0.12% | 16.7% | |
| Motion blur | 98.34% | 0.09% | 15.2% | |
| Synthetic mask | 81.5% | 1.12% | 11.4% | |
| Small (about 38 px) | 18.5% | 0.67% | 4.3% | the 40 px minimum drops 78% of the faces MTCNN finds |

Half-turned faces raise unknown accepts from 15% to 19%.

**Cost** (2 threads, two runs):

| Frame | Cost | Rate |
|---|---|---|
| Lecture: one face, 1280×720 | 140–169 ms | the live page gets **1.8–1.9 frames a second** |
| Nine faces | 580 ms | 1.0 fps |
| Sixteen faces | 925 ms | 0.76 fps |
| Exam monitoring, sixteen faces | — | 1.9–2.0 fps |
| YOLO | 60–80 ms | |

Memory: 573 MiB resident, 706 MiB peak.

**The weakness is plain.** Recall is already near 100%. But **unknown faces are auto-accepted as a
roster student on one frame in six**, and a stranger who sits in front of the camera for a minute
gets somebody marked present one time in five. A student is scored by their single best photo, and
a class of 30 offers 90 photos a stranger can happen to resemble.

## 9. The experiments

### 9.1 Accepted: two-photo agreement (R-AGREE), on by default

`MATCH_TWO_PHOTO_AGREEMENT` (`AgreementConfig`, `mrsad_ml.require_agreement`):
- **How it works.** The best student is found as before. Then the mean of **that student's two
  best photos** must clear the same thresholds: below `MATCH_REVIEW` the face is nobody, and below
  `MATCH_ACCEPT` an accept becomes a suggestion.
- **No new number.** It reuses the two existing thresholds.
- **It can only tighten.** It never turns a decision into a more lenient one, so it cannot add a
  false accept anywhere.
- **Where it applies:** live attendance (after the twin rule), exam arrivals and the enrollment
  check.
- **Its cost:** one indexed query per accepted or suggested face.

| TEST, paired against the baseline | Change (95% interval) |
|---|---|
| Genuine accepted as the right student (30 / 120) | **+0.000** [0, 0] / +0.000 [0, 0] |
| Wrong-student accepts | +0.000 [0, 0] |
| Genuine below review (rejected) | +0.08 points [0, +0.24], within the baseline's ±0.20 |
| **Unknown auto-accepted, class of 30** | **−5.39 points [−5.89, −4.86]: 15.89% → 10.50%** |
| **Unknown auto-accepted, class of 120** | **−7.41 points [−8.49, −6.44]: 28.87% → 21.46%** |
| Unknown sent to the instructor (30) | −8.33 points [−9.27, −7.38]: fewer false suggestions too |
| Students marked within 60 s; marked as someone else | 3,000 of 3,000, 0: unchanged |
| **Outsiders who got a student marked** | **−6.5 points [−8.0, −5.1]: 19.9% → 13.4%** |
| Cost | inference unchanged (latency A/B worst +2.5%, within the method's noise); +2.7–3.0 ms per accepted face in the API process |

DEV gave the same picture (unknown −5.33, outsiders −7.9, genuine +0.000).

**Under the synthetic conditions:**
- It never adds a wrong-student accept: masks −0.31\*, small faces −0.27\*.
- It cuts unknown accepts in every condition, by 1.3 to 5.7 points\*.
- **The price:** some degraded genuine frames become suggestions instead of accepts. That is −2.9
  points under the synthetic mask and −0.8 under motion blur (both beyond noise), and less than
  half a point elsewhere.
- On clean frames it costs nothing.

**How it was chosen (DEV only).** Twenty-eight decision rules were compared on DEV (§9.3), at the
platform's thresholds and at equal genuine-accept rates.
- Two did best: scoring a student by the mean of their two best photos, and this agreement check.
- **The agreement check was kept**, for three reasons:
  - it never adds an accept;
  - it leaves the `MATCH_COMBINE` default alone, which a characterization test pins to `max`;
  - on DEV it was as good or better: unknown −5.33 against −5.15; class of 120 −7.60 against
    −6.28; genuine +0.000 against +0.012.
- Its "review floor" (a two-photo mean below `MATCH_REVIEW` → nobody) was also chosen on DEV,
  because it removed nine points of false suggestions.

`MATCH_TWO_PHOTO_AGREEMENT=false` restores the previous behaviour exactly; the golden check is
identical.

### 9.2 Accepted: several faces in the channels-last layout (R-SPEED), on by default

`INFERENCE_MULTI_FACE_CHANNELS_LAST` (`BatchLayoutConfig`, `MultiFaceLayoutEmbedder`):
- **What it does.** A batch of two faces or more reaches the face network in PyTorch's
  channels-last memory layout, which the CPU runs faster: the same arithmetic in a different order.
- **One face keeps the default layout.** An enrollment photo and a verification capture are
  refused unless they hold exactly one face, so **every stored vector is computed bit-for-bit as
  before**, and `model_version` does not change.

| Measured | Result |
|---|---|
| Speed, four fresh processes on a quiet machine, 2 threads | 2 faces 0.82 of the time; 4 faces 0.76; 9 faces 0.73; 16 faces 0.73 (every process agreed) |
| A whole attendance frame (detect + embed), four fresh processes | 4 faces 0.88 of the time; 9 faces 0.88; 16 faces 0.86. The live page gets 7–12% more frames a second |
| Largest vector difference | 1.9e-7 per component |
| Decisions | none changed: 196,353 roster queries, DEV and TEST, classes of 30 and 120, with and without R-AGREE |

Faster at equal accuracy, which meets the acceptance rule. `INFERENCE_MULTI_FACE_CHANNELS_LAST=false`
restores the previous layout exactly. A single face would gain too (0.82 of the time), but it is
deliberately left alone: changing how a stored vector is computed, however slightly, needs a new
`model_version` (§10).

**Where the switch is on.**
- **The platform turns it on:** the backend setting and the inference worker's `WorkerConfig`
  default to true.
- **The package's own default (`BatchLayoutConfig`) stays off.** A first attempt flipped that too
  and was rolled back: `ModelLoader()` then handed its pipeline the wrapper instead of the
  embedder, and an existing test (`test_ml_package.py`, the loader builds each model once) pins
  that identity.
- **So code that builds its own `ModelLoader`** (the harness, scripts, tests) keeps the default
  layout unless it asks. A test pins all three defaults.

### 9.3 Rejected or kept off, with the numbers (DEV unless marked)

| Id | Idea | Result (paired, points) | Decision |
|---|---|---|---|
| R-ZNORM | accept only when the best student stands out from the rest of the roster (a z-score over the full roster, or its top 10) | at any setting that cut unknown accepts, genuine accepts fell 4–77 points | rejected |
| R-COMBINE (Part 1) | `mean` at 0.47 / 0.39 | unknown −8.5\*; genuine −0.26; class of 120 −0.42\* | not adopted: R-AGREE cuts less, but costs nothing |
| | `centroid` | unknown −4.6\*; genuine −0.10 | superseded |
| | `median` (and at 0.465 / 0.385) | unknown −8.2\* (−7.7\*); class of 120 −0.34\* (−0.22) | ruled out: it needs a pinned assertion changed (`median` must stay an unknown rule) and costs genuine accepts |
| | `mean` at 0.44–0.45 | unknown −5.1 to −6.5\*; class of 120 −0.36\* | rejected |
| | a floor on the mean of all photos, 0.38–0.46 | unknown −1.3 to −7.9\*; genuine 0 to −0.11; at 0.44 and above, one more student unmarked | superseded by R-AGREE |
| R-THRESH | `max` at accept 0.50 | unknown −4.6\*; genuine −0.28; one more student unmarked | rejected; thresholds unchanged |
| R-QGATE | a quality gate on live faces (size, sharpness, brightness, turn) | it removes the condition's faces wholesale: genuine −92\* (dark), −40\* (blur), −16\* (small); false accepts fall only in proportion; masks pass straight through | rejected |
| R-LOWLIGHT | brighten dark frames (mean luma below 60) before detection, by linear gain or adaptive gamma | gain: clean −1.0\* genuine; dark +3.7\*, but unknown +1.15\*. Gamma: dim −1.2\*; dark wrong-student +0.36\* | rejected |
| R-SMALL | keep live faces from 30 px. The detector already finds them; only the 40 px filter drops them, at no extra cost | clean, dim, dark: identical. Small faces: found 21% → 99%; genuine +81.3\*; wrong-student −0.47\*. But unknown far faces are then accepted at the normal rate: +13.7\*, or +7.7\* with R-AGREE | **off; needs a decision** (§10) |
| R-TEMPORAL | averaging a face over frames | not measurable on still photographs (Part 1 §5.3) | not built |

### 9.4 Proctoring: nothing changed, because nothing can be measured yet

There is still no labelled proctoring footage, so no proctoring precision, recall or false-alert
number is claimed. `proctoring_eval.py` is ready for it: per split, per event type, with intervals.
The format and the recording protocol are in ML_DATA_COLLECTION.md.

**Scripted fixture scenarios (limited).** These are the golden fixture stills repeated at 2 fps,
through the real MTCNN and YOLO and the platform's own checks and watcher. They test the timing
rules, not the detectors:

| Scenario | What it raised |
|---|---|
| Phone in the seat | an alert after 3.0 s |
| Second person | an alert after 6.0 s |
| Hidden face | an alert after 25.0 s |
| Phone away from every seat | an alert with no student |
| Two minutes of steady writing | nothing |
| Student leaves the seat | nothing (there is no event type for leaving) |

**One weakness.** A phone visible in single isolated frames, every 4 s for 40 s, raised a
`phone_detected` event. The 5 s gap tolerance bridges the sightings, and "held 4 s" passes the
3 s rule.
- With the existing option `clear_after = 2 s` (Part 1, P-CLEAR), the false alert disappears and
  every other scenario raises the same events at the same moments.
- It stays **off**. On real video a phone can drop out of detection for two seconds while it is
  still in hand, and only labelled footage can show which effect is larger.

## 10. Where it ended up

| Setting | Default | Evidence | Note |
|---|---|---|---|
| `MATCH_TWO_PHOTO_AGREEMENT` | **true** (new) | §9.1, TEST | false = the previous rule exactly |
| `INFERENCE_MULTI_FACE_CHANNELS_LAST` | **true** (new) | §9.2 | false = the previous layout exactly |
| `MATCH_COMBINE` | `max` (unchanged) | §9.3 | pinned by a characterization test |
| `MATCH_ACCEPT` / `MATCH_REVIEW` / `MATCH_MARGIN` | 0.47 / 0.39 / 0.05 (unchanged) | §8 | R-AGREE reuses them |
| `CONFIRM_K`, `CONFIRM_WINDOW_SECONDS` | 3, 10 s (unchanged) | | need classroom video |
| `MTCNN_MIN_FACE_SIZE` | 40 (unchanged) | §9.3 R-SMALL | the live 30 px option needs a decision |
| `ENROLL_QUALITY_GATE` | false (unchanged) | Part 1 §5.5 | |
| Proctoring durations and options | unchanged, options off | §9.4 | need labelled footage |

**Stored embeddings and `model_version`: unchanged.** Every vector the platform stores is
computed exactly as before, so nothing needs re-embedding and no student re-enrolls. R-AGREE
changes how stored vectors are compared; R-SPEED changes only live multi-face batches.

**Needs a decision, data or a GPU:**
1. **R-SMALL, a decision.** Should far faces (30–40 px) be recognised, with unknown far faces
   then accepted at the normal rate, or left unrecognised as today?
2. **Single-face channels-last, a decision.** It would make lecture frames about 12 ms faster, but
   it changes how stored vectors are computed (float rounding only). Under the embedding-safety
   rule that means a new `model_version` and re-enrolling everyone, so it was not done.
3. **Labelled proctoring footage** (ML_DATA_COLLECTION.md §1–6) for every proctoring accuracy
   number: the durations, `clear_after` and the other options.
4. **Classroom recognition video** (ML_DATA_COLLECTION.md §7) for K-of-T, R-SMALL on real far
   faces, low light, and the quality gate's thresholds.

**Fine-tuning (Step 3): not justified, so nothing was delivered.**
- **The weakness is open-set.** The problem is strangers scoring just above the threshold, not a
  model that fails on the faces it should know.
- **A rule already helped.** A decision rule removed a third of that problem with no new model.
- **The data doesn't exist.** A fine-tune for the classroom domain needs consented webcam faces
  from it, split by person.
- **The last fine-tune lost.** The team's previous one lost to stock VGGFace2: TAR at FAR 0.1% was
  53% against 93% (ML_EVALUATION.md).

With such data (ML_DATA_COLLECTION.md §7, a few hundred people over several sessions), a
conservative fine-tune could be tried on Colab and judged with `recognition_eval.py`. Until then
the expected gain is unknown, and the risk is the one already measured.

## 11. Reproducing

```
cd marsad/ML
python evaluation/recognition_eval.py --out results.json                         # baseline + conditions, DEV and TEST
python evaluation/recognition_eval.py --policies baseline,two_photo --out r.json # the accepted rule against the baseline
python evaluation/recognition_eval.py --cost-only --out cost.json                # per-frame cost and memory
python evaluation/proctoring_eval.py --scenarios ../_cleanup_trash/golden/inputs --out p.json   # LIMITED fixture scenarios
python evaluation/proctoring_eval.py --manifest <clips.json> --out p.json        # once footage exists
```

Exploration specs (for example `--policies "top2floor:0.47:0.39,keep=30,prep=gamma:60"`, see
`harness/policies.py`) reproduce §9.3 on DEV with `--splits dev`. The scenario stills (LFW
public figures and a CC0 phone photograph) live in `marsad/_cleanup_trash/golden/inputs/`, which is
gitignored, so `--scenarios` runs only where that folder exists. LFW itself downloads on first use.


# Part 3 — False accepts: an absent student marked present (2026-11-05)

*Added 2026-11-05. Parts 1 and 2 stand as the record of their dates. A live session's camera,
pointed at a wall with a painting, marked a student present who was not in the room ("AI ·
unreviewed", confidence 0.54; another mark had 0.64). A wrong person marked present is the worst
failure this system can make. This part says why it happened, measures how often it happens, and
records the fix and what it costs. Nothing was trained. Raw numbers:
[false_accept_results.json](false_accept_results.json). The data that would make the numbers real
is [ML_DATA_COLLECTION.md](ML_DATA_COLLECTION.md) §8.*

## 12. What made a 0.54 mark possible

| Step | What the platform did (until this change) | File |
|---|---|---|
| Frame | 1280×720, JPEG quality 0.92, the next frame 400 ms after each acknowledgement: about 1.85 frames a second for one face. | `frontend/src/shared/hooks/useCamera.js`, `shared/api/ws.js` |
| Detection | MTCNN keeps **every** face with probability ≥ 0.95 and a box of at least 40 px on both sides. Nothing checks that the box lies inside the frame (a face cut by the edge is matched), nor blur, pose, brightness or liveness. A face in a painting, poster or on a screen is detected with probability 1.00. | `recognition/infrastructure/inference/mtcnn_face_detector.py`, `rules/face_filter.py` |
| Search | The face against this session's roster only, the photos of the current `model_version`, each student scored by their **best** photo. | `enrollment/repositories/embedding_repository.py` |
| Decision | Accept at ≥ 0.47 when ≥ 0.05 ahead of the runner-up; review at 0.39–0.47; then the twin rule and the two-photo agreement. | `rules/match_rule.py`, `enrollment/services/` |
| K-of-T | 3 accepts **for the same student** within 10 s, counted per student (not per face or track). They need not be consecutive or spread out; two faces of one frame that both match a student count twice. | `recognition/tracking/attendance_tracker.py` |
| Mark | `marked_by=ai`, `review_status=unreviewed`, `confidence` = the **best** similarity among the accepts that confirmed it. | `attendance/services/live_attendance_service.py` |
| Exam arrival | **One** accepted frame records an arrival. | `proctoring/services/live_proctoring_service.py` |

**A 0.54 mark therefore means:** within 10 seconds, three frames of a face scored at least 0.47
against that student's best photo, at least 0.05 ahead of everyone else on the roster, with the
student's two best photos averaging at least 0.47, and the best of those frames scored 0.54.

**The cause, in one sentence.** `MATCH_ACCEPT` (0.47) was calibrated for one comparison (a
false-accept rate of 0.48% per comparison, Part 1 §5.1), but a classroom camera compares every face
with every photo of every roster student, and a picture does not move.

- **The best roster score of a stranger is often above 0.47.** Class of 40, TEST: median 0.41,
  90th percentile 0.53, 99th 0.65. A score of 0.54 is ordinary for nobody-in-particular.
- **K-of-T does not stop a still face.** Two webcam frames of one still picture are 0.986 alike
  (median, 1st percentile 0.961). If the first frame is accepted, the next two are too, and the
  mark is written about 1.1 s after the picture enters the view.

**Two more behaviours, found on the way:**
- "Dismiss" on a suggestion only removed it until the next frame that suggested it again.
- The confidence is the best confirming frame's score, a cosine similarity (0–1), not a
  probability.

## 13. How it was measured

`ML/evaluation/false_accept_eval.py` (new; the harness of Part 2 plus five modules):

| | |
|---|---|
| Rosters | DEV and TEST from Part 2 §7 (split by person). 300 rosters each of 20, 40 and 80 students, enrolled by the platform's rule; 60 unknown faces per roster. Every face decided by `mrsad_ml.decide` and `require_agreement`, vectorised in `harness/face_scores.py` and pinned to those functions on every face of 25 rosters per size: **0 differences** in 17,187 faces (DEV) and 16,687 (TEST). |
| Per frame | Unknown faces auto-marked as a roster student (the false accept rate per frame); genuine faces accepted as the right student (TAR), as the wrong one, sent to review. |
| Per session | The platform's `AttendanceTracker` (3 in 10 s) at 1.85 frames a second for 60 s. 300 sessions per size, each: 80% of the roster present (each showing their own photos), **one outsider who moves** (a non-roster person showing their photos) and **one still outsider** (a stranger's photo in jittered webcam frames, `harness/jitter.py`). Wrong marks = students marked as someone else + outsiders who got a student marked. Still students (one photo, jittered frames) are run too: the case a stricter rule costs most. |
| Scenes | `harness/scenes.py`: a bare wall, a painting, a poster, a screen, a face cut by the frame edge, a small face, a blurry face, each around a different LFW one-photo stranger (150 each), composed into 1280×720 frames in memory, three jittered frames each, detected with every face kept, decided against rosters of 40 as a still stream. |
| Synthetic | `harness/synthetic.py`: look-alike vectors at an exact similarity (to one photo, or to the person), and generic "hub" enrollments around the average face. |
| Camera proxy | `harness/domains.py`: every photo, enrollment and query alike, seen through one low-grade camera (downscale, noise, JPEG 70). |
| Hubness | Per student, the mean similarity of their photos to every other enrolled person's photos, against the false accepts they draw. |

**Pre-registered before any DEV result was read** (snapshot NOTES.md): the target is **fewer than 1
wrong mark per 100 sessions in a class of 40**, and a still outsider that marks somebody in at most
1% of sessions in a class of 80. The choice: the lowest auto-mark level that meets both on DEV;
TEST run once with it.

## 14. The baseline (TEST)

| | Class of 20 | Class of 40 | Class of 80 |
|---|---|---|---|
| Unknown faces auto-marked, per frame | 7.81% [7.03, 8.63] | **12.96%** [11.86, 14.03] | 17.85% [16.44, 19.20] |
| Wrong marks per session | 0.297 [0.243, 0.350] | **0.567** [0.493, 0.640] | 0.830 [0.760, 0.900] |
| Sessions with at least one wrong mark | 28.7% | **49.0%** | 69.3% |
| The moving outsider got a student marked | 24.3% | 40.3% | 56.0% |
| The still outsider got a student marked | 5.3% | 16.0% | 26.7% |
| Genuine faces accepted as the right student, per frame | 99.64% | 99.64% | 99.66% |
| Present students marked within 60 s | 100.0% | 99.99% | 99.995% |

**Scenes (class of 40, TEST, 150 each): share of scenes that got a student marked.**

| Wall | Painting | Poster | Screen | Face cut by the edge | Small (45 px) | Blurry |
|---|---|---|---|---|---|---|
| 0% (no face found) | 15.3% | 17.3% | 13.3% | 20.7% | 10.7% | 15.3% |

**Synthetic look-alikes** are auto-marked from a similarity of 0.52 (resembling one photo) and 0.48
(resembling the person). **Hubness** matters today: the most generic fifth of students draw 3.6× as
many false accepts per exposure as the least generic fifth (Spearman 0.43–0.51). A synthetic
"average face" enrollment is not a magnet with this model (an unknown face scores 0.17 against it).

**The camera proxy** moves both distributions the wrong way: a stranger's best score rises by
0.01–0.03 at every percentile, and the median genuine score falls from 0.84 to 0.80. Thresholds
measured on LFW are therefore a lower bound for a real classroom webcam.

## 15. The fix: the auto-mark level (R-LEVEL)

**The rule.** After `decide`, the twin rule and the two-photo agreement, an accept whose score (the
best photo, the decision's own similarity) is below `MATCH_AUTO_MARK_LEVEL` becomes a review: the
instructor sees it under **"Needs your decision"** and the camera never marks it. The same rule
holds an exam arrival to the level. Nothing else changes: no new state, no schema or API change,
the twin rule and the duplicate checks untouched, every AI mark still `unreviewed` with its
confidence. Code: `mrsad_ml.require_auto_mark_level` (`recognition/rules/auto_mark_level.py`),
`AutoMarkConfig`; the backend's `match_auto_mark_level`; called in `process_frame` and in exam
arrivals.

**The choice (DEV, 300 sessions per size).** Class of 40, wrong marks per session: 0.65 → 0.060,
0.70 → 0.017, 0.72 → 0.013, 0.74 → 0.013, **0.75 → 0.010**, and the still outsider in a class of 80
at 0.75: 0 of 300. So the pre-registered rule picked **0.75**. The same level on the two-best-photo
mean is not better at equal false-accept rates (the sweep in the JSON).

**TEST, run once (0.70 shown for information):**

| Class of 40 | Before | Level 0.75 | Level 0.70 |
|---|---|---|---|
| Unknown faces auto-marked, per frame | 12.96% | **0.022%** (paired −12.93 [−14.01, −11.85]) | 0.244% |
| Wrong marks per session | 0.567 | **0.003** [0, 0.010] | 0.010 |
| Sessions with a wrong mark | 49.0% | **0.3%** | 1.0% |
| Still outsider got a student marked | 16.0% | **0%** | 0% |
| Scenes that got a student marked (each of the six with a face) | 10.7–20.7% | **0 of 150 each** | 0–0.7% |
| Genuine faces accepted as the right student, per frame | 99.64% | **87.61%** (paired −12.02 [−14.58, −9.74]) | 95.08% |
| … accepted as the wrong student | 0.050% | 0.019% | 0.019% |
| Present students marked within 60 s | 99.99% | **94.27%** [91.26, 96.87] | 98.03% |
| Still students marked | 99.91% | **90.11%** [86.16, 93.61] | 95.55% |

Classes of 20 and 80 at 0.75: wrong marks per session 0.297 → 0.007 and 0.830 → 0.027; unknown
faces auto-marked 7.81% → 0.022% and 17.85% → 0.117%.

**The trade-off, plainly.** At 0.75 almost nobody is marked who is not there, but on LFW about one
present student in seventeen (one in ten if they sit very still) is not marked by the camera
within a minute: they appear under "Needs your decision" for the instructor to confirm with one
click. **If the instructor finalizes without answering, that student becomes absent**, and the
absence rules (letters, drop prompts) follow. LFW makes this cost look larger than a classroom
will (its photos are years apart; a student enrolled through the same camera scores higher: the
end-to-end student scores 0.86–0.92), and the camera proxy makes it look smaller than a poor
webcam will. 0.70 is the middle ground: one wrong mark per 100 sessions in a class of 40, with
95% of genuine faces accepted.

**What it does not stop.** A look-alike scoring above the level: the real run below marked an
absent student from a natural LFW look-alike at 0.831, before and after. A score cannot separate
two people the model finds this alike; the twin rule covers confirmed pairs only. A poster or
photograph of an **enrolled** student is that student to the model at any level; only a liveness
check could tell them apart (§16).

**Default: off in code; recommended 0.75** (or 0.70 if recall matters more), set in
`backend/.env`. A code default would change three existing tests written on 2026-11-02 (they pin
"a face at 0.50/0.60 is marked"), and no assertion may change without the team's decision.

**The team's choice (2026-11-05): 0.70**, written as `MATCH_AUTO_MARK_LEVEL=0.70` in
`backend/.env.example`. On TEST that is 0.010 wrong marks per session in a class of 40 (1.0% of
sessions), with 95.1% of genuine faces accepted and 98.0% of present students marked within a
minute. The code default stays off; each deployment's `backend/.env` must carry the line.

**Update (2026-11-05, later): the code default is now 0.70** (`AutoMarkConfig.level` and the
backend setting), on the team's instruction "if the confidence is under 0.7 do not mark
present": a 0.50 face had been marked on a server whose `backend/.env` had no
`MATCH_AUTO_MARK_LEVEL` line. Leaving the line out keeps 0.70; `MATCH_AUTO_MARK_LEVEL=` (empty)
turns the level off. Three tests from 2026-11-02 that test the two-photo agreement rule at 0.50
and 0.60 now set the level off for that rule (one setup line each, no assertion changed).

**Real run on a throwaway stack** (`/ws/camera`, the real models, 1280×720 frames with webcam
jitter; the seeded section's 4 students enrolled from LFW photographs chosen so today's rule
reproduces the failure):

| What the camera saw | Level off | Level 0.75 |
|---|---|---|
| Student C in person (enrolled, present) | marked at frame 3, 0.903 | marked at frame 3, 0.903 |
| A bare wall | no face | no face |
| A painting of a stranger | **A (absent) marked, 0.584** | suggestion only (A, 0.584, seen 24 times) |
| Another painting of a stranger | **B (absent) marked, 0.651** | suggestion only (B, 0.651) |
| A poster, a screen, a second stranger in person | nothing | nothing |
| A stranger in person | nothing (A already marked) | suggestion only (A) |
| D's look-alike in person (D enrolled, absent) | **D marked, 0.831** | **D marked, 0.831** |
| Exam pre-attendance: the painting | **B recorded as arrived, 0.645** | no arrival |
| Exam pre-attendance: C | arrived, 0.883 | arrived, 0.883 |

Both browser suites passed with the level off and at 0.75 (19 + 6, the same test ids): the
end-to-end student was marked present and arrived for the exam both times.

**Cost:** one comparison per face in the API process, 0.3–2.7 µs against a frame of 140 ms or more.
The worker is unchanged.

## 16. Kept off, rejected, not built

| Idea | What happened | Why |
|---|---|---|
| **Sticky "Dismiss"** (`SUGGESTION_DISMISS_FOR_SESSION`) | **On.** A dismissed suggestion stays dismissed for the session. | With the level on, a picture on the wall sits under "Needs your decision" for the whole session; Dismiss used to bring it back on the next frame. It changes suggestions only: a face at or above the level is still marked, and the instructor can still mark the student from "Not seen yet". Off restores the old behaviour exactly. |
| The level on the two-best-photo mean | Not adopted | Not better than the best-photo score at equal false-accept rates (DEV sweep). |
| A roster-size-aware level | Not built | One level holds a class of 80 to 0.027 wrong marks per session; the extra moving part was not worth it. |
| Cohort / hub normalisation | Not built | Hubness drives today's false accepts (Spearman 0.43–0.51), but at 0.75 the correlation is gone (−0.02 to −0.01). Part 2 §9.3 rejected z-score normalisation for its genuine cost. |
| A still-face (liveness) check | Not built | It is the only thing that separates a photograph of an enrolled student from the student, but it cannot be measured here: the jittered "still student" is a photograph too, and no footage of real seated students exists. Recording P2 in ML_DATA_COLLECTION.md §8 is what it needs. |
| Stricter K-of-T (same face track, a minimum time spread, mean instead of best score) | Not built | None of these stops a still picture, whose frames are all alike; the level does. |
| A live quality or partial-face gate | Not built | Part 2 §9.3 rejected the quality gate; at 0.75 the partial-face, small and blurry scenes mark nobody (0 of 150 each). |
| A change to `MATCH_ACCEPT` itself | Not done | Pinned by existing tests, used by enrollment checks and duplicate tiers; the level changes only what the camera may do alone. |

## 17. Reading the diagnostic, and re-enrollment

`backend/scripts/diagnose_false_accept.py` (or the plain-SQL `diagnose_false_accept.sql`) lists one
session's AI marks and every roster student's stored faces. It never writes: one read-only
transaction, rolled back.

```
cd marsad/backend
DATABASE_URL=... .venv/Scripts/python scripts/diagnose_false_accept.py --list
DATABASE_URL=... .venv/Scripts/python scripts/diagnose_false_accept.py --session <id> --csv out.csv
```

| On the AI-marked student's row | It means |
|---|---|
| roster z below 1, few "near ≥ 0.47" | §12: any face clears 0.47 against somebody; the level is the fix. |
| roster z ≥ 2, or many "near ≥ 0.47" | Their photos resemble many people: re-enroll them with better photos. |
| own agreement below about 0.65 | Their photos disagree with each other: re-enroll. |
| other versions > 0 | Old embeddings exist; they are never compared (harmless). |

**Re-enrollment is advised only by these criteria**, never automatically: a roster z ≥ 2, own
agreement below 0.65, or (a rule of thumb) more "near ≥ 0.47" students than the roster's median plus 3. No stored
row was changed by this work. `scripts/audit_duplicate_faces.py`, broken by the 2026-10-26 refactor
(an old import), runs again.

## 18. Reproducing

```
cd marsad/ML
python evaluation/false_accept_eval.py --splits dev --domain --out dev.json        # tune on DEV
python evaluation/false_accept_eval.py --splits test --domain \
    --policies agree,agree+level:0.75,agree+level:0.70 --session-rosters 300 --out test.json
python evaluation/false_accept_eval.py --smoke --out smoke.json                    # does it run
```
