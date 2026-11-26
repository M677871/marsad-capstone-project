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
    """The team's fine-tuned checkpoint, strictly loaded."""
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
    except RuntimeError as exc:
        raise ModelUnavailableError(f"{path.name} does not match InceptionResnetV1: {exc}") from exc

    return prepare(model), EmbedderInfo("finetuned", file_sha256(path), dropped_keys=dropped)


def load_stock_vggface2(
    *, torch_threads: int | None = None
) -> tuple[InceptionResnetV1, EmbedderInfo]:
    """facenet-pytorch's pretrained VGGFace2 weights."""
    if torch_threads:
        torch.set_num_threads(torch_threads)
    try:
        model = InceptionResnetV1(pretrained="vggface2", classify=False)
    except Exception as exc:
        raise ModelUnavailableError(f"could not load stock VGGFace2 weights: {exc}") from exc

    cached = vggface2_cache_path()
    if cached is None:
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
