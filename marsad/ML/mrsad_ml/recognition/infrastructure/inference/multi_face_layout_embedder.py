"""An `Embedder` that hands a batch of several faces to the network in the channels-last layout.

PyTorch's CPU convolutions (oneDNN) run faster on channels-last tensors; the arithmetic is the same,
in a different order, so the vectors differ by float rounding only. Pixel normalisation is
element-wise and keeps the layout it is given, so converting the crops is enough.

Only batches of `MULTI_FACE_BATCH` faces or more are converted: a live frame with several people.
A single face, which is all an enrollment photo or a verification capture can be, goes through
untouched, so a stored vector is bit-for-bit what it was and `model_version` does not change.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch

from mrsad_ml.recognition.config.batch_layout_config import MULTI_FACE_BATCH

if TYPE_CHECKING:
    from torch import Tensor

    from mrsad_ml.recognition.contracts.embedder import Embedder
    from mrsad_ml.recognition.domain.embedder_info import EmbedderInfo


class MultiFaceLayoutEmbedder:
    """Wraps any `Embedder`; implements `contracts.Embedder` with the same `info`."""

    def __init__(self, base: Embedder) -> None:
        self.base = base

    @property
    def info(self) -> EmbedderInfo:
        return self.base.info

    def embed(self, crops: Tensor) -> Tensor:
        if crops.ndim == 4 and crops.shape[0] >= MULTI_FACE_BATCH:
            crops = crops.contiguous(memory_format=torch.channels_last)
        return self.base.embed(crops)
