from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from torch import Tensor

    from mrsad_ml.recognition.domain.embedder_info import EmbedderInfo


class Embedder(Protocol):
    """Aligned crops (N, 3, 160, 160), values 0-255, to (N, 512) unit vectors."""

    @property
    def info(self) -> EmbedderInfo: ...

    def embed(self, crops: Tensor) -> Tensor: ...
