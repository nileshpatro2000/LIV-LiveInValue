import uuid

from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.routes.common import list_response, single_response
from app.models.complaint import ComplaintCategory, ComplaintPriority, ComplaintStatus
from app.schemas.complaint import (
    AttachmentFinalizeRequest,
    AttachmentUploadRequest,
    ComplaintCreate,
    ConfirmComplaint,
    OptionalNote,
    ReopenComplaint,
    ResolveComplaint,
)
from app.security.auth import Principal
from app.security.dependencies import current_principal, get_session, require_roles

router = APIRouter()


@router.post("/complaints", status_code=201)
async def create_complaint(
    payload: ComplaintCreate,
    request: Request,
    principal: Principal = Depends(require_roles("TENANT")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.create_complaint(
        session,
        principal,
        payload,
        request.state.request_id,
    )
    return single_response(request, result)


@router.get("/complaints")
async def list_complaints(
    request: Request,
    status: ComplaintStatus | None = None,
    priority: ComplaintPriority | None = None,
    category: ComplaintCategory | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.list_complaints(
        session,
        principal,
        status=status,
        priority=priority,
        category=category,
        page=page,
        page_size=page_size,
    )
    return list_response(request, result)


@router.get("/complaints/{complaint_id}")
async def get_complaint(
    complaint_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.get_complaint(session, principal, complaint_id)
    return single_response(request, result)


@router.post("/complaints/{complaint_id}/acknowledge")
async def acknowledge_complaint(
    complaint_id: uuid.UUID,
    request: Request,
    payload: OptionalNote | None = Body(default=None),
    principal: Principal = Depends(require_roles("OWNER", "ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.transition(
        session,
        principal,
        complaint_id,
        "acknowledge",
        payload.note if payload else None,
        payload.audit_reason if payload else None,
    )
    return single_response(request, result)


@router.post("/complaints/{complaint_id}/start")
async def start_complaint(
    complaint_id: uuid.UUID,
    request: Request,
    payload: OptionalNote | None = Body(default=None),
    principal: Principal = Depends(require_roles("OWNER", "ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.transition(
        session,
        principal,
        complaint_id,
        "start",
        payload.note if payload else None,
        payload.audit_reason if payload else None,
    )
    return single_response(request, result)


@router.post("/complaints/{complaint_id}/resolve")
async def resolve_complaint(
    complaint_id: uuid.UUID,
    payload: ResolveComplaint,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER", "ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.transition(
        session, principal, complaint_id, "resolve", payload.resolution_note, payload.audit_reason
    )
    return single_response(request, result)


@router.post("/complaints/{complaint_id}/confirm")
async def confirm_complaint(
    complaint_id: uuid.UUID,
    request: Request,
    payload: ConfirmComplaint | None = Body(default=None),
    principal: Principal = Depends(require_roles("TENANT", "ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.transition(
        session,
        principal,
        complaint_id,
        "confirm",
        payload.feedback_note if payload else None,
        payload.audit_reason if payload else None,
    )
    return single_response(request, result)


@router.post("/complaints/{complaint_id}/reopen")
async def reopen_complaint(
    complaint_id: uuid.UUID,
    payload: ReopenComplaint,
    request: Request,
    principal: Principal = Depends(require_roles("TENANT", "ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.transition(
        session, principal, complaint_id, "reopen", payload.reason, payload.audit_reason
    )
    return single_response(request, result)


@router.post("/complaints/{complaint_id}/classification/retry")
async def retry_classification(
    complaint_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_roles("OWNER", "ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.retry_classification(
        session,
        principal,
        complaint_id,
        request.state.request_id,
    )
    return single_response(request, result)


@router.post("/complaints/{complaint_id}/attachments/upload-url")
async def create_attachment_upload_url(
    complaint_id: uuid.UUID,
    payload: AttachmentUploadRequest,
    request: Request,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.create_upload_url(
        session, principal, complaint_id, payload
    )
    return single_response(request, result)


@router.post("/complaints/{complaint_id}/attachments", status_code=201)
async def finalize_attachment(
    complaint_id: uuid.UUID,
    payload: AttachmentFinalizeRequest,
    request: Request,
    principal: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.finalize_attachment(
        session, principal, complaint_id, payload
    )
    return single_response(request, result)


@router.get("/admin/complaints")
async def admin_list_complaints(
    request: Request,
    status: ComplaintStatus | None = None,
    priority: ComplaintPriority | None = None,
    category: ComplaintCategory | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    principal: Principal = Depends(require_roles("ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.list_complaints(
        session,
        principal,
        status=status,
        priority=priority,
        category=category,
        page=page,
        page_size=page_size,
    )
    return list_response(request, result)


@router.get("/admin/complaints/{complaint_id}")
async def admin_get_complaint(
    complaint_id: uuid.UUID,
    request: Request,
    principal: Principal = Depends(require_roles("ADMIN")),
    session: AsyncSession = Depends(get_session),
):
    result = await request.app.state.complaint_service.get_complaint(session, principal, complaint_id)
    return single_response(request, result)
