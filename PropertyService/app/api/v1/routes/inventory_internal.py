import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_session
from app.api.v1.routes.common import list_response, single_response
from app.api.v1.routes.query_dependencies import search_filters
from app.schemas.property import (
    ReservationConvert,
    ReservationCreate,
    ReservationRelease,
    SearchFilters,
)

router = APIRouter()


def _idempotency_key(value: str = Header(alias="Idempotency-Key", min_length=1, max_length=120)) -> str:
    return value


@router.get("/internal/rooms/{room_id}/booking-snapshot")
async def booking_snapshot(
    room_id: uuid.UUID,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.inventory_service.booking_snapshot(session, room_id)
    return single_response(request, result)


@router.post("/internal/rooms/{room_id}/reservations")
async def create_reservation(
    room_id: uuid.UUID,
    payload: ReservationCreate,
    request: Request,
    idempotency_key: str = Depends(_idempotency_key),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.inventory_service.create_hold(session, room_id, payload)
    return single_response(request, result.model_dump(mode="json"))


@router.post("/internal/reservations/{booking_id}/confirm")
async def confirm_reservation(
    booking_id: uuid.UUID,
    request: Request,
    idempotency_key: str = Depends(_idempotency_key),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.inventory_service.confirm(session, booking_id)
    return single_response(request, result.model_dump(mode="json"))


@router.post("/internal/reservations/{booking_id}/release")
async def release_reservation(
    booking_id: uuid.UUID,
    payload: ReservationRelease,
    request: Request,
    idempotency_key: str = Depends(_idempotency_key),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.inventory_service.release(
        session,
        booking_id,
        payload.reason,
        uuid.UUID(request.state.request_id),
    )
    return single_response(request, result.model_dump(mode="json"))


@router.post("/internal/reservations/{booking_id}/convert-to-occupancy")
async def convert_reservation(
    booking_id: uuid.UUID,
    payload: ReservationConvert,
    request: Request,
    idempotency_key: str = Depends(_idempotency_key),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.inventory_service.convert_to_occupancy(
        session, booking_id, payload.move_in_date
    )
    return single_response(request, result.model_dump(mode="json"))


@router.post("/internal/reservations/{booking_id}/release-occupancy")
async def release_occupancy(
    booking_id: uuid.UUID,
    payload: ReservationRelease,
    request: Request,
    idempotency_key: str = Depends(_idempotency_key),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.inventory_service.release_occupancy(
        session,
        booking_id,
        payload.reason,
        uuid.UUID(request.state.request_id),
    )
    return single_response(request, result.model_dump(mode="json"))


@router.get("/internal/search-candidates")
async def search_candidates(
    request: Request,
    filters: SearchFilters = Depends(search_filters),
    limit: int = Query(default=100, ge=1, le=1000),
    session: AsyncSession = Depends(get_session),
):
    items = await request.app.state.property_service.internal_search(session, filters, limit)
    return list_response(request, {"items": items, "total": len(items)})
