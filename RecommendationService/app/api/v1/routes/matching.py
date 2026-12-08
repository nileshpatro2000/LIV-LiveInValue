from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.common import single_response
from app.schemas.matching import MatchingRunCreate
from app.security.auth import Principal
from app.security.dependencies import get_session, require_tenant

router = APIRouter(prefix="/matching", tags=["matching"])


@router.post("/runs")
async def create_matching_run(
    payload: MatchingRunCreate,
    request: Request,
    principal: Principal = Depends(require_tenant),
    session: AsyncSession = Depends(get_session),
):
    data = await request.app.state.recommendation_service.create_matching_run(
        session,
        principal.user_id,
        payload,
        request.state.request_id,
    )
    return single_response(request, data)


@router.get("/runs/{run_id}")
async def get_matching_run(
    run_id: UUID,
    request: Request,
    principal: Principal = Depends(require_tenant),
    session: AsyncSession = Depends(get_session),
):
    data = await request.app.state.recommendation_service.get_matching_run(
        session,
        principal.user_id,
        run_id,
    )
    return single_response(request, data)


@router.get("/runs/{run_id}/results")
async def get_matching_results(
    run_id: UUID,
    request: Request,
    principal: Principal = Depends(require_tenant),
    session: AsyncSession = Depends(get_session),
):
    data = await request.app.state.recommendation_service.get_matching_results(
        session,
        principal.user_id,
        run_id,
    )
    return single_response(request, data)
