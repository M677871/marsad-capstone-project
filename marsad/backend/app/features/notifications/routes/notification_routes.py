"""Route table: each path mapped to its handler in notification_controller."""

from fastapi import APIRouter

from app.features.notifications.controllers import notification_controller
from app.features.notifications.dto import ChannelStatusResponse, NotificationResponse

router = APIRouter(tags=["automation"])

router.add_api_route(
    "/notifications",
    notification_controller.list_notifications,
    methods=["GET"],
    response_model=list[NotificationResponse],
)
router.add_api_route(
    "/notifications/channels",
    notification_controller.channel_status,
    methods=["GET"],
    response_model=list[ChannelStatusResponse],
)
