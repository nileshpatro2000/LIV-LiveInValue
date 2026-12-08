from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_session
from app.api.v1.routes.common import (
    get_analytics_service,
    list_response,
    resolve_period,
    single_response,
)
from app.schemas.analytics import (
    AdminComplaintGroup,
    AdminOverview,
    AdminPropertyItem,
    BookingCohort,
    DateFilteredListResponse,
    ListResponse,
    DateRange,
    Pagination,
    SingleResponse,
)
from app.security.auth import Principal
from app.security.dependencies import require_admin

router = APIRouter(prefix="/admin/analytics", tags=["admin analytics"])


async def _period(
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
) -> DateRange:
    return resolve_period(from_date, to_date)


@router.get("/overview", response_model=SingleResponse[AdminOverview])
async def admin_overview(
    request: Request,
    period: DateRange = Depends(_period),
    principal: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
    service=Depends(get_analytics_service),
):
    data = await service.admin_overview(session, period)
    return single_response(request, data)


@router.get("/properties", response_model=ListResponse[AdminPropertyItem])
async def admin_properties(
    request: Request,
    city: str | None = Query(default=None, min_length=1, max_length=100),
    owner_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
    service=Depends(get_analytics_service),
):
    pagination = Pagination(page=page, page_size=page_size)
    items, total = await service.admin_properties(
        session,
        city=city.strip() if city else None,
        owner_id=owner_id,
        pagination=pagination,
    )
    return list_response(
        request,
        items,
        page=pagination.page,
        page_size=pagination.page_size,
        total=total,
    )


@router.get(
    "/complaints",
    response_model=DateFilteredListResponse[AdminComplaintGroup],
)
async def admin_complaints(
    request: Request,
    group_by: Literal["category", "priority", "status"] = Query(default="category"),
    period: DateRange = Depends(_period),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
    service=Depends(get_analytics_service),
):
    pagination = Pagination(page=page, page_size=page_size)
    items, total = await service.admin_complaints(
        session,
        group_by=group_by,
        period=period,
        pagination=pagination,
    )
    return list_response(
        request,
        items,
        page=pagination.page,
        page_size=pagination.page_size,
        total=total,
        period=period,
    )


@router.get("/bookings", response_model=DateFilteredListResponse[BookingCohort])
async def admin_bookings(
    request: Request,
    period: DateRange = Depends(_period),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
    service=Depends(get_analytics_service),
):
    pagination = Pagination(page=page, page_size=page_size)
    items, total = await service.admin_bookings(
        session,
        period=period,
        pagination=pagination,
    )
    return list_response(
        request,
        items,
        page=pagination.page,
        page_size=pagination.page_size,
        total=total,
        period=period,
    )
