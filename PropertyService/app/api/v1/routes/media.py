import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_session, require_roles
from app.api.v1.routes.common import single_response
from app.schemas.property import (
    PropertyImageFinalizeRequest,
    PropertyImageUploadRequest,
    RoomImageFinalizeRequest,
)
from app.security.auth import Principal

router = APIRouter()


@router.post("/properties/{property_id}/images/upload-url")
async def create_property_upload_url(
    property_id: uuid.UUID,
    payload: PropertyImageUploadRequest,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.media_service.create_property_upload_url(
        session, principal.user_id, property_id, payload
    )
    return single_response(request, result)


@router.post("/rooms/{room_id}/images/upload-url")
async def create_room_upload_url(
    room_id: uuid.UUID,
    payload: PropertyImageUploadRequest,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.media_service.create_room_upload_url(
        session, principal.user_id, room_id, payload
    )
    return single_response(request, result)


@router.post("/properties/{property_id}/images", status_code=201)
async def finalize_property_image(
    property_id: uuid.UUID,
    payload: PropertyImageFinalizeRequest,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.media_service.finalize_property_image(
        session, principal.user_id, property_id, payload
    )
    return single_response(request, result)


@router.post("/rooms/{room_id}/images", status_code=201)
async def finalize_room_image(
    room_id: uuid.UUID,
    payload: RoomImageFinalizeRequest,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.media_service.finalize_room_image(
        session, principal.user_id, room_id, payload
    )
    return single_response(request, result)
