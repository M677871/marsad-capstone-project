"""The 512-d face embedder (spec §4.8, plan §10).

Two checkpoints can be loaded through the same path:

* **finetuned** — `ML/finetuned_facenet_arcface_final.pth`, the team's ArcFace fine-tune. It is
  a bare `InceptionResnetV1` backbone `state_dict` that still carries the VGGFace2 `logits.*`
  classifier keys.
* **vggface2** — facenet-pytorch's stock pretrained weights, the baseline the fine-tune is
  measured against.

**The load is strict (D-ML-1).** Only the `logits.*` keys are dropped, because the backbone we
build has no classifier at all; every other key must match exactly. The training notebook used
`strict=False`, which would silently accept a checkpoint for a different architecture and give
embeddings that look fine and mean nothing.

Preprocessing matches training exactly: 160x160 crops normalised as `(x/255 - 0.5) / 0.5`
(`transforms.Normalize(0.5, 0.5)` over `ToTensor()` in the notebook). facenet-pytorch's own
`fixed_image_standardization` divides by 128 instead of 127.5, so it is deliberately not used.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import torch
from facenet_pytorch import InceptionResnetV1
from torch import Tensor

from mrsad_ml.config import EMBEDDING_DIMENSIONS, IMAGE_SIZE, CheckpointSource
from mrsad_ml.errors import ModelUnavailableError

# Keys the fine-tuned checkpoint carries from its VGGFace2 ancestry. The backbone is built with
# `classify=False`, so it has no `logits` layer to load them into. This is the ONLY prefix that
# may be dropped.
_DROPPABLE_PREFIX = "logits."


# The v2 notebook saves a training checkpoint dict rather than a bare state_dict.
_STATE_DICT_KEYS = ("backbone_state_dict", "state_dict", "model_state_dict")


@dataclass(frozen=True)
class EmbedderInfo:
    """What produced an embedding — recorded on every row so versions are never mixed."""

    source: CheckpointSource
    #: SHA-256 of the checkpoint file. Stored in `face_embeddings.model_version` (64 chars).
    model_version: str
    dimensions: int = EMBEDDING_DIMENSIONS
    #: How many `logits.*` keys were dropped; 0 for a checkpoint with no classifier.
    dropped_keys: int = 0


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _strip_classifier(state: dict[str, Tensor]) -> tuple[dict[str, Tensor], int]:
    kept = {key: value for key, value in state.items() if not key.startswith(_DROPPABLE_PREFIX)}
    return kept, len(state) - len(kept)


def _unwrap(loaded: object, path: Path) -> dict[str, Tensor]:
    """Accept either a bare state_dict or a training checkpoint that contains one."""
    if not isinstance(loaded, dict):
        raise ModelUnavailableError(f"{path.name}: expected a state_dict, got {type(loaded).__name__}")
    for key in _STATE_DICT_KEYS:
        inner = loaded.get(key)
        if isinstance(inner, dict):
            return {str(k): v for k, v in inner.items()}
    if any(not isinstance(value, torch.Tensor) for value in loaded.values()):
        raise ModelUnavailableError(
            f"{path.name}: not a state_dict and contains none of {_STATE_DICT_KEYS}"
        )
    return {str(k): v for k, v in loaded.items()}


class FaceEmbedder:
    """Turns aligned 160x160 face crops into L2-normalised 512-d vectors.

    Implements `protocols.Embedder`.

    Not thread-safe by contract: each inference worker process owns one instance.
    """

    def __init__(self, model: InceptionResnetV1, info: EmbedderInfo) -> None:
        self._model = model
        self.info = info

    @classmethod
    def from_checkpoint(cls, path: Path, *, torch_threads: int | None = None) -> FaceEmbedder:
        """Load the team's fine-tuned checkpoint. Any key mismatch is fatal."""
        if torch_threads:
            torch.set_num_threads(torch_threads)
        if not path.is_file():
            raise ModelUnavailableError(
                f"face recognition checkpoint not found at {path} "
                "(set FACE_CHECKPOINT_PATH; the file is gitignored and is not in a fresh clone)"
            )

        loaded = torch.load(path, map_location="cpu", weights_only=True)
        state, dropped = _strip_classifier(_unwrap(loaded, path))

        model = InceptionResnetV1(pretrained=None, classify=False)
        try:
            model.load_state_dict(state, strict=True)
        except RuntimeError as exc:  # missing or unexpected keys, or a shape mismatch
            raise ModelUnavailableError(f"{path.name} does not match InceptionResnetV1: {exc}") from exc

        return cls(_prepare(model), EmbedderInfo("finetuned", file_sha256(path), dropped_keys=dropped))

    @classmethod
    def stock_vggface2(cls, *, torch_threads: int | None = None) -> FaceEmbedder:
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
        return cls(_prepare(model), EmbedderInfo("vggface2", file_sha256(cached)))

    @torch.inference_mode()
    def embed(self, crops: Tensor) -> Tensor:
        """`crops`: (N, 3, 160, 160) float tensor with values in **0-255**.

        Returns (N, 512), each row L2-normalised, so a dot product is a cosine similarity.
        """
        if crops.ndim != 4 or crops.shape[1:] != (3, IMAGE_SIZE, IMAGE_SIZE):
            raise ValueError(f"expected (N, 3, {IMAGE_SIZE}, {IMAGE_SIZE}), got {tuple(crops.shape)}")
        normalised = (crops / 255.0 - 0.5) / 0.5
        embeddings = self._model(normalised)
        return torch.nn.functional.normalize(embeddings, p=2, dim=1)


def _prepare(model: InceptionResnetV1) -> InceptionResnetV1:
    model.eval()
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    return model


def vggface2_cache_path() -> Path | None:
    """Where facenet-pytorch cached the stock weights, so they get a real `model_version`.

    torch has used both layouts over the years, so both are checked; tests use this too rather
    than guessing a path of their own.
    """
    candidates = [
        Path(torch.hub.get_dir()) / "checkpoints" / "20180402-114759-vggface2.pt",
        Path.home() / ".cache" / "torch" / "checkpoints" / "20180402-114759-vggface2.pt",
    ]
    return next((path for path in candidates if path.is_file()), None)
