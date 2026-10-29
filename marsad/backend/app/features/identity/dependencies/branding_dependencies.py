"""FastAPI dependencies owned by the identity feature."""

from fastapi import Request

from app.features.identity.services import BrandingService


def get_branding_service(request: Request) -> BrandingService:
    service: BrandingService = request.app.state.branding_service
    return service
