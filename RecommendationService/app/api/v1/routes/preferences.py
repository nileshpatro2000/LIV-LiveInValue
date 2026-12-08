import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.common import single_response
from app.schemas.preferences import PreferenceWrite
from app.security.auth import Principal
from app.security.dependencies import get_session, require_tenant

logger = logging.getLogger(__name__)
router = APIRouter(tags=["preferences"])


@router.get("/preferences/me")
async def get_preferences(
    request: Request,
    principal: Principal = Depends(require_tenant),
    session: AsyncSession = Depends(get_session),
):
    data = await request.app.state.recommendation_service.get_preferences(session, principal.user_id)
    return single_response(request, data)


@router.put("/preferences/me")
async def put_preferences(
    payload: PreferenceWrite,
    request: Request,
    principal: Principal = Depends(require_tenant),
    session: AsyncSession = Depends(get_session),
):
    data = await request.app.state.recommendation_service.put_preferences(
        session,
        principal.user_id,
        payload,
        request.state.request_id,
    )
    return single_response(request, data)
