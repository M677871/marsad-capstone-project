from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

CheckpointSource = Literal["finetuned", "vggface2"]


@dataclass(frozen=True)
class EmbedderConfig:
    """Which face model runs (D-ML-7: stock VGGFace2) and how many CPU threads it gets."""

    source: CheckpointSource = "vggface2"
    checkpoint_path: str | None = None
    torch_threads: int | None = None
