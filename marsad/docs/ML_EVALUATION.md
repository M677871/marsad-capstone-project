# Face recognition — aligned LFW evaluation

**Measured:** 2026-09-18, Phase 5. **Script:** [`ML/evaluation/evaluate_lfw_aligned.py`](../ML/evaluation/evaluate_lfw_aligned.py).
**Raw numbers:** [`ml_evaluation_results.json`](ml_evaluation_results.json), including every pair's
similarity, so any other operating point can be recalculated without re-running inference.

---

## Decision: Mrsad runs on stock VGGFace2 (D-ML-7, decided 2026-09-18)

> **The stock VGGFace2 model outperforms the team's fine-tuned checkpoint on every measure.**
> The gap is largest exactly where it matters most for attendance: at a strict false-accept
> rate, the fine-tuned model recognises **53%** of genuine pairs while stock recognises **93%**.
>
> Plan §10 and spec §4.8 both say to keep the better-performing checkpoint, and that choice is
> the team's. **The team took it: `FACE_CHECKPOINT_SOURCE=vggface2`,** with
> `MATCH_ACCEPT=0.47` and `MATCH_REVIEW=0.39` — stock's own operating points, not the
> fine-tuned ones.
>
> **Any checkpoint change invalidates every stored embedding.** Embeddings are never compared
> across model versions, so students enrolled under the old checkpoint stop being recognised
> (they are not *mis*-recognised — see below). They must be enrolled again. This is enforced
> rather than remembered: the API logs a warning at startup naming how many students are
> affected, `GET /api/students` returns `stale_students`, and the enrollment page shows a
> banner. The dev database had no enrollments at the time of the switch, so nothing was lost.

---

## Why this evaluation exists

The training notebook recorded **87.90% ± 1.67% accuracy, EER 12.32% at cosine 0.218**. That
measurement **did no face detection and no alignment**: it resized each 250×250 LFW image
straight to 160×160, so a large part of every input was hair, shoulders and background.

Every threshold in the platform is a statement about what a similarity score means, so a
number measured on differently-prepared inputs cannot be used to set one. This evaluation
re-measures both models through **exactly the pipeline the platform runs at request time** —
the same `mrsad_ml` code, the same MTCNN alignment, the same `(x/255 − 0.5) / 0.5`
normalisation — so the thresholds it produces are about the images Mrsad will actually see.

## Method

| | |
|---|---|
| Protocol | Standard LFW 10-fold, 6 000 pairs (3 000 matched, 3 000 mismatched) |
| Source | `lfw-funneled` via scikit-learn's fetcher — no credentials, no Kaggle |
| Alignment | MTCNN (facenet-pytorch), 160×160 crops, `post_process=False`, margin 20 |
| Normalisation | `(x/255 − 0.5) / 0.5`, identical to training |
| Accuracy | Per fold, the threshold is chosen on the **other nine folds** and scored on the held-out one |
| Detection | Ran **once**; both models embedded the same crops, so the comparison is like-for-like |
| Fallback | 3 images in 12 000 (**0.025%**) had no detection and used a centre crop. Counted, not dropped: dropping pairs would quietly change the protocol |
| Hardware | CPU only (4 torch threads), ≈ 7.2 images/s end to end including detection; the full run takes ~28 minutes, almost all of it MTCNN |

## Results

| | Fine-tuned (ArcFace) | Stock VGGFace2 | Better |
|---|---|---|---|
| **10-fold accuracy** | **92.18% ± 0.86%** | **96.93% ± 0.62%** | stock, +4.75 pts |
| Equal error rate | 8.50% | 4.87% | stock, nearly half |
| EER threshold | 0.265 | 0.285 | — |
| **TAR @ FAR = 1%** | 76.67% (at 0.426) | 94.47% (at 0.389) | stock, +17.8 pts |
| **TAR @ FAR = 0.1%** | **53.27%** (at 0.548) | **93.37%** (at 0.470) | stock, +40.1 pts |
| Mean similarity, same person | 0.535 | 0.736 | stock |
| Mean similarity, different people | 0.063 | 0.024 | stock |
| Checkpoint SHA-256 | `912737ac…0943ef` | `281cebca…25d99b` | — |

**Reading this.** Accuracy at the best-case threshold flatters both models, because a classroom
does not get to pick a threshold per room. The row that describes Mrsad's real operating point
is **TAR @ FAR = 0.1%** — how many students are recognised when the system is tuned to almost
never mistake one person for another. There the fine-tuned checkpoint recognises about **half**
of genuine faces, and stock recognises **nine in ten**. The separation statistics say the same
thing: stock pushes genuine pairs higher (0.736 vs 0.535) *and* impostor pairs lower (0.024 vs
0.063), so its two distributions overlap far less.

**Alignment did help the fine-tuned model** — 87.90% → 92.18%, and EER 12.32% → 8.50% — which
confirms the notebook's evaluation was understating it. It is simply not enough to close the gap.

**Why the fine-tune likely lost ground.** It was trained on 250 CASIA-WebFace identities, a
closed set roughly 35× smaller than the 8 631 VGGFace2 identities behind the stock weights.
ArcFace with a small identity count tends to specialise on those faces; LFW measures the
opposite ability — telling apart people the model has never seen — which is exactly what a
classroom needs. This is the risk recorded as R1 in the Phase 0 investigation, now measured.

### MTCNN margin scan (fold 1, 600 pairs)

| Margin | Fine-tuned acc. | Fine-tuned EER | Stock acc. | Stock EER |
|---|---|---|---|---|
| 0 | 93.50% | 8.00% | 97.33% | 4.67% |
| 14 | 94.00% | 6.67% | 97.50% | 4.67% |
| 20 | 93.00% | 8.00% | 97.50% | 4.67% |
| 32 | 94.83% | 6.00% | 97.50% | 4.00% |

600 pairs cannot separate differences of half a point, and for the stock model margins 14–32
are indistinguishable. **`MTCNN_MARGIN` stays at 20**, the value the full 6 000-pair run was
measured at, so the thresholds below describe the configuration that was actually measured.
Revisiting the margin means re-running the full evaluation, not reading this table.

## Calibrated settings

Thresholds are **cosine similarity** between unit vectors, so they range from −1 to 1. They
are configuration (`backend/.env`), never constants in code, and they only make sense next to
the model they were measured on — swapping the checkpoint without swapping these would silently
change who gets marked present.

| Setting | Stock VGGFace2 **(in use)** | Fine-tuned | Where it comes from |
|---|---|---|---|
| `MATCH_ACCEPT` | `0.47` | `0.55` | **The measured FAR = 0.1% threshold** (0.470 / 0.548). Above this a student is marked present with no human involved, so it is set for very few false accepts rather than for best accuracy |
| `MATCH_REVIEW` | `0.39` | `0.43` | **The measured FAR = 1% threshold** (0.389 / 0.426). Between the two a match becomes a **suggestion** an instructor confirms — never an automatic mark. Below it, the false-accept rate is too high even to be worth showing |
| `MATCH_MARGIN` | `0.05` | `0.05` | The top match must beat the runner-up by this much. A score that is high for two students is not evidence for either; a roster contains siblings and lookalikes. Not derived from LFW, whose pairs have no runner-up |
| `ENROLL_CONSISTENCY` | `0.60` | `0.55` | Every pair of enrollment photos must agree by at least this. **Measured on stock** with real photographs of two people taken years apart: **0.798 and 0.801**, against ≈ 0.03–0.05 for a different person. 0.60 sits well clear of both. The asymmetry is deliberate: too strict costs a retake, too loose attaches the wrong face to a student for a semester |
| `CONFIRM_K` | `3` | `3` | Phase 6: a student is marked present only after three confirmations, so one bad frame cannot mark anyone |
| `CONFIRM_WINDOW_SECONDS` | `10` | `10` | Three confirmations must land inside ten seconds. At ~5 fps that is a wide window; it is deliberately loose because a student may be turned away for part of it |

**Why stock's thresholds are *lower* despite it being the better model.** Its impostor scores
cluster much tighter (mean 0.024 against 0.063), so the false-accept rate reaches 0.1% at a
lower cut-off — while its genuine scores sit higher (0.736 against 0.535). Both distributions
move in the helpful direction at once, which is the whole reason its TAR is 93% rather than 53%.
It also means the thresholds are **not transferable**: applying the fine-tuned numbers to stock,
or the reverse, would silently change who gets marked present.

### Checked against the live end-to-end run

Both models were run through the real API, the real pool and real photographs. The stock model's
advantage on LFW shows up just as clearly on this handful of real captures:

| | Stock **(in use)** | Fine-tuned |
|---|---|---|
| Unseen photo of an enrolled person | **0.922** | 0.799 |
| …its runner-up (a different student) | **0.051** | 0.111 |
| Enrollment batch agreement, two people | **0.798 / 0.801** | 0.611 / 0.618 |
| A photo of the other enrolled person | 0.828, correctly attributed to *that* student | 0.815, likewise |

A student left on the old checkpoint was checked too: the result was **`reject`** with the only
candidate at **−0.063**. A checkpoint change produces *no* match, never a confident wrong one —
which is the property that makes re-enrollment a chore rather than a hazard.

`CONFIRM_K`, `CONFIRM_WINDOW_SECONDS` and `MATCH_MARGIN` are **not** derived from LFW — it is
still photography, and no still-image benchmark can say how many video frames to require or how
close a runner-up may sit. They are starting values, to be re-measured against the fake-camera
footage in Phase 6 where there is something real to measure.

### What LFW does and does not tell us

LFW is celebrity press photography: adults, front-lit, facing a camera, one face per frame.
A classroom differs in every one of those respects — angle, distance, motion blur, partial
occlusion, several faces per frame, and the same faces every week. So these thresholds are a
**principled starting point measured on the real pipeline**, not a prediction of classroom
accuracy. Phase 6 measures the real thing on camera footage, and the human-in-the-loop design
is what makes a wrong threshold recoverable: anything below `MATCH_ACCEPT` becomes a
suggestion, and no absence exists until an instructor clicks Finalize.

## Reproducing this

```bash
cd marsad/ML
python evaluation/evaluate_lfw_aligned.py --threads 4 --out ../docs/ml_evaluation_results.json
python evaluation/evaluate_lfw_aligned.py --margin-scan --limit 600   # the margin table
```

First run downloads LFW (~233 MB) and the stock VGGFace2 weights (~107 MB). The full run takes
about 30 minutes on CPU; the cost is almost entirely MTCNN detection.
