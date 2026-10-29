"""The health check's one database access."""

from app.features.health.repositories import database_probe

__all__ = ["database_probe"]
