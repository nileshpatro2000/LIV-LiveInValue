import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_session, optional_principal, require_roles
from app.api.v1.routes.common import list_response, single_response
from app.core.errors import AppError
from app.schemas.property import RoomCreate, RoomPatch
from app.security.auth import Principal
from app.services.property_service import PropertyService

router = APIRouter()


def _service(request: Request) -> PropertyService:
    return request.app.state.property_service


@router.get("/properties/{property_id}/rooms")
async def list_property_rooms(
    property_id: uuid.UUID,
    request: Request,
    principal: Principal | None = Depends(optional_principal),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    available_only: bool = Query(default=False),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).list_property_rooms(
        session, property_id, principal, page, page_size, available_only
    )
    return list_response(request, result)


@router.post("/properties/{property_id}/rooms", status_code=201)
async def create_room(
    property_id: uuid.UUID,
    payload: RoomCreate,
    request: Request,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=120),
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).create_room(
        session, principal, property_id, payload, idempotency_key
    )
    return single_response(request, result)


@router.get("/rooms/{room_id}")
async def get_room(
    room_id: uuid.UUID,
    request: Request,
    principal: Principal | None = Depends(optional_principal),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).get_room(session, room_id, principal)
    return single_response(request, result)


@router.patch("/rooms/{room_id}")
async def patch_room(
    room_id: uuid.UUID,
    payload: RoomPatch,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).patch_room(session, principal, room_id, payload)
    return single_response(request, result)
