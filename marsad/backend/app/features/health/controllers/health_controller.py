from fastapi import Request
from fastapi.responses import JSONResponse

from app.features.health.services import health_service
from app.features.inference import get_inference_pool
from app.features.notifications import get_channels
from app.features.sis import SIS
from app.shared.dependencies import DBSession


async def health(session: DBSession, sis_client: SIS, request: Request) -> JSONResponse:
    body, status_code = await health_service.check(
        session, sis_client, get_inference_pool(request), get_channels(request)
    )
    return JSONResponse(status_code=status_code, content=body.model_dump())
