import uuid

from app.core.dto import APIModel


class BrandingResponse(APIModel):
    university_id: uuid.UUID
    name: str
    logo_url: str | None
