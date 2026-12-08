from fastapi import APIRouter

from app.api.v1.routes.admin_analytics import router as admin_analytics_router
from app.api.v1.routes.owner_analytics import router as owner_analytics_router

router = APIRouter(prefix="/api/v1")
router.include_router(owner_analytics_router)
router.include_router(admin_analytics_router)
