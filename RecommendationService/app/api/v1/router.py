from fastapi import APIRouter

from app.api.v1.routes.classification_internal import router as classification_router
from app.api.v1.routes.matching import router as matching_router
from app.api.v1.routes.preferences import router as preferences_router

router = APIRouter()
public_router = APIRouter(prefix="/api/v1")
public_router.include_router(preferences_router)
public_router.include_router(matching_router)
router.include_router(public_router)
router.include_router(classification_router)
