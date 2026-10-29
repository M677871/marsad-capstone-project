"""The outcome of a sync with the SIS."""

from enum import StrEnum


class SyncStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"
