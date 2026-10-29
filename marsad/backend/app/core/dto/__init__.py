"""DTOs shared by several features: the API base model, reference summaries, sync results."""

from app.core.dto.common_dto import (
    APIModel,
    CourseSummary,
    InstructorSummary,
    SemesterSummary,
    SessionCourse,
    SessionSectionResponse,
    UniversitySummary,
)
from app.core.dto.sync_dto import SyncCounts, SyncResultResponse, raise_for_failed_sync

__all__ = [
    "APIModel",
    "CourseSummary",
    "InstructorSummary",
    "SemesterSummary",
    "SessionCourse",
    "SessionSectionResponse",
    "SyncCounts",
    "SyncResultResponse",
    "UniversitySummary",
    "raise_for_failed_sync",
]
