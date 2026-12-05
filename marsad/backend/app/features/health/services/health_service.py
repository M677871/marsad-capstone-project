from typing import Literal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.health.dto import HealthChecks, HealthResponse
from app.features.health.repositories import database_probe
from app.features.inference import FaceInference
from app.features.notifications import Channels
from app.features.sis import SISClient


async def check(
    session: AsyncSession, sis_client: SISClient, pool: FaceInference, channels: Channels
) -> tuple[HealthResponse, int]:
    """What /api/health reports, and its status code (503 only when the database is down)."""
    try:
        await database_probe.ping(session)
        database_ok = True
    except (SQLAlchemyError, OSError):
        database_ok = False
    sis_ok = await sis_client.check_health()

    def readiness(name: str) -> Literal["configured", "not_configured"]:
        return "configured" if channels.by_name(name).configured else "not_configured"

    overall: Literal["ok", "degraded", "error"]
    if not database_ok:
        overall = "error"
    elif not sis_ok:
        overall = "degraded"
    else:
        overall = "ok"
    body = HealthResponse(
        status=overall,
        checks=HealthChecks(
            database="ok" if database_ok else "error",
            sis="ok" if sis_ok else "unreachable",
            face_recognition=pool.status,
            email=readiness("email"),
            whatsapp=readiness("whatsapp"),
        ),
    )
    return body, 200 if database_ok else 503
