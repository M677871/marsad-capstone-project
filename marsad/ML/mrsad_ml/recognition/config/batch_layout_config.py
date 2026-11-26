from __future__ import annotations

from dataclasses import dataclass

MULTI_FACE_BATCH = 2


@dataclass(frozen=True)
class BatchLayoutConfig:
    multi_face_channels_last: bool = False
