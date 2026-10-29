"""The drop decision prompt (spec §4.6)."""

from enum import StrEnum


class DropPromptStatus(StrEnum):
    PENDING = "pending"
    YES = "yes"
    NO = "no"
    SIS_FAILED = "sis_failed"
