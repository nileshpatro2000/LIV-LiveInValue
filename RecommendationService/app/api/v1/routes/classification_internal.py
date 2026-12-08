from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.common import single_response
from app.schemas.classification import ComplaintClassificationRequest
from app.security.dependencies import get_session

router = APIRouter(tags=["internal"])


@router.post("/internal/complaint-classifications", include_in_schema=False)
@router.post("/api/v1/internal/complaint-classifications", include_in_schema=False)
async def classify_complaint(
    payload: ComplaintClassificationRequest,
    request: Request,
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
        min_length=1,
        max_length=120,
    ),
    session: AsyncSession = Depends(get_session),
):
    data = await request.app.state.classification_service.classify(
        session,
        payload,
        idempotency_key,
    )
    return single_response(request, data)
