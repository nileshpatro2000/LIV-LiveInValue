import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_session, require_roles
from app.api.v1.routes.common import list_response, single_response
from app.models.booking import BookingStatus
from app.schemas.booking import (
    BookingCancel,
    BookingComplete,
    BookingCreate,
    BookingDateOverride,
    BookingDecision,
    BookingReject,
)
from app.security.auth import Principal

router = APIRouter()


@router.post("/bookings", status_code=201)
async def create_booking(
    payload: BookingCreate,
    request: Request,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=120),
    principal: Principal = Depends(require_roles("TENANT")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.create_booking(
        session, principal, payload, request.state.request_id, idempotency_key
    )
    return single_response(request, result)


@router.get("/bookings")
async def list_bookings(
    request: Request,
    status: BookingStatus | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_roles("TENANT", "OWNER", "ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.list_bookings(
        session, principal, status=status, page=page, page_size=page_size
    )
    return list_response(request, result)


@router.get("/bookings/{booking_id}")
async def get_booking(
    booking_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_roles("TENANT", "OWNER", "ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.get_booking(session, booking_id, principal)
    return single_response(request, result)


@router.post("/bookings/{booking_id}/approve")
async def approve_booking(
    booking_id: uuid.UUID,
    payload: BookingDecision,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.approve(
        session, booking_id, principal, payload.owner_response_note, request.state.request_id
    )
    return single_response(request, result)


@router.post("/bookings/{booking_id}/reject")
async def reject_booking(
    booking_id: uuid.UUID,
    payload: BookingReject,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.reject(
        session, booking_id, principal, payload.reason
    )
    return single_response(request, result)


@router.post("/bookings/{booking_id}/payment-order")
async def create_payment_order(
    booking_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_roles("TENANT")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.create_payment_order(
        session, booking_id, principal
    )
    return single_response(request, result)


@router.post("/bookings/{booking_id}/move-in")
async def move_in(
    booking_id: uuid.UUID,
    payload: BookingDateOverride,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER", "ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.move_in(
        session, booking_id, principal, payload.moved_in_at, request.state.request_id
    )
    return single_response(request, result)


@router.post("/bookings/{booking_id}/complete")
async def complete_booking(
    booking_id: uuid.UUID,
    payload: BookingComplete,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER", "ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.complete(
        session, booking_id, principal, payload.completed_at, request.state.request_id
    )
    return single_response(request, result)


@router.post("/bookings/{booking_id}/cancel")
async def cancel_booking(
    booking_id: uuid.UUID,
    payload: BookingCancel,
    request: Request,
    principal: Principal = Depends(require_roles("TENANT", "OWNER", "ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.cancel(
        session, booking_id, principal, payload.reason, request.state.request_id
    )
    return single_response(request, result)


@router.get("/owner/bookings")
async def owner_bookings(
    request: Request,
    status: BookingStatus | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.list_bookings(
        session, principal, status=status, page=page, page_size=page_size, owner_queue=True
    )
    return list_response(request, result)


@router.get("/admin/bookings")
async def admin_bookings(
    request: Request,
    status: BookingStatus | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_roles("ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.booking_service.list_bookings(
        session, principal, status=status, page=page, page_size=page_size, admin_only=True
    )
    return list_response(request, result)
