from fastapi import APIRouter

from app.api.v1.routes import bookings, internal, payments

router = APIRouter()
public_router = APIRouter(prefix="/api/v1")
public_router.include_router(bookings.router)
public_router.include_router(payments.router)
router.include_router(public_router)
router.include_router(internal.router)
