from fastapi import APIRouter

from app.features.absence_automation import routes as automation
from app.features.admin import routes as admin
from app.features.attendance import routes as attendance
from app.features.enrollment import routes as enrollment
from app.features.health import routes as health
from app.features.identity import routes as identity
from app.features.notifications import routes as notifications
from app.features.proctoring import routes as exams
from app.features.proctoring.clips import routes as clips
from app.features.reporting import routes as reports
from app.features.scheduling import routes as scheduling
from app.features.sync import routes as sync

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(identity.router)
api_router.include_router(scheduling.router)
api_router.include_router(enrollment.router)
api_router.include_router(attendance.router)
api_router.include_router(automation.router)
api_router.include_router(notifications.router)
api_router.include_router(exams.router)
api_router.include_router(clips.router)
api_router.include_router(reports.router)
api_router.include_router(sync.router)
api_router.include_router(admin.router)
