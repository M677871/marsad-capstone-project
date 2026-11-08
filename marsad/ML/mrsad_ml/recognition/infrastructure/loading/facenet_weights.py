"""Building the face network from its weights, and naming it (`EmbedderInfo`).

Two sources (`EmbedderConfig.source`):

* **finetuned** — the team's ArcFace fine-tune (`checkpoint_reader.py` reads it). **The load is
  strict (D-ML-1):** only the `logits.*` keys are dropped, because the backbone is built with no
  classifier; every other key must match exactly. The training notebook used `strict=False`, which
  would silently accept a checkpoint for a different architecture and give embeddings that look
  fine and mean nothing.
* **vggface2** — facenet-pytorch's stock pretrained weights, the model in use (D-ML-7).

Either way `model_version` is the SHA-256 of the file the weights came from. Running the network
is `infrastructure/inference/facenet_embedder.py`.
"""

from __future__ import annotations

from pathlib import Path

import torch
from facenet_pytorch import InceptionResnetV1

from mrsad_ml.core.errors.ml_errors import ModelUnavailableError
from mrsad_ml.recognition.domain.embedder_info import EmbedderInfo
from mrsad_ml.recognition.infrastructure.loading.checkpoint_reader import (
    strip_classifier,
    unwrap_state_dict,
)
from mrsad_ml.recognition.infrastructure.loading.vggface2_cache import vggface2_cache_path
from mrsad_ml.recognition.infrastructure.loading.weights_fingerprint import file_sha256


def load_finetuned(
    path: Path, *, torch_threads: int | None = None
) -> tuple[InceptionResnetV1, EmbedderInfo]:
    """The team's fine-tuned checkpoint, strictly loaded. Any key mismatch is fatal."""
    if torch_threads:
        torch.set_num_threads(torch_threads)
    if not path.is_file():
        raise ModelUnavailableError(
            f"face recognition checkpoint not found at {path} "
            "(set FACE_CHECKPOINT_PATH; the file is gitignored and is not in a fresh clone)"
        )

    loaded = torch.load(path, map_location="cpu", weights_only=True)
    state, dropped = strip_classifier(unwrap_state_dict(loaded, path))

    model = InceptionResnetV1(pretrained=None, classify=False)
    try:
        model.load_state_dict(state, strict=True)
    except RuntimeError as exc:  # missing or unexpected keys, or a shape mismatch
        raise ModelUnavailableError(f"{path.name} does not match InceptionResnetV1: {exc}") from exc

    return prepare(model), EmbedderInfo("finetuned", file_sha256(path), dropped_keys=dropped)


def load_stock_vggface2(
    *, torch_threads: int | None = None
) -> tuple[InceptionResnetV1, EmbedderInfo]:
    """facenet-pytorch's pretrained VGGFace2 weights.

    Chosen over the fine-tuned checkpoint in Phase 5 (D-ML-7) after the aligned LFW
    evaluation; see docs/ML_EVALUATION.md. The weights are downloaded once into torch's hub
    cache and read from there afterwards.
    """
    if torch_threads:
        torch.set_num_threads(torch_threads)
    try:
        model = InceptionResnetV1(pretrained="vggface2", classify=False)
    except Exception as exc:  # download failure, corrupt cache
        raise ModelUnavailableError(f"could not load stock VGGFace2 weights: {exc}") from exc

    cached = vggface2_cache_path()
    if cached is None:
        # The weights loaded, but we cannot hash the file they came from. Refusing here is
        # deliberate: `model_version` is the only thing stopping embeddings from two
        # different models being compared, and a placeholder version would quietly break
        # that guarantee on whichever machine hit this path.
        raise ModelUnavailableError(
            "VGGFace2 weights loaded but their cache file could not be found, so no "
            f"model_version can be derived (looked in {torch.hub.get_dir()}/checkpoints)"
        )
    return prepare(model), EmbedderInfo("vggface2", file_sha256(cached))


def prepare(model: InceptionResnetV1) -> InceptionResnetV1:
    """Inference mode for good: evaluation layers, and no gradients anywhere."""
    model.eval()
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    return model
