"""Request and response models of the Platform Admin feature."""

from app.features.admin.dto.admin_auth_dto import AdminLoginRequest, AdminTokenResponse
from app.features.admin.dto.university_dto import (
    OnboardResponse,
    UniversityCreateRequest,
    UniversityResponse,
    UniversityUpdateRequest,
)

__all__ = [
    "AdminLoginRequest",
    "AdminTokenResponse",
    "OnboardResponse",
    "UniversityCreateRequest",
    "UniversityResponse",
    "UniversityUpdateRequest",
]
