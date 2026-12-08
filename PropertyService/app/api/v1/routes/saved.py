import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_session, require_roles
from app.api.v1.routes.common import list_response, single_response
from app.security.auth import Principal

router = APIRouter()


@router.put("/properties/{property_id}/saved")
async def save_property(
    property_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_roles("TENANT")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.property_service.save_property(
        session, principal, property_id
    )
    return single_response(request, result)


@router.delete("/properties/{property_id}/saved")
async def unsave_property(
    property_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_roles("TENANT")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.property_service.unsave_property(
        session, principal, property_id
    )
    return single_response(request, result)


@router.get("/saved-properties")
async def list_saved_properties(
    request: Request,
    principal: Principal = Depends(require_roles("TENANT")),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.property_service.list_saved_properties(
        session, principal, page, page_size
    )
    return list_response(request, result)
