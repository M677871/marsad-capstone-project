"""What produced an embedding: the model's source, its `model_version` and the vector size."""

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
    #: SHA-256 of the checkpoint file. Stored in `face_embeddings.model_version` (64 chars).
    model_version: str
    dimensions: int = EMBEDDING_DIMENSIONS
    #: How many `logits.*` keys were dropped; 0 for a checkpoint with no classifier.
    dropped_keys: int = 0
