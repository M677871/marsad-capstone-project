from typing import Literal

from app.features.inference import PoolStatus
from app.shared.dto import APIModel


class HealthChecks(APIModel):
    database: Literal["ok", "error"]
    sis: Literal["ok", "unreachable"]
    face_recognition: PoolStatus
    email: Literal["configured", "not_configured"]
    whatsapp: Literal["configured", "not_configured"]


class HealthResponse(APIModel):
    status: Literal["ok", "degraded", "error"]
    checks: HealthChecks
