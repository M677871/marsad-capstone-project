"""The 512-d face embedder (spec §4.8, plan §10): aligned crops in, L2-normalised vectors out.

The network comes from `infrastructure/loading/facenet_weights.py` (the fine-tuned checkpoint or
the stock VGGFace2 weights, strictly loaded) and its input is normalised by
`preprocessing/pixel_normalisation.py` exactly as it was trained. This module only runs it.
"""

from __future__ import annotations

from pathlib import Path

import torch
from facenet_pytorch import InceptionResnetV1
from torch import Tensor

from mrsad_ml.recognition.config.model_facts import IMAGE_SIZE
from mrsad_ml.recognition.domain.embedder_info import EmbedderInfo
from mrsad_ml.recognition.infrastructure.loading.facenet_weights import (
    load_finetuned,
    load_stock_vggface2,
)
from mrsad_ml.recognition.preprocessing.pixel_normalisation import normalise


class FaceEmbedder:
    """Turns aligned 160x160 face crops into L2-normalised 512-d vectors.

    Implements `contracts.Embedder`.

    Not thread-safe by contract: each inference worker process owns one instance.
    """

    def __init__(self, model: InceptionResnetV1, info: EmbedderInfo) -> None:
        self._model = model
        self.info = info

    @classmethod
    def from_checkpoint(cls, path: Path, *, torch_threads: int | None = None) -> FaceEmbedder:
        """Load the team's fine-tuned checkpoint. Any key mismatch is fatal."""
        return cls(*load_finetuned(path, torch_threads=torch_threads))

    @classmethod
    def stock_vggface2(cls, *, torch_threads: int | None = None) -> FaceEmbedder:
        """facenet-pytorch's pretrained VGGFace2 weights (D-ML-7, docs/ML_EVALUATION.md)."""
        return cls(*load_stock_vggface2(torch_threads=torch_threads))

    @torch.inference_mode()
    def embed(self, crops: Tensor) -> Tensor:
        """`crops`: (N, 3, 160, 160) float tensor with values in **0-255**.

        Returns (N, 512), each row L2-normalised, so a dot product is a cosine similarity.
        """
        if crops.ndim != 4 or crops.shape[1:] != (3, IMAGE_SIZE, IMAGE_SIZE):
            raise ValueError(
                f"expected (N, 3, {IMAGE_SIZE}, {IMAGE_SIZE}), got {tuple(crops.shape)}"
            )
        embeddings = self._model(normalise(crops))
        return torch.nn.functional.normalize(embeddings, p=2, dim=1)
