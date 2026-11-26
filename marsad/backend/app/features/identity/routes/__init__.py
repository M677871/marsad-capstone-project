from fastapi import APIRouter

from app.features.identity.routes.identity_routes import router as identity_router
from app.features.identity.routes.login_routes import router as login_router

router = APIRouter()
router.include_router(identity_router)
router.include_router(login_router)

__all__ = ["router"]
