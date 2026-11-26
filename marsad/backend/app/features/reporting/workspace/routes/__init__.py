from fastapi import APIRouter

from app.features.reporting.workspace.routes import export_routes, view_routes

router = APIRouter()
router.include_router(view_routes.router)
router.include_router(export_routes.router)

__all__ = ["router"]
