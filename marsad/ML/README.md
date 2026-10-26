# Mrsad models (`marsad/ML`)

The inference side of Mrsad's machine learning, plus the record of how a model was trained
offline. **Nothing here trains anything on this machine.** Model work means a Colab (GPU)
notebook handed to the team (see [CLAUDE.md](../CLAUDE.md), "Training and fine-tuning: never run
locally").

| Path | What |
|---|---|
| `mrsad_ml/` | The inference package the API runs in its worker processes: face detection (MTCNN), face embedding (InceptionResnetV1), the matcher, and proctoring's object detector (YOLO) and seat tracking. It holds pure logic, with no HTTP or database. |
| `evaluation/` | `evaluate_lfw_aligned.py`, which measures recognition on LFW, and `measure_proctoring_throughput.py`. Their results are in [docs/ML_EVALUATION.md](../docs/ML_EVALUATION.md) and `docs/*.json`. |
| `senior.ipynb` | The training notebook (Colab), kept as the record of the fine-tuning experiment. |
| `pyproject.toml` | Packages `mrsad_ml` only. Its torch dependencies are installed by the backend instead (below). |

## Install (into the backend's venv)
From `marsad/backend`, after its requirements:
```bash
.venv/Scripts/python -m pip install -e ../ML
```
torch, torchvision and facenet-pytorch come from the backend's `requirements-ml.txt` and
`requirements-nodeps.txt`. facenet-pytorch pins versions that cannot install on Python 3.13, so it
goes in `--no-deps` (see the comments in those files). Ultralytics (YOLO) is not pinned in any
file yet; [docs/CLEANUP_REPORT.md](../docs/CLEANUP_REPORT.md) lists it for the team.

## Which weights run
- **Faces:** facenet-pytorch's stock **VGGFace2** weights, downloaded once into torch's cache
  (decision D-ML-7, measured in ML_EVALUATION.md). The team's fine-tuned checkpoint
  (`*.pth`, gitignored) can be selected with `FACE_CHECKPOINT_SOURCE=finetuned`, but measured
  worse, so it is not the default.
- **Objects:** stock YOLO11n (`yolo11n.pt`, gitignored), downloaded by Ultralytics on first use.

No weights are ever committed (`*.pth` and `*.pt` are gitignored).

## Test
The package is tested through the backend's suite: `test_matcher.py`,
`test_attendance_logic.py`, `test_proctoring_logic.py`, and `test_ml_models.py`, which loads the
real weights and is skipped, with the reason shown, when they are absent. Run the suite from
`marsad/backend`:
```bash
.venv/Scripts/python -m pytest tests/test_matcher.py tests/test_attendance_logic.py tests/test_proctoring_logic.py tests/test_ml_models.py
```
The evaluation scripts are run by hand and never by the test suite. Each one's docstring says how.
