"""How a batch of several faces is laid out in memory for the embedder (R-SPEED)."""

from __future__ import annotations

from dataclasses import dataclass

#: The smallest batch handed over channels-last. One face (every enrollment photo and verification
#: capture, which are refused unless they hold exactly one face, and a lecture frame with one
#: student) keeps the default layout, so every stored vector is computed exactly as before.
MULTI_FACE_BATCH = 2


@dataclass(frozen=True)
class BatchLayoutConfig:
    """With `multi_face_channels_last` on, a batch of MULTI_FACE_BATCH faces or more reaches the
    network channels-last, which oneDNN runs faster on a CPU (docs/ML_PIPELINE.md, R-SPEED). The
    vectors differ from the default layout's by float rounding only (below 2e-7 per component;
    no decision differed on the benchmark).

    The platform turns it on: the backend's INFERENCE_MULTI_FACE_CHANNELS_LAST and the worker's
    `WorkerConfig` default to true since 2026-11-02 (a batch of nine faces embeds in 0.73 of the
    time, and no decision changed in 196,353 benchmark queries). This default stays off, so code
    that builds its own `ModelLoader` (the harness, scripts, tests) keeps the default layout;
    `backend/tests/test_ml_improvements_layout.py` pins all three defaults.
    """

    multi_face_channels_last: bool = False
