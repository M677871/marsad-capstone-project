"""Route table: each path mapped to its handler in websocket_controller."""

from __future__ import annotations

from fastapi import APIRouter

from app.features.realtime.controllers import websocket_controller

router = APIRouter()

router.add_api_websocket_route("/ws/events", websocket_controller.events_socket)
router.add_api_websocket_route("/ws/camera", websocket_controller.camera_socket)
