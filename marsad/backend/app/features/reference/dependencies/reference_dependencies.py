from typing import Annotated

from fastapi import Depends, Request

from app.features.reference.services.sync_service import SyncService


def get_sync_service(request: Request) -> SyncService:
    service: SyncService = request.app.state.sync_service
    return service


Sync = Annotated[SyncService, Depends(get_sync_service)]
