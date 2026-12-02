"""Generic request dependencies: the session, the clock, the settings, the event hub."""

from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.shared.config import Settings
from app.shared.database import Database, get_session
from app.shared.event_hub import EventHub


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_now(request: Request) -> datetime:
    """The current time, from the application's clock."""
    now: datetime = request.app.state.clock()
    return now


def get_event_hub(request: Request) -> EventHub:
    hub: EventHub = request.app.state.event_hub
    return hub


def get_sessionmaker(request: Request) -> async_sessionmaker[AsyncSession]:
    """For work after the response (notification delivery) that needs its own session."""
    database: Database = request.app.state.db
    return database.sessionmaker


DBSession = Annotated[AsyncSession, Depends(get_session)]


Now = Annotated[datetime, Depends(get_now)]


AppSettings = Annotated[Settings, Depends(get_app_settings)]
