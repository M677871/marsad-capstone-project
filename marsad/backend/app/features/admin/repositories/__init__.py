"""Every database access of the Platform Admin feature."""

from app.features.admin.repositories import platform_admin_repository, university_repository

__all__ = ["platform_admin_repository", "university_repository"]
