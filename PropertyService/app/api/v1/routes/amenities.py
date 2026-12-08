from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_session
from app.services.property_service import PropertyService

router = APIRouter()


@router.get("/amenities")
async def list_amenities(request: Request, session: AsyncSession = Depends(get_session)):
    items = await request.app.state.property_service.list_amenities(session)
    return {
        "items": items,
        "total": len(items),
        "request_id": request.state.request_id,
    }
