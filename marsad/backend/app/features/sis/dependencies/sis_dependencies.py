from typing import Annotated

from fastapi import Depends, Request

from app.features.sis.repositories.sis_client import SISClient


def get_sis_client(request: Request) -> SISClient:
    client: SISClient = request.app.state.sis_client
    return client


SIS = Annotated[SISClient, Depends(get_sis_client)]
