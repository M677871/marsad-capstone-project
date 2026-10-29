"""Platform Admin: the local admin login and university (tenant) onboarding.

Never exposes university data; an admin token is accepted by no university route."""

from app.features.admin.routes import router

__all__ = ["router"]
