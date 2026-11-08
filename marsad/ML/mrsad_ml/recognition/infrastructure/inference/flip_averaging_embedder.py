"""Horizontal-flip test-time averaging: embed each crop and its mirror image, average, normalise.

A face and its mirror image are the same person, so averaging the two vectors cancels part of
what the model reads from pose and lighting asymmetry. Measured on the evaluation harness before
being offered: see docs/ML_PIPELINE.md, experiment R-TTA.

**It changes every stored vector**, so it is a different pipeline with a different
`model_version`: a SHA-256 of the base model's version and a fixed tag. That is still 64 hex
characters (it fits `face_embeddings.model_version`), and the backend never compares vectors
across versions — students enrolled under the plain model are not matched by the averaged one
until they re-enroll (the startup warning and `stale_students` say how many). Enrollment photos are
never stored (spec §4.3), so there is nothing to re-embed from: switching means re-enrolling.
"""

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
        # One batch holding the crops and their mirror images: one forward pass, not two.
        both = self.base.embed(torch.cat([crops, torch.flip(crops, dims=[3])]))
        plain, mirrored = both[: crops.shape[0]], both[crops.shape[0] :]
        return torch.nn.functional.normalize(plain + mirrored, p=2, dim=1)
