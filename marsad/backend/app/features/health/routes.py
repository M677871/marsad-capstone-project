"""Liveness/readiness. Reports only components that exist; exposes no configuration or secrets."""

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.deps import SIS, DBSession
from app.core.inference import InferencePool, PoolStatus
from app.core.notifications.channels import Channels
from app.core.schemas import APIModel

router = APIRouter(tags=["health"])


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


@router.get("/health", response_model=HealthResponse)
async def health(session: DBSession, sis_client: SIS, request: Request) -> JSONResponse:
    try:
        await session.execute(select(1))
        database_ok = True
    except (SQLAlchemyError, OSError):
        database_ok = False
    sis_ok = await sis_client.check_health()
    pool: InferencePool = request.app.state.inference_pool
    channels: Channels = request.app.state.channels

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
    return JSONResponse(status_code=200 if database_ok else 503, content=body.model_dump())
