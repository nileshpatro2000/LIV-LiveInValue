from datetime import date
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
    DateFilteredListResponse,
    ComplaintCategory,
    ComplaintStatus,
    DateRange,
    OwnerComplaintItem,
    OwnerOverview,
    Pagination,
    PropertyHealth,
    SingleResponse,
)
from app.security.auth import Principal
from app.security.dependencies import require_owner

router = APIRouter(prefix="/owner/analytics", tags=["owner analytics"])


async def _period(
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
) -> DateRange:
    return resolve_period(from_date, to_date)


@router.get("/overview", response_model=SingleResponse[OwnerOverview])
async def owner_overview(
    request: Request,
    period: DateRange = Depends(_period),
    principal: Principal = Depends(require_owner),
    session: AsyncSession = Depends(get_session),
    service=Depends(get_analytics_service),
):
    data = await service.owner_overview(session, principal.user_id, period)
    return single_response(request, data)


@router.get(
    "/properties/{property_id}/health",
    response_model=SingleResponse[PropertyHealth],
)
async def owner_property_health(
    property_id: UUID,
    request: Request,
    period: DateRange = Depends(_period),
    principal: Principal = Depends(require_owner),
    session: AsyncSession = Depends(get_session),
    service=Depends(get_analytics_service),
):
    data = await service.owner_property_health(
        session,
        principal.user_id,
        property_id,
        period,
    )
    return single_response(request, data)


@router.get(
    "/complaints",
    response_model=DateFilteredListResponse[OwnerComplaintItem],
)
async def owner_complaints(
    request: Request,
    property_id: UUID | None = Query(default=None),
    status: ComplaintStatus | None = Query(default=None),
    category: ComplaintCategory | None = Query(default=None),
    period: DateRange = Depends(_period),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_owner),
    session: AsyncSession = Depends(get_session),
    service=Depends(get_analytics_service),
):
    pagination = Pagination(page=page, page_size=page_size)
    items, total = await service.owner_complaints(
        session,
        owner_id=principal.user_id,
        property_id=property_id,
        status=status.value if status else None,
        category=category.value if category else None,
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
