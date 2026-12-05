from fastapi import Request

from app.features.notifications.services.channel_service import Channels


def get_channels(request: Request) -> Channels:
    channels: Channels = request.app.state.channels
    return channels
