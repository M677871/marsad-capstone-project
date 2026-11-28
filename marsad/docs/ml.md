# Marsad ML

Marsad uses pretrained models for **inference only**, on the CPU.
- **Training happens elsewhere.** Any training or fine-tuning is done offline on a GPU in
  Google Colab ([`ML/senior.ipynb`](../ML/senior.ipynb)), never on the platform or a developer
  laptop.
- **Where the code lives:** the inference code is the package `marsad/ML/mrsad_ml`, installed
  into the backend with `pip install -e ../ML`.

![ML pipeline](design/05-ml-pipeline.svg)

## 1. Models

| Job | Model | Weights | Notes |
|---|---|---|---|
| Find faces | **MTCNN** (facenet-pytorch) | bundled with facenet-pytorch | face boxes, probabilities, 5 landmarks |
| Face to vector | **InceptionResnetV1** | **stock VGGFace2** (`FACE_CHECKPOINT_SOURCE=vggface2`), downloaded once into torch's cache | 512 numbers per face; `model_version` = SHA-256 of the weights (`281cebca…`) |
| People and phones | **YOLO11n** (Ultralytics) | stock COCO `yolo11n.pt` (person = class 0, cell phone = class 67) | proctoring only; AGPL-3.0 |

**Why stock VGGFace2 and not the team's fine-tune** (decision D-ML-7, 2026-09-18).
- **The fine-tune:** the team fine-tuned InceptionResnetV1 with an ArcFace loss on 250
  CASIA-WebFace identities (`ML/finetuned_facenet_arcface_final.pth`, git-ignored).
- **The comparison:** both models went through the platform's own pipeline on LFW, 6,000
  pairs, 10 folds. Stock won on every measure:

| LFW, aligned like the platform | Fine-tuned (ArcFace) | **Stock VGGFace2 (in use)** |
|---|---|---|
| 10-fold accuracy | 92.18% ± 0.86% | **96.93% ± 0.62%** |
| Equal error rate | 8.50% | **4.87%** |
| Genuine pairs accepted at FAR 1% | 76.67% | **94.47%** |
| Genuine pairs accepted at FAR 0.1% | 53.27% | **93.37%** |

- **The likely reason:** 250 identities is about 35 times fewer than VGGFace2's 8,631. The
  fine-tune specialised on its training faces, while a classroom needs to tell apart people the
  model has never seen.
- **The rule:** spec §4.8 says to keep the best-performing checkpoint, so stock stays.

## 2. From a frame to a vector (inference worker)

These steps run in a separate process pool (`app/core/inference/`), so heavy work never blocks
the API.

1. **Decode.** The JPEG is decoded in memory. Nothing is written to disk.
2. **Detect.** MTCNN keeps faces with probability ≥ **0.95** (`MTCNN_MIN_PROBABILITY`) and at
   least **40 px** (`MTCNN_MIN_FACE_SIZE`).
3. **Crop.** The box plus a **20 px** margin (`MTCNN_MARGIN`), resized to **160×160**.
4. **Normalise** with `(x / 255 − 0.5) / 0.5`, exactly as in training.
5. **Embed** with InceptionResnetV1, then L2-normalise to a unit vector of 512 numbers.

**Similarity** is the cosine of two such vectors: 1 means identical, and about 0 means
unrelated.

## 3. Recognition: who is this?

The backend searches **only the session's roster**, with pgvector, using vectors of the **same
`model_version`**. It keeps each student's best photo, then takes the top two students. Then:

| Rule | Setting (default) | Effect |
|---|---|---|
| Accept | `MATCH_ACCEPT` **0.47** and `MATCH_MARGIN` **0.05** over the runner-up | a candidate for a mark |
| Review | `MATCH_REVIEW` **0.39** | a **suggestion** the instructor accepts or dismisses; never a mark |
| Reject | below 0.39 | Unknown |
| Twin rule | `TWIN_REVIEW_MARGIN` **0.10** | confirmed twins closer than this become a review, never an automatic mark |
| Two-photo agreement | `MATCH_TWO_PHOTO_AGREEMENT` **on** | the mean of the student's two best photos must pass the same thresholds |
| Auto-mark level | `MATCH_AUTO_MARK_LEVEL` **0.70** | an accept below 0.70 becomes a suggestion; exam arrivals too |
| K of T | `CONFIRM_K` **3** within `CONFIRM_WINDOW_SECONDS` **10** | only then is the student marked present |
| Dismiss | `SUGGESTION_DISMISS_FOR_SESSION` **on** | a dismissed suggestion stays dismissed for that session |

**Where the thresholds come from.**
- **0.47:** the measured cut-off where stock VGGFace2 falsely accepts 1 pair in 1,000 (FAR
  0.1%).
- **0.39:** the cut-off at FAR 1%.

**What a mark looks like.** A mark is always a **draft**: `marked_by = ai`, with the confidence,
the time, and `unreviewed`. The instructor confirms or changes it, and only **Finalize** makes
attendance final.

### Why the 0.70 auto-mark level

A camera compares every face with every photo of every roster student, on every frame, so a
stranger's lucky score adds up. In the false-accept evaluation (a class of 40, held-out TEST
data):

| | Before | Level 0.70 (in use) | Level 0.75 |
|---|---|---|---|
| Wrong marks per session | 0.567 | 0.010 | 0.003 |
| Sessions with a wrong mark | 49.0% | 1.0% | 0.3% |
| Present students marked within 60 s | 99.99% | 98.03% | 94.27% |

The level trades a little recall for far fewer wrong marks. **It does not stop look-alikes or a
photo of an enrolled student held up to the camera.** No score can do that; only a liveness
check could, and none exists.

## 4. Enrollment: one face, one identity

- **Photos:** 3 to 5 (`ENROLL_MIN_PHOTOS`, `ENROLL_MAX_PHOTOS`), each with exactly one face.
- **Consistency:** every pair of photos must agree at ≥ **0.60** (`ENROLL_CONSISTENCY`).
  Otherwise the whole batch is refused.
- **Duplicate check** against every enrolled student of the university, under a lock, in the
  same transaction as the save:
  - **same image,** ≥ **0.97**: refused, with no override;
  - **likely** (≥ 0.47) or **possible** (≥ 0.39) the same person: the director must confirm
    they are different people, for example twins, with a written reason. This is audited in
    `confirmed_distinct_pairs`.
- **What is stored:** one vector per photo with its `model_version`, and a SHA-256 fingerprint
  of each photo file. **The photos themselves are never stored.**

**Changing the model invalidates every stored vector.** Vectors are never compared across model
versions, so students on the old version are simply not recognised: they are never
*mis*-recognised. They must be enrolled again. The platform surfaces this in three places:
- a startup warning;
- `stale_students` in `GET /api/students`;
- a banner on the enrollment page.

## 5. Proctoring: per seat, in seconds

1. **Every frame:** MTCNN faces, plus YOLO11n people (≥ 0.35) and phones (≥ 0.25) at 640 px.
2. **Seat zones.** During pre-attendance a recognised face anchors its student's seat to the
   person box around it. **Every check is per seat, never per room.**
3. **Checks:**

   | Condition | Must last |
   |---|---|
   | face not visible | **25 s** |
   | more than one person in the seat | **6 s** |
   | a phone overlapping the seat | **3 s** |

   Short gaps are tolerated, and a closed event is followed by 60 s of quiet.
4. **No identity work while monitoring.** After pre-attendance, faces are no longer embedded,
   only detected.
5. **Events are flags.** Each is stored with its confidence, time and `unreviewed`. A detection
   that fits no seat is stored with no student. Only an instructor confirms or dismisses an
   event.
6. **Evidence clips.** Frames wait a few seconds in memory. Only the flagged moment becomes a
   short H.264 clip, watched only inside Marsad.

**YOLO stays stock.** Durations are in seconds, not frames, because a room camera runs at 1–6
frames a second depending on how many people are in view.

## 6. Speed on this CPU

Median milliseconds per frame, with 2 torch threads:

| Frame | Attendance | Exam monitoring |
|---|---|---|
| 1 face | ~165 ms | ~154 ms (≈ 6.5 fps) |
| 4 faces | ~335 ms | — |
| 16 faces | ~1,100 ms | ~600 ms (≈ 1.7 fps) |

The camera sends the next frame only after the server acknowledges the previous one, so a slow
frame never builds a queue.

## 7. The `mrsad_ml` package

```
mrsad_ml/
  core/          error types
  recognition/   config/ domain/ contracts/ preprocessing/ rules/ tracking/ versioning/
                 pipelines/ infrastructure/ (loading, inference, imaging)
  proctoring/    config/ domain/ contracts/ rules/ tracking/ pipelines/ infrastructure/
  runtime/       ModelLoader
  evaluation/    shared evaluation helpers
```

- **The backend imports only `from mrsad_ml import …`.** The model-backed names load lazily, so
  the API process never imports torch.
- **Heavy libraries stay in `infrastructure/`.** torch, facenet-pytorch, Ultralytics and PIL
  are imported nowhere else.
- **Numbers live in `config/` as typed settings.** The backend passes in its own values from
  `.env`.
- **Checks:**
  - `python ML/scripts/check_structure.py` checks the layout and import rules;
  - `backend/tests/test_ml_characterization.py` pins every decision boundary.

## 8. Evaluation

Scripts are in `ML/evaluation/`, and their raw results are in [ml-results/](ml-results/).

| Script | Measures | Results |
|---|---|---|
| `evaluate_lfw_aligned.py` | LFW verification through the real pipeline | [ml_evaluation_results.json](ml-results/ml_evaluation_results.json) |
| `recognition_eval.py` | DEV/TEST recognition with confidence intervals | [ml_improvement_results.json](ml-results/ml_improvement_results.json) |
| `false_accept_eval.py` | wrong marks per session, outsiders, scenes | [false_accept_results.json](ml-results/false_accept_results.json) |
| `recognition_benchmark.py`, `quality_benchmark.py` | rosters, K-of-T, latency, photo quality | [ml_pipeline_results.json](ml-results/ml_pipeline_results.json) |
| `measure_proctoring_throughput.py` | proctoring frames per second | [proctoring_throughput.json](ml-results/proctoring_throughput.json), [clip_encode_contention.json](ml-results/clip_encode_contention.json) |
| `proctoring_benchmark.py`, `proctoring_eval.py` | proctoring accuracy | waiting for labelled exam footage |

**How a change is judged:** tune on DEV, then report once on TEST, with intervals. A change
that loosens any rule must show it adds no wrong marks.

## 9. Known limits

- **LFW is not a classroom.** It is front-lit press photos. The classroom numbers come from
  synthetic sessions built from real faces, not from recorded classes.
- **No liveness check,** so a photo of an enrolled student can be recognised. The auto-mark
  level and human review are the safeguards.
- **Twins and look-alikes are not separated by the model.** The twin rule turns them into
  questions for a person.
- **Proctoring durations are not yet validated.** They have not been checked on labelled exam
  footage.
- **Far faces are not recognised.** Faces smaller than 40 px, someone far across a room, are
  not recognised.

## 10. Weights and files

| File | In git? | Where it comes from |
|---|---|---|
| VGGFace2 weights | no | downloaded by facenet-pytorch into `~/.cache/torch/checkpoints/` on first use; the Docker image downloads and checks it by SHA-256 |
| `yolo11n.pt` | no | downloaded by Ultralytics on first use (`YOLO_WEIGHTS`); the Docker image downloads and checks it |
| `ML/finetuned_facenet_arcface_final.pth` | no | the team's Colab fine-tune; not used (see §1) |

`*.pt`, `*.pth` and `*.onnx` files are git-ignored. **Never commit model weights.**

For a step-by-step walkthrough of attendance and proctoring, from the browser to the database,
see [tutorials/ml-attendance-proctoring-guide.md](tutorials/ml-attendance-proctoring-guide.md).
