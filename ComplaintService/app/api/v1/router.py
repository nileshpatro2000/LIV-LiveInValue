from fastapi import APIRouter

from app.api.v1.routes.complaints import router as complaints_router
from app.api.v1.routes.reviews import router as reviews_router

router = APIRouter(prefix="/api/v1")
router.include_router(complaints_router)
router.include_router(reviews_router)
