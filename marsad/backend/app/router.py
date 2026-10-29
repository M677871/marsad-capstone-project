from fastapi import APIRouter

from app.features.absence_automation import router as automation_router
from app.features.admin import router as admin_router
from app.features.attendance import router as attendance_router
from app.features.enrollment import router as enrollment_router
from app.features.health import router as health_router
from app.features.identity import router as identity_router
from app.features.notifications import router as notifications_router
from app.features.proctoring import clips_router
from app.features.proctoring import router as exams_router
from app.features.reporting import router as reports_router
from app.features.scheduling import router as scheduling_router
from app.features.sync import router as sync_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(identity_router)
api_router.include_router(scheduling_router)
api_router.include_router(enrollment_router)
api_router.include_router(attendance_router)
api_router.include_router(automation_router)
api_router.include_router(notifications_router)
api_router.include_router(exams_router)
api_router.include_router(clips_router)
api_router.include_router(reports_router)
api_router.include_router(sync_router)
api_router.include_router(admin_router)
