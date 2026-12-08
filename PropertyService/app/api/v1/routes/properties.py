import uuid

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import get_session, optional_principal, require_roles
from app.api.v1.routes.common import list_response, single_response
from app.api.v1.routes.query_dependencies import search_filters
from app.core.errors import AppError
from app.models.property import ListingStatus
from app.schemas.property import (
    ListingStatusUpdate,
    PropertyCreate,
    PropertyPatch,
    SearchFilters,
    VisitCaptureRequest,
)
from app.security.auth import Principal
from app.services.property_service import PropertyService

router = APIRouter()


def _service(request: Request) -> PropertyService:
    return request.app.state.property_service


@router.get("/properties")
async def search_properties(
    request: Request,
    filters: SearchFilters = Depends(search_filters),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).search(session, filters, page, page_size)
    return list_response(request, result)


@router.post("/visits")
async def record_visit(
    payload: VisitCaptureRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).record_visit(
        session,
        payload.event_id,
        payload.property_id,
    )
    return single_response(request, result)


@router.get("/properties/discovery")
async def discover_properties(
    request: Request,
    filters: SearchFilters = Depends(search_filters),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).discover_properties(session, filters, page, page_size)
    return list_response(request, result)


@router.post("/properties", status_code=201)
async def create_property(
    payload: PropertyCreate,
    request: Request,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=120),
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).create_property(
        session, principal, payload, idempotency_key
    )
    return single_response(request, result)


@router.get("/properties/{property_id}")
async def get_property(
    property_id: uuid.UUID,
    request: Request,
    principal: Principal | None = Depends(optional_principal),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).get_property(session, property_id, principal)
    return single_response(request, result)


@router.patch("/properties/{property_id}")
async def patch_property(
    property_id: uuid.UUID,
    payload: PropertyPatch,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).patch_property(session, principal, property_id, payload)
    return single_response(request, result)


@router.delete("/properties/{property_id}")
async def archive_property(
    property_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).archive_property(session, principal, property_id)
    return single_response(request, result)


@router.post("/properties/{property_id}/publish")
async def publish_property(
    property_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).publish_property(session, principal, property_id)
    return single_response(request, result)


@router.get("/owner/properties")
async def list_owner_properties(
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).list_owner_properties(session, principal, page, page_size)
    return list_response(request, result)


@router.get("/owner/inventory")
async def get_owner_inventory(
    request: Request,
    principal: Principal = Depends(require_roles("OWNER")),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).owner_inventory(session, principal)
    return list_response(request, result)


@router.get("/admin/properties")
async def admin_list_properties(
    request: Request,
    city: str | None = Query(default=None, max_length=100),
    owner_id: uuid.UUID | None = None,
    listing_status: ListingStatus | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_roles("ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).admin_list_properties(
        session, city, owner_id, listing_status, page, page_size
    )
    return list_response(request, result)


@router.get("/admin/properties/{property_id}")
async def admin_get_property(
    property_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_roles("ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).admin_get_property(session, property_id)
    return single_response(request, result)


@router.patch("/admin/properties/{property_id}/listing-status")
async def admin_set_listing_status(
    property_id: uuid.UUID,
    payload: ListingStatusUpdate,
    request: Request,
    principal: Principal = Depends(require_roles("ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await _service(request).admin_set_listing_status(
        session,
        principal,
        property_id,
        payload.listing_status,
        payload.reason,
        uuid.UUID(request.state.request_id),
    )
    return single_response(request, result)
