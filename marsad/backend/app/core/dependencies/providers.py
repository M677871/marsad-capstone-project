"""FastAPI dependencies for the app-scoped services: settings, the clock, the SIS client, sync."""

from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.database import Database, get_session
from app.core.inference import InferencePool
from app.core.notifications.channels import Channels
from app.core.realtime.hub import EventHub
from app.core.reference.services.sync import SyncService
from app.core.sis_client import SISClient


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_now(request: Request) -> datetime:
    """The current time, from the application's clock.

    Everything time-dependent reads it through here so tests can freeze it: "what is happening
    now" and "has this session ended" are the two questions this platform is built around, and
    neither can be tested against a real wall clock.
    """
    now: datetime = request.app.state.clock()
    return now


def get_sis_client(request: Request) -> SISClient:
    client: SISClient = request.app.state.sis_client
    return client


def get_sync_service(request: Request) -> SyncService:
    service: SyncService = request.app.state.sync_service
    return service


# The app-scoped objects several features use. Routes call these where they need one (they are
# not Depends() parameters, so no route's signature or dependency tree changes).


def get_channels(request: Request) -> Channels:
    channels: Channels = request.app.state.channels
    return channels


def get_event_hub(request: Request) -> EventHub:
    hub: EventHub = request.app.state.event_hub
    return hub


def get_sessionmaker(request: Request) -> async_sessionmaker[AsyncSession]:
    """For work after the response (notification delivery) that needs its own session."""
    database: Database = request.app.state.db
    return database.sessionmaker


def get_inference_pool(request: Request) -> InferencePool:
    pool: InferencePool = request.app.state.inference_pool
    return pool


DBSession = Annotated[AsyncSession, Depends(get_session)]
Now = Annotated[datetime, Depends(get_now)]
AppSettings = Annotated[Settings, Depends(get_app_settings)]
SIS = Annotated[SISClient, Depends(get_sis_client)]
Sync = Annotated[SyncService, Depends(get_sync_service)]
