import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_session
from app.api.v1.routes.common import single_response
from app.core.errors import AppError
from app.models.booking import BookingStatus
from app.repositories.booking_repository import BookingRepository
from fastapi import Request

router = APIRouter()


@router.get("/internal/bookings/{booking_id}/eligibility")
async def booking_eligibility(
    booking_id: uuid.UUID,
    request: Request,
    tenant_id: uuid.UUID = Query(),
    session: AsyncSession = Depends(get_session),
):
    booking = await BookingRepository(session).get(booking_id)
    if booking is None:
        raise AppError("NOT_FOUND", "Booking was not found.", 404)
    if booking.tenant_id != tenant_id:
        raise AppError("FORBIDDEN", "Booking does not belong to this tenant.", 403)
    eligible = booking.status == BookingStatus.ACTIVE
    result = {
        "booking_id": booking.id,
        "tenant_id": booking.tenant_id,
        "owner_id": booking.owner_id,
        "property_id": booking.property_id,
        "room_id": booking.room_id,
        "status": booking.status,
        "eligible": eligible,
    }
    return single_response(request, result)
