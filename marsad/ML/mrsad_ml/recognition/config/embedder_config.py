"""Which face model runs (D-ML-7: stock VGGFace2), from which checkpoint, on how many threads."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

CheckpointSource = Literal["finetuned", "vggface2"]


@dataclass(frozen=True)
class EmbedderConfig:
    """Which face model runs (D-ML-7: stock VGGFace2) and how many CPU threads it gets."""

    source: CheckpointSource = "vggface2"
    #: Only for `source="finetuned"`: the team's checkpoint file.
    checkpoint_path: str | None = None
    #: None lets torch decide.
    torch_threads: int | None = None
