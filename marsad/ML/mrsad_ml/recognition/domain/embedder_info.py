from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from mrsad_ml.recognition.config.model_facts import EMBEDDING_DIMENSIONS

if TYPE_CHECKING:
    from mrsad_ml.recognition.config.embedder_config import CheckpointSource


@dataclass(frozen=True)
class EmbedderInfo:
    """What produced an embedding — recorded on every row so versions are never mixed."""

    source: CheckpointSource
    model_version: str
    dimensions: int = EMBEDDING_DIMENSIONS
    dropped_keys: int = 0
