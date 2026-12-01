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
router.add_api_route(
    "/notifications/{notification_id}/retry",
    notification_controller.retry_notification,
    methods=["POST"],
    response_model=NotificationResponse,
)
