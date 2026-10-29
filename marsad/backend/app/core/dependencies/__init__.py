"""FastAPI dependencies: app-scoped services and the two separate authentication guards."""

from app.core.dependencies.guards import (
    DirectorUser,
    PlatformAdminUser,
    TeachingUser,
    UniversityUser,
    require_platform_admin,
    require_roles,
    require_university_user,
)
from app.core.dependencies.providers import (
    SIS,
    AppSettings,
    DBSession,
    Now,
    Sync,
    get_app_settings,
    get_channels,
    get_event_hub,
    get_inference_pool,
    get_now,
    get_sessionmaker,
    get_sis_client,
    get_sync_service,
)

__all__ = [
    "SIS",
    "AppSettings",
    "DBSession",
    "DirectorUser",
    "Now",
    "PlatformAdminUser",
    "Sync",
    "TeachingUser",
    "UniversityUser",
    "get_app_settings",
    "get_channels",
    "get_event_hub",
    "get_inference_pool",
    "get_now",
    "get_sessionmaker",
    "get_sis_client",
    "get_sync_service",
    "require_platform_admin",
    "require_roles",
    "require_university_user",
]
