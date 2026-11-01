"""Route table: each path mapped to its handler in absence_automation_controller."""

from fastapi import APIRouter

from app.features.absence_automation.controllers import absence_automation_controller
from app.features.absence_automation.dto import (
    AutomationConfigResponse,
    DropDecisionResponse,
    DropPromptResponse,
)

router = APIRouter(tags=["automation"])

router.add_api_route(
    "/courses/{course_id}/automation-config",
    absence_automation_controller.get_config,
    methods=["GET"],
    response_model=AutomationConfigResponse,
)
router.add_api_route(
    "/courses/{course_id}/automation-config",
    absence_automation_controller.set_config,
    methods=["PUT"],
    response_model=AutomationConfigResponse,
)
router.add_api_route(
    "/drop-prompts",
    absence_automation_controller.list_prompts,
    methods=["GET"],
    response_model=list[DropPromptResponse],
)
router.add_api_route(
    "/drop-prompts/{prompt_id}/decision",
    absence_automation_controller.decide,
    methods=["POST"],
    response_model=DropDecisionResponse,
)
