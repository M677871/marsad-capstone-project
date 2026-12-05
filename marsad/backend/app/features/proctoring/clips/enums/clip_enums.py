from enum import StrEnum


class ClipStatus(StrEnum):
    """An evidence clip's life: recorded and encoded, then kept until its retention runs out."""

    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"
    EXPIRED = "expired"


class ClipScope(StrEnum):
    ZONE = "zone"
    FULL = "full"
