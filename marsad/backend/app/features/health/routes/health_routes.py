"""Liveness/readiness. Reports only components that exist; exposes no configuration or secrets."""

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.core.dependencies import SIS, DBSession, get_channels, get_inference_pool
from app.features.health.dto import HealthChecks, HealthResponse
from app.features.health.repositories import database_probe

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(session: DBSession, sis_client: SIS, request: Request) -> JSONResponse:
    try:
        await database_probe.ping(session)
        database_ok = True
    except (SQLAlchemyError, OSError):
        database_ok = False
    sis_ok = await sis_client.check_health()
    pool = get_inference_pool(request)
    channels = get_channels(request)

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
