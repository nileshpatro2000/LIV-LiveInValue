import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.common import list_response, single_response
from app.schemas.complaint import ReviewCreate, ReviewUpdate
from app.security.auth import Principal
from app.security.dependencies import get_session, require_roles
from app.services.complaint_service import review_dict

router = APIRouter()


@router.post("/reviews", status_code=201)
async def create_review(
    payload: ReviewCreate,
    request: Request,
    principal: Principal = Depends(require_roles("TENANT")),
    session: AsyncSession = Depends(get_session),
):
    review = await request.app.state.complaint_service.create_review(
        session, principal, payload, request.state.request_id
    )
    return single_response(request, review_dict(review))


@router.get("/reviews/booking/{booking_id}")
async def get_booking_review(
    booking_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_roles("TENANT")),
    session: AsyncSession = Depends(get_session),
):
    review = await request.app.state.complaint_service.get_review_for_booking(
        session, principal, booking_id
    )
    return single_response(request, review_dict(review) if review else None)


@router.patch("/reviews/{review_id}")
async def update_review(
    review_id: uuid.UUID,
    payload: ReviewUpdate,
    request: Request,
    principal: Principal = Depends(require_roles("TENANT")),
    session: AsyncSession = Depends(get_session),
):
    review = await request.app.state.complaint_service.update_review(session, principal, review_id, payload)
    return single_response(request, review_dict(review))


@router.get("/properties/{property_id}/reviews")
async def list_property_reviews(
    property_id: uuid.UUID,
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.list_property_reviews(
        session,
        property_id,
        page,
        page_size,
    )
    return list_response(request, result)
