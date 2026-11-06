"""Route table: each path mapped to its handler in identity_controller."""

from fastapi import APIRouter

from app.features.identity.controllers import identity_controller
from app.features.identity.dto import (
    BrandingResponse,
    MeResponse,
    SectionResponse,
)

router = APIRouter(tags=["identity"])

router.add_api_route("/me", identity_controller.get_me, methods=["GET"], response_model=MeResponse)
router.add_api_route(
    "/branding", identity_controller.get_branding, methods=["GET"], response_model=BrandingResponse
)
router.add_api_route(
    "/sections",
    identity_controller.list_sections,
    methods=["GET"],
    response_model=list[SectionResponse],
)
