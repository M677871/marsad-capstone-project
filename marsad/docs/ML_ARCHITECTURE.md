# ML architecture: `mrsad_ml` as features with a layer per concern

*Written 2026-11-01, at the start of the ML architecture refactor (Step 1 of the brief), and kept
up to date batch by batch. It is the rulebook for the package, the record of why each decision was
taken, and the map from every old file and definition to its new place. The refactor changes
structure only: the models, weights, preprocessing numbers, thresholds, K-of-T, YOLO classes and
confidences, durations, `model_version`, decisions, review states and log lines are proved
identical batch by batch (§9). Progress is in [PROGRESS.md](PROGRESS.md); what is built is in
[ARCHITECTURE.md](ARCHITECTURE.md) §5; what was measured and why the model is what it is stays in
[ML_EVALUATION.md](ML_EVALUATION.md) and [ML_PIPELINE.md](ML_PIPELINE.md).*

---

## 1. The rules that do not bend

1. **Behaviour is identical.** Same models and weights, same crops and normalisation, same
   thresholds (`MATCH_ACCEPT` 0.47, `MATCH_REVIEW` 0.39, margin 0.05), K-of-T (3 in 10 s), YOLO
   classes (0, 67) and confidences (0.35, 0.25), durations (25 / 6 / 3 s, gap 5 s, cooldown 60 s),
   `model_version`, decisions and review states. Values may move into configuration; they never
   change. No accuracy tuning, no new model, no new feature.
2. **One public surface.** The backend imports only `from mrsad_ml import ...`. Every name it,
   the tests and the evaluation harness use keeps working; model-backed names stay lazy, so the
   API process still never imports torch.
3. **`mrsad_ml` imports no backend code**: no `app`, no FastAPI, no SQLAlchemy.
4. **Third-party ML libraries live in the infrastructure layers only.** torch, torchvision,
   facenet-pytorch, Ultralytics and PIL are imported at run time only under a feature's
   `infrastructure/` folder. Elsewhere they appear, if at all, under `TYPE_CHECKING` for
   annotations, which never executes.
5. **Every layer is a folder with an `__init__.py`; every distinct piece of logic is alone in a
   file named for what it holds.** No empty placeholder file or layer: a folder exists only when
   its feature has code for that layer.
6. **No number lives in logic.** Thresholds, durations, sizes and model facts are named, in the
   feature's `config/`; algorithm constants (a formula's coefficients, a file format's key names)
   are named where the one function that uses them lives.
7. **Untouchable:** the checkpoints and YOLO weights, `senior.ipynb`, the evaluation results and
   ML_EVALUATION.md. Evaluation scripts change in their import lines only; tests in their import
   lines and patch-target strings only. Nothing is deleted: removals are moves into
   `marsad/_cleanup_trash/` with a MANIFEST line. Log lines and logger names do not change.

---

## 2. What was there (the 2026-10-14 layout)

The package was layered once already (ML_PIPELINE.md §4), **by technical kind**: `config/`,
`protocols.py`, `detection/`, `embedding/`, `alignment/`, `quality/`, `matching/`, `proctoring/`,
`pipelines/`, `loader.py`, `evaluation/`, 34 modules, 145 top-level definitions. What that left:

- **Two features shared every folder.** `detection/` held MTCNN (recognition) and YOLO
  (proctoring); `config/__init__.py` held both features' settings in one file; `protocols.py` the
  roles of both; `pipelines/` both pipelines. A change to proctoring touched recognition's folders.
- **Files held several concerns.** `embedding/facenet.py` read checkpoint files, unwrapped and
  strictly loaded state dicts, located the VGGFace2 cache, hashed weights into `model_version`,
  normalised pixels and ran the network. `detection/objects.py` loaded YOLO, ran it, decided which
  boxes count, and defined the result types. `matching/decision.py` held four value types, the
  decision, the twin rule, batch consistency and the matcher. `quality/checks.py` held reason
  codes, user-facing advice, image measurements and the verdict. `alignment/similarity.py` held
  calibrated templates, the transform maths, the PIL warp and the version tag.
- **Numbers in logic:** the normalisation `(x/255 − 0.5)/0.5`, the fallback person confidence
  `0.5` (twice), the VGGFace2 weights file name, the hash chunk size; and `DEFAULT_*` aliases that
  repeated the config in three modules.
- **ML libraries outside the adapters:** torch and PIL ran in `alignment/` and, through `stack`,
  in `pipelines/recognition.py`.

---

## 3. The decisions, and why

**D-MLA-1. Feature first.** The package does three things that change for different reasons and
are owned by different parts of the platform: **recognition** (who is this face: enrollment,
attendance, exam arrivals), **proctoring** (what is happening in each seat of an exam hall) and
**evaluation** (offline measurement for the harness, never imported by the API). Each is a
feature folder. Two small folders sit beside them: **`core/`**, the shared kernel (the error
types; it imports no feature and no ML library), and **`runtime/`**, the composition root
(`ModelLoader`, which builds both features' models, so it can live in neither). This mirrors the
backend's standard (ARCHITECTURE_STANDARD.md §2–§3): features, a core that imports no feature,
and a composition root beside them.

**D-MLA-2. A layer per concern, inside each feature.** The layers a feature may have, each a
folder, each present only when the feature has code for it:

| Layer | Holds | Why it is a layer of its own |
|---|---|---|
| `config/` | frozen dataclasses with the calibrated defaults; model facts; calibrated templates | One place says what the feature is tuned to. A change is one line `git diff` shows. |
| `domain/` | the values the feature computes and passes around: results, parameters, codes | Typed results instead of loose tuples; no behaviour beyond what describes the value. |
| `contracts/` | the `Protocol`s a model plays (`FaceDetector`, `Embedder`, `Matcher`, `ObjectDetector`) | Pipelines and callers depend on roles, never on a concrete model (DIP). |
| `preprocessing/` | pure array maths on inputs: pixel normalisation, the similarity transform, quality measurements | Testable with no model; numpy only. |
| `rules/` | pure decisions: accept/review/reject, the twin rule, consistency, scoring, duplicate tiers, the quality verdict, which detections count, the per-seat conditions | The decisions are the product. They stay small, pure and exhaustively tested. |
| `tracking/` | state over time: K-of-T confirmation, seat zones, the person tracker, the watcher | The only mutable logic; one object per session, exam or camera, in the API process. |
| `versioning/` | naming the embedding space a vector lives in (`model_version` variants) | A variant that changes vectors must change its name; one place owns that. |
| `pipelines/` | orchestration only: compose a detector and an embedder (and an object detector) | No logic of their own, so a new model never touches them. |
| `infrastructure/loading/` | reading weights: checkpoint unwrapping and strict loading, the VGGFace2 cache, hashing weights, loading YOLO | File and weight I/O apart from running the model. |
| `infrastructure/inference/` | running models: the MTCNN, FaceNet and YOLO adapters, flip averaging, crop batching | The only code that calls a network. |
| `infrastructure/imaging/` | image warps that need PIL (five-point alignment) | Pixel resampling is neither a rule nor a model. |

**D-MLA-3. One public surface; layer `__init__` files document.** `mrsad_ml/__init__.py` stays
the one door (the backend's rule). It imports each pure name from the module that defines it and
resolves the model-backed names lazily (PEP 562, `_LAZY`), exactly as before. Feature and layer
`__init__.py` files carry the docstring that says what the layer holds and its rule; they do not
re-export, because nothing outside the package imports a layer, and eager re-exports would pull
torch into the API through a package import. The one exception is `evaluation/metrics/`, whose
`__init__` re-exports the metric functions because the harness imports that layer
(`from mrsad_ml.evaluation import metrics`).

**D-MLA-4. The infrastructure boundary.** torch, torchvision, facenet-pytorch, Ultralytics and
PIL are imported at run time only under `<feature>/infrastructure/`. numpy is allowed in
`preprocessing/` and `rules/`: it is the package's arithmetic (cosine scores, the Laplacian,
the Umeyama transform), not a model framework, and the API process already imports it. A
crop is a torch tensor, so value types and contracts name `Tensor` and `Image` under
`TYPE_CHECKING` only. The one infrastructure call from a pipeline is `stack_faces`: the
`Embedder` contract takes one `(N, 3, 160, 160)` batch, and batching tensors is a torch
operation, so it lives with the adapters and the pipeline calls it.

**D-MLA-5. Dependency direction.** `config` ← `domain` ← `contracts`, `preprocessing` ←
`rules` ← `tracking` ← `pipelines`; `infrastructure` may use all of those; `runtime` composes the
infrastructure. Proctoring may use recognition (it detects faces and reads recognition's result
types); recognition never imports proctoring. `core` imports nothing of the package; `evaluation`
uses recognition. Inside the package a module imports the module that defines a name, never a
feature or the root surface (no import cycles, and no accidental eager import of torch). A rule may
*read* a tracker it is handed (the per-seat checks read the camera's `SeatMap`): it names the type
under `TYPE_CHECKING` and never builds one, so the run-time direction stays one-way.

**D-MLA-6. Configuration, and how it is injected.** Every tunable is a frozen dataclass field
with its calibrated default (`FaceDetectorConfig`, `EmbedderConfig`, `MatchingConfig`,
`DuplicateConfig`, `ConfirmationConfig`, `QualityConfig`, `ObjectDetectorConfig`, `Durations`,
`WatcherConfig`, `SeatConfig`, `TrackerConfig`). The package reads no environment. The backend
owns the environment (`app/core/config/`) and injects values in two places: the inference worker
builds the three model configs from its `WorkerConfig` (`ModelLoader(face_detector=...,
embedder=..., object_detector=...)`), and the API-side rules receive `Thresholds`, `Durations` and
`DuplicateThresholds` built from the settings. A test pins the backend's defaults to the
package's (`test_ml_options.py`), so the two cannot drift.

**D-MLA-7. Loading apart from inference.** `infrastructure/loading/` turns a file into a ready
model and its `model_version` (the checkpoint's or the cache file's SHA-256); `infrastructure/
inference/` only runs it. `runtime/ModelLoader` decides *when*: each model once, lazily, in the
worker's order (embedder, then MTCNN; YOLO on the first exam frame), with the same three log
lines on the `mrsad_ml` logger.

**D-MLA-8. Typed results.** Every result is a frozen dataclass (`DetectedFace`, `EmbeddedFace`,
`EmbedderInfo`, `MatchDecision`, `Sighting`, `FaceQuality`, `QualityVerdict`, `Detection`,
`SceneDetections`, `Scene`, `Observation`, `EventOpened`, `EventClosed`, `FrameOutcome`).
`Box`, `Landmarks` and `(box, confidence)` stay tuple aliases: they are the backend's and the
tests' value types and changing them would change every caller.

**D-MLA-9. State and concurrency (unchanged).** No module-level mutable state anywhere in the
package. Models are built once per inference worker process (spawned) and are not thread-safe by
contract. The trackers are plain objects owned by the API process, one per attendance session,
exam or camera, driven from a single event loop. Workers stay stateless: bytes in, vectors out.

**D-MLA-10. Patterns, where they earn their place.**

| Pattern | Where | Why |
|---|---|---|
| Ports (`Protocol`) | `contracts/` | Pipelines and the harness depend on roles; fakes in tests satisfy them |
| Adapter | `infrastructure/inference/` | Each wraps one third-party model behind its contract |
| Decorator | `FlipAveragingEmbedder` | An `Embedder` around an `Embedder` |
| Composition root / factory | `runtime/ModelLoader` | The one place that picks implementations and decides lifetimes |
| Value object | `domain/` | Results that can be compared, logged and asserted on |
| Pure functions | `rules/`, `preprocessing/` | Decisions testable at every boundary, with no model |

**Deliberately not used:** a dependency-injection container, abstract base classes (the
`Protocol`s are structural, so fakes need no inheritance), plugin registries, and a single
"`MLConfig`" object: each consumer receives the one config it needs (ISP).

**D-MLA-11. Backend call sites.** Changed only to import or wire: the matching `Thresholds` built
from the settings in one function instead of three, the number of candidates a decision reads
named instead of `limit=2`, and the worker's YOLO defaults taken from the package's config instead
of repeated literals (§7). Every stored value, published payload and API response is unchanged.

---

## 4. The target tree

```
ML/mrsad_ml/
  __init__.py                 the one public surface (every name as before; model-backed names lazy)
  py.typed
  core/                       shared kernel: imports no feature and no ML library
    errors/                   ml_errors.py (MrsadMLError, ModelUnavailableError, NoFaceError, MultipleFacesError)
  recognition/                who is this face: enrollment, attendance, exam arrivals
    config/                   model_facts, face_detector_config, embedder_config, matching_config,
                              duplicate_config, confirmation_config, quality_config, alignment_templates
    domain/                   detected_face, embedded_face, embedder_info, candidate, match_decision,
                              thresholds, sighting, duplicate_tiers, duplicate_thresholds,
                              face_quality, quality_reasons
    contracts/                face_detector, embedder, matcher
    preprocessing/            pixel_normalisation, similarity_transform, quality_measurements
    rules/                    match_rule, twin_rule, batch_consistency, threshold_matcher,
                              student_scoring, duplicate_rule, quality_rule, face_filter
    tracking/                 confirmation_window, attendance_tracker
    versioning/               model_versions, variant_tags
    pipelines/                recognition_pipeline
    infrastructure/           the only place recognition imports torch, facenet-pytorch or PIL
      loading/                weights_fingerprint, vggface2_cache, checkpoint_reader, facenet_weights
      inference/              mtcnn_face_detector, facenet_embedder, flip_averaging_embedder, face_batching
      imaging/                five_point_warp
  proctoring/                 what is happening in each seat of an exam hall
    config/                   model_facts, object_detector_config, durations, watcher_config,
                              seat_config, tracker_config
    domain/                   event_types, box_geometry, object_detections, observation,
                              watcher_outcomes, tracked_person, scene
    contracts/                object_detector
    rules/                    seat_conditions, seat_checks, seat_anchor, track_confirmation,
                              detection_classes
    tracking/                 seat_zone, seat_map, person_tracker, watched_condition, proctoring_watcher
    pipelines/                proctoring_pipeline
    infrastructure/           the only place proctoring imports Ultralytics
      loading/                yolo_weights
      inference/              yolo_object_detector
  evaluation/                 offline measurement for ML/evaluation/ (never imported by the API)
    metrics/                  verification_metrics, enrollment_gallery, roster_candidates,
                              identification_metrics, session_metrics
  runtime/                    composition root: model_loader (ModelLoader)
```

---

## 5. Where every definition goes

Pass 1 moves each definition whole (its code object is identical, §9). Pass 2 then separates what
still shares a function; those rows are marked **(P2)**. Each old file ends in
`_cleanup_trash/ML/mrsad_ml/<same path>`.

| Old place | Definition | New place |
|---|---|---|
| `__init__.py` | `_LAZY`, `__getattr__`, `__all__`, `__version__` | `__init__.py` (paths updated; `alignment_tag` added to the surface, for the harness) |
| `config/__init__.py` | `EMBEDDING_DIMENSIONS`, `IMAGE_SIZE` | `recognition/config/model_facts.py` |
| | `PERSON_CLASS`, `PHONE_CLASS` | `proctoring/config/model_facts.py` |
| | `CheckpointSource`, `EmbedderConfig` | `recognition/config/embedder_config.py` |
| | `Combine`, `MatchingConfig` | `recognition/config/matching_config.py` |
| | `FaceDetectorConfig` | `recognition/config/face_detector_config.py` |
| | `DuplicateConfig` | `recognition/config/duplicate_config.py` |
| | `ConfirmationConfig` | `recognition/config/confirmation_config.py` |
| | `QualityConfig` | `recognition/config/quality_config.py` |
| | `ObjectDetectorConfig` | `proctoring/config/object_detector_config.py` |
| | `Durations` (`for_type`) | `proctoring/config/durations.py` |
| | `WatcherConfig` | `proctoring/config/watcher_config.py` |
| | `SeatConfig` | `proctoring/config/seat_config.py` |
| | `TrackerConfig` | `proctoring/config/tracker_config.py` |
| `errors.py` | the four error types | `core/errors/ml_errors.py` |
| `protocols.py` | `FaceDetector`, `Embedder`, `Matcher` | `recognition/contracts/face_detector.py`, `embedder.py`, `matcher.py` |
| | `ObjectDetector` | `proctoring/contracts/object_detector.py` |
| `loader.py` | `logger`, `ModelLoader` | `runtime/model_loader.py` (logger name `mrsad_ml` unchanged) |
| `detection/faces.py` | `Landmarks`, `DetectedFace` | `recognition/domain/detected_face.py` |
| | `MtcnnFaceDetector` | `recognition/infrastructure/inference/mtcnn_face_detector.py` |
| | `_is_large_enough` | with the detector; **(P2)** the probability-and-size rule → `recognition/rules/face_filter.py` |
| | `DEFAULT_MARGIN`, `DEFAULT_MIN_FACE_SIZE`, `DEFAULT_MIN_PROBABILITY` | with the detector; **(P2)** removed: the defaults read `FaceDetectorConfig` directly |
| | `stack` (public `stack_faces`) | `recognition/infrastructure/inference/face_batching.py` |
| `detection/objects.py` | `Detection`, `SceneDetections`, `_shorter_side` | `proctoring/domain/object_detections.py` |
| | `YoloObjectDetector` | `proctoring/infrastructure/inference/yolo_object_detector.py`; **(P2)** its weight loading → `proctoring/infrastructure/loading/yolo_weights.py`, its "which boxes count" → `proctoring/rules/detection_classes.py` |
| | `DEFAULT_PERSON_CONFIDENCE`, `DEFAULT_PHONE_CONFIDENCE` | with the detector; **(P2)** removed (read `ObjectDetectorConfig`) |
| `embedding/facenet.py` | `EmbedderInfo` | `recognition/domain/embedder_info.py` |
| | `file_sha256` | `recognition/infrastructure/loading/weights_fingerprint.py` |
| | `vggface2_cache_path` | `recognition/infrastructure/loading/vggface2_cache.py` (**P2**: the file name → `config/model_facts.py`) |
| | `_DROPPABLE_PREFIX`, `_STATE_DICT_KEYS`, `_strip_classifier`, `_unwrap` | `recognition/infrastructure/loading/checkpoint_reader.py` |
| | `FaceEmbedder` | `recognition/infrastructure/inference/facenet_embedder.py`; **(P2)** `from_checkpoint`/`stock_vggface2` load through `loading/facenet_weights.py`, `embed` normalises through `preprocessing/pixel_normalisation.py` |
| | `_prepare` | with `FaceEmbedder`; **(P2)** → `loading/facenet_weights.py` |
| `embedding/tta.py` | `FlipAveragingEmbedder` | `recognition/infrastructure/inference/flip_averaging_embedder.py` |
| | `FLIP_TTA_TAG` | `recognition/versioning/variant_tags.py` |
| `embedding/versions.py` | `derived_version` | `recognition/versioning/model_versions.py` |
| `alignment/similarity.py` | `TEMPLATE_112`, `BORDER`, `TEMPLATE`, `MTCNN_TEMPLATE`, `TEMPLATES` | `recognition/config/alignment_templates.py` (calibrated numbers) |
| | `ALIGNMENT_TAG`, `alignment_tag` | `recognition/versioning/variant_tags.py` |
| | `similarity_transform` | `recognition/preprocessing/similarity_transform.py` |
| | `align` (public `align_face`) | `recognition/infrastructure/imaging/five_point_warp.py` |
| `quality/checks.py` | the eight reason codes, `ADVICE` | `recognition/domain/quality_reasons.py` |
| | `FaceQuality`, `QualityVerdict` | `recognition/domain/face_quality.py` |
| | `_grey`, `_laplacian_variance`, `measure` | `recognition/preprocessing/quality_measurements.py` (**P2**: the BT.601 weights named) |
| | `judge` | `recognition/rules/quality_rule.py` |
| `matching/decision.py` | `Candidate` | `recognition/domain/candidate.py` |
| | `Outcome`, `MatchDecision` | `recognition/domain/match_decision.py` |
| | `Thresholds` | `recognition/domain/thresholds.py` |
| | `decide` | `recognition/rules/match_rule.py` |
| | `review_confirmed_twins` | `recognition/rules/twin_rule.py` |
| | `consistency` | `recognition/rules/batch_consistency.py` |
| | `ThresholdMatcher` | `recognition/rules/threshold_matcher.py` |
| `matching/confirmation.py` | `Outcome`, `Sighting` | `recognition/domain/sighting.py` |
| | `_Window` | `recognition/tracking/confirmation_window.py` |
| | `AttendanceTracker` | `recognition/tracking/attendance_tracker.py` |
| `matching/scoring.py` | `student_score` | `recognition/rules/student_scoring.py` |
| `matching/duplicates.py` | `DuplicateTier`, `TIER_ORDER` | `recognition/domain/duplicate_tiers.py` |
| | `DuplicateThresholds` | `recognition/domain/duplicate_thresholds.py` |
| | `duplicate_tier`, `most_severe` | `recognition/rules/duplicate_rule.py` |
| `pipelines/recognition.py` | `EmbeddedFace` | `recognition/domain/embedded_face.py` |
| | `RecognitionPipeline` | `recognition/pipelines/recognition_pipeline.py` |
| `pipelines/proctoring.py` | `Scene` | `proctoring/domain/scene.py` |
| | `ProctoringPipeline` | `proctoring/pipelines/proctoring_pipeline.py` |
| `proctoring/events.py` | `EventType`, the three types, `ALL_TYPES` | `proctoring/domain/event_types.py` |
| `proctoring/geometry.py` | `Box`, `area`, `intersection`, `iou`, `containment`, `centre` | `proctoring/domain/box_geometry.py` |
| `proctoring/rules.py` | `Observation` | `proctoring/domain/observation.py` |
| | `observations_for_seat` | `proctoring/rules/seat_conditions.py` |
| `proctoring/checks.py` | `Scored`, `seat_observations`, `seat_keys` | `proctoring/rules/seat_checks.py` (**P2**: the fallback confidence 0.5 named in `config/model_facts.py`) |
| | `seat_box_for_face` | `proctoring/rules/seat_anchor.py` |
| `proctoring/tracker.py` | `TrackedPerson` | `proctoring/domain/tracked_person.py` |
| | `PersonTracker` | `proctoring/tracking/person_tracker.py` |
| | `confirmed_people` | `proctoring/rules/track_confirmation.py` |
| `proctoring/seats.py` | `SeatZone` | `proctoring/tracking/seat_zone.py` |
| | `SeatMap` | `proctoring/tracking/seat_map.py` |
| | `DEFAULT_OVERLAP`, `DEFAULT_SMOOTHING` | with the seat classes; **(P2)** removed (read `SeatConfig`) |
| `proctoring/watcher.py` | `_Condition` | `proctoring/tracking/watched_condition.py` |
| | `EventOpened`, `EventClosed`, `FrameOutcome` | `proctoring/domain/watcher_outcomes.py` |
| | `ProctoringWatcher` | `proctoring/tracking/proctoring_watcher.py` |
| `evaluation/metrics.py` | `_pair_scores`, `_tar_at_far`, `_eer`, `verification` | `evaluation/metrics/verification_metrics.py` |
| | `Enrolled`, `Gallery`, `_weakest_pair`, `build_gallery` | `evaluation/metrics/enrollment_gallery.py` |
| | `_candidates` | `evaluation/metrics/roster_candidates.py` (used by identification and sessions) |
| | `Tally`, `_classify_genuine`, `identification` | `evaluation/metrics/identification_metrics.py` |
| | `sessions` | `evaluation/metrics/session_metrics.py` |
| the 9 folder `__init__.py` files | docstrings | the new folders' `__init__.py` docstrings; the old ones to the trash |

**(P2) refactors that add a file and change no value:** `recognition/preprocessing/
pixel_normalisation.py` (`(x/255 − 0.5)/0.5` with its three numbers named in
`config/model_facts.py`), `recognition/infrastructure/loading/facenet_weights.py` (building the
network from the fine-tuned checkpoint or the stock weights), `recognition/rules/face_filter.py`,
`proctoring/infrastructure/loading/yolo_weights.py`, `proctoring/rules/detection_classes.py`. The
private names `_Window` and `_Condition` become `ConfirmationWindow` and `WatchedCondition`, and
the two module-level `Outcome` aliases `MatchOutcome` and `SightingOutcome`: none is public.
Three private helpers that another module now imports lose their underscore: `_strip_classifier`
and `_unwrap` become `strip_classifier` and `unwrap_state_dict` (used by `facenet_weights.py`), and
`_candidates` becomes `candidates_for` (used by the identification and session metrics). Each is
identical apart from its name, and none of the three is public either.

---

## 6. The two flows, layer by layer

**Recognition** (an attendance frame, an enrollment photo, an exam arrival):
1. backend worker: decode the JPEG (backend, `core/inference/pool.py`);
2. `runtime/ModelLoader.recognition()` → `RecognitionPipeline` (built once per worker);
3. `pipelines/recognition_pipeline` asks the `FaceDetector` contract →
   `infrastructure/inference/mtcnn_face_detector` (MTCNN), which keeps a face by
   `rules/face_filter` (p ≥ 0.95 and both sides ≥ 40 px) and crops it (margin 20, 160 px);
4. optionally `preprocessing/quality_measurements` (enrollment's gate);
5. `infrastructure/inference/face_batching` stacks the crops; the `Embedder` contract →
   `infrastructure/inference/facenet_embedder` normalises (`preprocessing/pixel_normalisation`)
   and runs InceptionResnetV1, then L2-normalises;
6. the API process: the backend's pgvector search scores the roster (`rules/student_scoring` is the
   same rule in numpy), `rules/match_rule.decide` (0.47 / 0.39 / 0.05), `rules/twin_rule`, then
   `tracking/attendance_tracker` (3 in 10 s), or `rules/quality_rule`, `rules/batch_consistency`
   and `rules/duplicate_rule` for enrollment.

**Proctoring** (an exam-hall frame):
1. backend worker: decode once; `ModelLoader.proctoring()` → `ProctoringPipeline` (YOLO built on
   the first exam frame);
2. `pipelines/proctoring_pipeline`: faces through the recognition pipeline (embedded only during
   pre-attendance), then the `ObjectDetector` contract → `infrastructure/inference/
   yolo_object_detector`, which keeps people ≥ 0.35 and phones ≥ 0.25 (`rules/detection_classes`);
3. the API process: `tracking/person_tracker`; arrivals → `rules/match_rule` →
   `rules/seat_anchor` → `tracking/seat_map`; monitoring → `rules/seat_checks` (with
   `rules/seat_conditions`) → `tracking/proctoring_watcher` (25 / 6 / 3 s, gap 5 s, cooldown 60 s)
   → `domain/watcher_outcomes` → the backend stores an `unreviewed` event.

---

## 7. Backend call sites

| Call site | Change | Why it stays identical |
|---|---|---|
| everywhere | `from mrsad_ml import ...` as before | the surface keeps every name |
| `features/attendance/services/live_attendance_service.py`, `features/proctoring/services/live_proctoring_service.py`, `features/enrollment/services/verification_service.py` | the matching `Thresholds` come from one function, `app/core/inference` `thresholds_from(settings)` (attendance keeps the name for its own callers and tests, as an explicit re-export, `import thresholds_from as thresholds_from`: mypy `--strict` rejected the plain import on the first run, which was rolled back and redone) | the same three settings into the same three fields |
| the same three | `limit=2` → `limit=DECISION_CANDIDATES` (2, named in recognition's matching config) | the same number; the SQL is the same |
| `app/core/inference/pool.py` `WorkerConfig` | YOLO defaults read `ObjectDetectorConfig` instead of repeating its literals | the same values; `main.py` passes the settings anyway |

---

## 8. Adding to it

- **A face detector or embedder:** an adapter in `recognition/infrastructure/inference/` that
  satisfies `contracts/face_detector` or `contracts/embedder`; its weight loading in
  `infrastructure/loading/`; its tunables in `config/`; wire it in `runtime/model_loader.py`. A
  model that changes the vectors needs its own `model_version` (`versioning/`) and means
  re-enrolling every student (CLAUDE.md, ML rules). The pipelines do not change.
- **An object detector:** the same in `proctoring/` against `contracts/object_detector`.
- **A rule:** a pure function in the feature's `rules/`, its numbers in `config/`, tests at every
  boundary (exactly equal, just below, just above). Rules never import infrastructure.
- **State over time:** a class in `tracking/` that takes `now` as an argument (nothing reads the
  wall clock).
- **Tests:** the backend suite holds the package's tests (`backend/tests/test_ml_*.py`,
  `test_matcher.py`, `test_attendance_logic.py`, `test_proctoring_logic.py`); they import only
  `from mrsad_ml import ...`. Model-loading tests are marked `model` and skip, with the reason,
  when weights are absent.
- **Structure:** `python ML/scripts/check_structure.py` checks the layout and the boundaries.

---

## 9. How every batch is proved

- **Pass 1 (moves):** every function's and method's code object (bytecode, constants, names; no
  line numbers) and every top-level definition's syntax tree is identical before and after, by
  name; only import lines and module docstrings differ.
- **Every batch:** ruff, ruff format and mypy `--strict`; the ML tests and the full backend suite
  (every baseline id with the same outcome; 710 at Step 0, plus the characterization tests) and
  its SQL trace outside the measured run-to-run noise; the OpenAPI document and route table; the
  frozen backend pieces byte-identical; the settings snapshot; the **ML golden check**
  (`_cleanup_trash/golden/golden_ml.py`: fixed images through the real pipelines, about 98,500
  values compared exactly); an interleaved A/B latency and memory comparison; a fresh-venv install
  from the requirements files with `import mrsad_ml` and an API start.
- **Latency, corrected after ml-03 (2026-11-01):** one long-lived worker per side carries a
  per-process bias of up to about ±6% on some operation (an A/A run, the same code on both sides,
  showed −6.3% with an interval that excluded zero), which an interval over that run's samples
  cannot see. From ml-04 on, the A/B spreads 30 rounds over 3 fresh pairs of workers and pools the
  samples (the same verdict statistic: the 10th-percentile ratio, at most +5%), and the
  pure-Python operations are also timed across 16 fresh process pairs. Calibration (A/A): worst
  +2.4%, best −5.4% with 3 pairs; within ±0.3% across process pairs. ml-03's first single-pair run
  had flagged three operations (+11.3%, +7.3%, +5.3%); measured again the corrected way it was
  within +2.1%, and so was every later batch.
- **At the end:** the evaluation scripts on their data sets, before and after, and the real chain
  on a throwaway stack (enrollment, live attendance, a proctoring alert).

---

## 10. Needs your decision

Listed as found; the final report repeats them.

1. **Ultralytics is in no requirements file** (CLEANUP_REPORT.md already lists it). A fresh venv
   built from the requirements files starts the API but cannot load YOLO.
2. **The enrollment batch rule lives in the backend.** `enrollment_service._weakest_pair` computes
   the pairwise agreement in pure Python; `mrsad_ml.consistency` only takes the minimum. Moving the
   computation into the package is a backend logic change, so it stays.
3. **`ML/evaluation/derive_alignment_template.py`'s docstring names `alignment/similarity.py`.**
   Evaluation scripts may change in import lines only; the template now lives in
   `recognition/config/alignment_templates.py`.
4. **104 stale `.pyc` files under `backend/app/`**, left by the 2026-10-26/27 backend refactor
   (their sources moved). Harmless (Python ignores a compiled file whose source is gone) and
   gitignored; outside the ML call sites, so not touched. The team may delete those `__pycache__`
   folders whenever convenient.

---

## 11. Results (2026-11-02)

Seven batches, each verified on its own: ml-02 (errors, config, event types), ml-03 (recognition,
moved), ml-04 (proctoring, the loader, the metrics, moved), ml-05 and ml-06 (the two refactoring
passes), ml-07 (the backend call sites; its first run failed mypy, was rolled back and redone) and
ml-08 (formatting, one docstring, the package README).

| Proof | Result |
|---|---|
| Moves (ml-02 to ml-04) | every definition's syntax tree identical to the original package, by name; every code object identical, the five `ModelLoader` builders differing only in the module path of a function-local import |
| Refactoring passes (ml-05, ml-06) | each changed definition listed and read: renames identical apart from the name; moved bodies verbatim; every named literal equal to the literal it replaced; every resolved default unchanged |
| Cleanup (ml-08) | syntax trees and code objects identical to ml-07's |
| Configured values | 112 compared old home against new: 89 moved unchanged (`MATCH_ACCEPT` 0.47 and `MATCH_REVIEW` 0.39, K-of-T 3 in 10 s, the YOLO classes and confidences, the durations, cooldown and gap among them); 2 `SeatMap` defaults now name the config the removed `DEFAULT_*` aliases stood for; 11 added (8 named literals, the renamed classes' fields); 10 removed (7 aliases, the old class names' fields) |
| Backend tests | 710 baseline ids with the same outcomes, plus 79 characterization tests, after every batch |
| SQL | every statement, COMMIT and ROLLBACK in the same order, test by test, outside the known run-to-run noise |
| API | OpenAPI document, route table, dependency trees, DDL and the settings snapshot identical |
| Golden check | 98,557 values identical, after every batch |
| Evaluation | the detection, embedding and quality caches of the 4,989-image LFW subset byte-identical; 3,142 result values identical (verification, rosters, K-of-T sessions, the quality gate, LFW-aligned for both checkpoints, the alignment template, the proctoring smoke run's four events to the last bit of their confidence); only timings and the smoke run's random seat names left out |
| Checkpoints | md5 unchanged: the fine-tuned `.pth`, both `yolo11n.pt`, VGGFace2, MTCNN's three networks |
| Frozen files | `senior.ipynb`, ML_EVALUATION.md and the results JSON in `docs/` unchanged; the three evaluation scripts changed in 14 import lines only |
| Latency | 60 rounds over 6 fresh pairs of workers: every operation within +2.4% (`embed: 1 face`), most within ±1%; the pure-Python operations across 24 process pairs within +0.8% |
| Memory | resident after loading 531.8 MiB against 529.7 (+0.4%), peak 543.7 against 542.3 MiB (+0.3%) |
| Fresh venv | the requirements files plus `pip install -e ../ML`: 87 distributions, every public name resolves (93), the API starts with face recognition ready, 63 paths, no error line |
| Structure | `ML/scripts/check_structure.py`: OK, 110 modules; ruff, ruff format and mypy `--strict` clean |
| Real run | the full chain and a model-raised alert on a throwaway stack (fake webcam of LFW photographs; enrollment, live attendance, an exam with a paired camera): both suites passed (19 + 6, same ids); the ML rows identical (3 embeddings with the same `model_version`, the attendance mark by `ai` and `confirmed`, the exam register, the `multiple_persons` event at 0.890135); the alert identical (`phone_detected`, 0.8162442445755005, `unreviewed`, two clips). The attendance confidence is the best sighting among frames a browser captures on its own clock: the Sunday baseline stored 0.922646; on the day of the final runs the original code (committed backend, original package) and the refactored code both stored 0.921006, twice for the refactored. Only timings differed (`held_seconds`, frames per ten seconds) |

---

## 12. Added after the refactor (2026-11-02): the measured improvements

*Added 2026-11-02 with [ML_PIPELINE.md](ML_PIPELINE.md) Part 2. New code only; the rules of §1 and
the layout of §4 stand.*

| New file | Layer | Holds |
|---|---|---|
| `recognition/config/agreement_config.py` | `config/` | `AgreementConfig` (the backend's `MATCH_TWO_PHOTO_AGREEMENT`) |
| `recognition/rules/photo_agreement.py` | `rules/` | `two_best_mean`, `require_agreement`: the two-photo agreement rule (R-AGREE) |
| `recognition/config/batch_layout_config.py` | `config/` | `BatchLayoutConfig`, `MULTI_FACE_BATCH` (the backend's `INFERENCE_MULTI_FACE_CHANNELS_LAST`) |
| `recognition/infrastructure/inference/multi_face_layout_embedder.py` | `infrastructure/inference/` | `MultiFaceLayoutEmbedder`, an `Embedder` decorator like `FlipAveragingEmbedder` (R-SPEED) |

- **`runtime/model_loader.py`:** `ModelLoader(batch_layout=...)` wraps the embedder when the
  layout switch is on. The composition root picks the implementations (D-MLA-7).
- **The surface:** 98 names. Five were added: `AgreementConfig`, `require_agreement`,
  `two_best_mean`, `BatchLayoutConfig`, and `MultiFaceLayoutEmbedder`, which is lazy (20 lazy
  names in all). The API process still imports no torch.
- **A new switch is a new config class, never a new field.** `backend/tests/test_ml_characterization.py`
  pins every existing config's fields exactly, so a switch added to `MatchingConfig` or
  `EmbedderConfig` would have changed a pinned assertion. Each switch is its own frozen dataclass,
  and a backend test pins the backend's default to it.
- **One deliberate exception: `INFERENCE_MULTI_FACE_CHANNELS_LAST`.**
  - The platform turns it on: the setting and `WorkerConfig` default to true.
  - `BatchLayoutConfig` itself defaults to false. That keeps `ModelLoader()` handing its pipeline
    the plain embedder, which `test_ml_package.py` pins.
  - `test_ml_improvements_layout.py` pins all three defaults.
- **The backend:**
  - `features/enrollment/services/agreement_service.py`: `guard_photo_agreement`. Live attendance
    calls it after the twin rule; exam arrivals and the enrollment check call it too.
  - `features/enrollment/repositories/embedding_repository.py`: `best_photo_similarities`, one
    query, run only when a face was accepted or suggested.
  - `core/config/recognition.py`: the two settings.
  - `core/inference/pool.py` and `main.py`: `WorkerConfig.multi_face_channels_last` and its wiring.
- **The evaluation harness** (`ML/evaluation/`, outside the package):
  - modules in `harness/`: `splits.py`, `bootstrap.py`, `conditions.py`, `rosters.py`,
    `sessions.py`, `frame_cost.py`, `policies.py`, `preps.py`, `scenarios.py`;
  - entry points: `recognition_eval.py` and `proctoring_eval.py`;
  - it imports only the surface and `mrsad_ml.evaluation.metrics`, which the structure check
    enforces.
- **`ML/scripts/check_structure.py`:** OK, 114 modules.

## 13. Added 2026-11-05: the auto-mark level (false accepts)

*Added with [ML_PIPELINE.md](ML_PIPELINE.md) Part 3. New code only; the rules of §1 and the
layout of §4 stand.*

| New file | Layer | Holds |
|---|---|---|
| `recognition/config/auto_mark_config.py` | `config/` | `AutoMarkConfig` (the backend's `MATCH_AUTO_MARK_LEVEL`; `None` = off) |
| `recognition/rules/auto_mark_level.py` | `rules/` | `require_auto_mark_level`: an accept below the level becomes a review (R-LEVEL) |

- **The surface:** 100 names. Two were added, both eager and pure: `AutoMarkConfig` and
  `require_auto_mark_level`. The API process still imports no torch.
- **The backend:**
  - `core/config/recognition.py`: `match_auto_mark_level` (empty = off) and
    `suggestion_dismiss_for_session`;
  - `process_frame` (live attendance) and exam arrivals call the rule after the two-photo
    agreement;
  - `LiveSession.dismissed`, filled by `decide_suggestion` on a dismissal, stops the camera
    suggesting that student again in the session.
- **The harness** (`ML/evaluation/`): `false_accept_eval.py`, and in `harness/`:
  `face_scores.py`, `jitter.py`, `scenes.py`, `synthetic.py`, `domains.py`; `policies.py` gained
  `agree` and `level:`.
- **Scripts** (`backend/scripts/`): `diagnose_false_accept.py` and `.sql`, read-only;
  `audit_duplicate_faces.py`'s import repaired (broken since the 2026-10-26 refactor).
- **`ML/scripts/check_structure.py`:** OK, 116 modules.
