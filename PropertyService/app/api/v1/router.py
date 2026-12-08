from fastapi import APIRouter

from app.api.v1.routes import (
    amenities,
    inventory_internal,
    media,
    properties,
    rooms,
    saved,
)

router = APIRouter()
public_router = APIRouter(prefix="/api/v1")
public_router.include_router(properties.router)
public_router.include_router(rooms.router)
public_router.include_router(amenities.router)
public_router.include_router(saved.router)
public_router.include_router(media.router)
router.include_router(public_router)
router.include_router(inventory_internal.router)
