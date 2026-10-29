"""What GET /api/health reports: which components work, never configuration or secrets."""

from typing import Literal

from app.core.dto import APIModel
from app.core.inference import PoolStatus


class HealthChecks(APIModel):
    database: Literal["ok", "error"]
    sis: Literal["ok", "unreachable"]
    # "not_started" means the models are not loaded yet; "not_configured" means a fine-tuned
    # checkpoint was asked for with no path (a fresh clone); "unavailable" means loading failed.
    # In every case but "ready" the ML endpoints answer 503 rather than guessing.
    face_recognition: PoolStatus
    # Whether each outbound channel has its credentials. Only that fact — which settings are
    # missing is shown to signed-in instructors and directors on the Notifications page, not here.
    email: Literal["configured", "not_configured"]
    whatsapp: Literal["configured", "not_configured"]


class HealthResponse(APIModel):
    status: Literal["ok", "degraded", "error"]
    checks: HealthChecks
