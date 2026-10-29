"""The university's name and logo, live from the SIS: GET /api/branding."""

import uuid

from app.core.dto import APIModel


class BrandingResponse(APIModel):
    university_id: uuid.UUID
    name: str
    logo_url: str | None
