# `mrsad_ml`: the inference package

Face recognition and exam proctoring for Mrsad, inference only. Nothing here trains a model
(see [../../CLAUDE.md](../../CLAUDE.md), "Training and fine-tuning: never run locally"). The
architecture and the reason for every decision are in
[docs/ML_ARCHITECTURE.md](../../docs/ML_ARCHITECTURE.md); what was measured is in
[docs/ML_EVALUATION.md](../../docs/ML_EVALUATION.md) and [docs/ML_PIPELINE.md](../../docs/ML_PIPELINE.md).

## The one door
Everything outside the package imports `from mrsad_ml import ...` and nothing deeper: the
backend, its tests and the evaluation harness. The harness and the backend's tests also use one
more door, `from mrsad_ml.evaluation import metrics`. The model-backed names (the detectors, the
embedders, the pipelines, `ModelLoader`) load on first use, so `import mrsad_ml` never imports
torch: the API process imports the package, and only the inference workers build a model.

## Layout
```
mrsad_ml/
  __init__.py        the public surface
  core/errors/       the error types (imports no feature)
  recognition/       who is this face
  proctoring/        what is happening in each seat of an exam hall
  evaluation/        the harness's metrics, computed with recognition's own rules and tracker
  runtime/           ModelLoader: builds each model once, lazily, logged
```
Inside a feature, one folder per concern. The third column is what each layer imports when it
runs (an `if TYPE_CHECKING:` import, for annotations only, may name any layer):

| Layer | Holds | Imports at run time |
|---|---|---|
| `config/` | thresholds, durations, sizes, model facts, templates | the feature's `domain/` |
| `domain/` | the values computed and passed around | `config/` |
| `contracts/` | the `Protocol` a model plays | nothing |
| `preprocessing/` | arithmetic on inputs (numpy, no torch import) | `config/`, `domain/` |
| `rules/` | the decisions, as pure functions | `config/`, `domain/` |
| `tracking/` | state over time, one object per session or exam | `config/`, `domain/`, `rules/` |
| `versioning/` | the `model_version` of a pipeline variant | nothing |
| `pipelines/` | composition only | `domain/`, `preprocessing/`, and recognition's batching helper |
| `infrastructure/loading/` | weights to a ready model | `core/`, `config/`, `domain/` |
| `infrastructure/inference/` | the adapters that run a model | `loading/` and every layer above `pipelines/` |
| `infrastructure/imaging/` | image warps (PIL) | `config/`, `preprocessing/` |

Proctoring may use recognition (an exam frame's faces); recognition never uses proctoring.

## Where to change what

| To change | Edit |
|---|---|
| a threshold, a duration, a size | the feature's `config/`, and the backend's default for it (`backend/app/core/config/`); `backend/tests/test_ml_options.py` pins the two together |
| the matching thresholds the API applies | the backend's `MATCH_*` settings; one function builds them, `backend/app/core/inference/matching_thresholds.py` |
| how a decision is made | `recognition/rules/` or `proctoring/rules/`, with tests at the boundary (equal, just below, just above) |
| how a model is loaded | the feature's `infrastructure/loading/` |
| how a model is run | the feature's `infrastructure/inference/`, behind its contract |
| what is remembered between frames | the feature's `tracking/` (take `now` as an argument) |
| when models are built | `runtime/model_loader.py` |

A change that alters how a vector is computed needs a new `model_version` (`versioning/`) and
means every student enrolls again. A change of checkpoint is a team decision (CLAUDE.md, ML rules).

Since 2026-11-02 two switches are on (docs/ML_PIPELINE.md Part 2):
- the two-photo agreement rule (`recognition/rules/photo_agreement.py`,
  `recognition/config/agreement_config.py`);
- multi-face channels-last (`recognition/infrastructure/inference/multi_face_layout_embedder.py`,
  `recognition/config/batch_layout_config.py`).

A new switch gets its own config dataclass, because the characterization tests pin every existing
config's fields.

## The rules, and the script that checks them
- no backend, FastAPI, Pydantic or SQLAlchemy import;
- torch, torchvision, facenet-pytorch, Ultralytics and PIL only under `infrastructure/`;
- every layer a folder with an `__init__.py`, no empty layer, one responsibility per file;
- no number in logic: it is named, in `config/` or beside the one function that uses it.

```bash
backend/.venv/Scripts/python ML/scripts/check_structure.py --inventory   # from marsad/
```

## Testing
The package is tested through the backend's suite, from `marsad/backend`:
```bash
.venv/Scripts/python -m pytest tests/test_matcher.py tests/test_attendance_logic.py \
  tests/test_proctoring_logic.py tests/test_ml_models.py tests/test_ml_package.py \
  tests/test_ml_options.py tests/test_ml_duplicates.py tests/test_quality_gate.py \
  tests/test_recognition_combine.py tests/test_ml_characterization.py
```
`test_ml_characterization.py` pins every boundary, timeline and adapter detail to the last bit:
change one only on purpose. Tests marked `model` load real weights and skip, with the reason,
when the weights are absent.

## Linting
`ML/pyproject.toml` lints and formats the package with the backend's rules (ruff, line length
100); `ML/evaluation/` and the notebook are records and are not linted. mypy `--strict` runs from
the backend and follows its imports into the package.
