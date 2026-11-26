from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import torch

from mrsad_ml.recognition.versioning.model_versions import derived_version
from mrsad_ml.recognition.versioning.variant_tags import FLIP_TTA_TAG

if TYPE_CHECKING:
    from torch import Tensor

    from mrsad_ml.recognition.contracts.embedder import Embedder
    from mrsad_ml.recognition.domain.embedder_info import EmbedderInfo


class FlipAveragingEmbedder:
    """Wraps any `Embedder`; implements `contracts.Embedder`."""

    def __init__(self, base: Embedder) -> None:
        self.base = base
        self._info = replace(
            base.info, model_version=derived_version(base.info.model_version, FLIP_TTA_TAG)
        )

    @property
    def info(self) -> EmbedderInfo:
        return self._info

    def embed(self, crops: Tensor) -> Tensor:
        both = self.base.embed(torch.cat([crops, torch.flip(crops, dims=[3])]))
        plain, mirrored = both[: crops.shape[0]], both[crops.shape[0] :]
        return torch.nn.functional.normalize(plain + mirrored, p=2, dim=1)
