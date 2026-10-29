"""Notifications: the read-only log of every notice and each channel's status (spec §4.6).

Sending is core/notifications; this feature only shows what happened."""

from app.features.notifications.routes import router

__all__ = ["router"]
