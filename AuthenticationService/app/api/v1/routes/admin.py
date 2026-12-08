import logging
import math
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request

from app.core.security import AuthenticatedPrincipal
from app.dependencies import admin_principal, profile_service_dependency
from app.models.user_profile import AccountStatus, AppRole
from app.schemas.profile import AdminStatusUpdate, PublicUserResponse
from app.services.profile_service import ProfileService

router = APIRouter(prefix="/admin/users", tags=["admin-users"])
logger = logging.getLogger(__name__)


@router.get("")
async def list_users(
    request: Request,
    role: AppRole | None = None,
    account_status: AccountStatus | None = None,
    q: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _: AuthenticatedPrincipal = Depends(admin_principal),
    profiles: ProfileService = Depends(profile_service_dependency),
) -> dict[str, Any]:
    users, total = await profiles.list_profiles(
        role=role,
        account_status=account_status,
        query=q,
        page=page,
        page_size=page_size,
    )
    return {
        "items": [
            PublicUserResponse.from_profile(user).model_dump(mode="json")
            for user in users
        ],
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": math.ceil(total / page_size) if total else 0,
        "request_id": request.state.request_id,
    }


@router.patch("/{user_id}/status")
async def update_user_status(
    user_id: uuid.UUID,
    body: AdminStatusUpdate,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(admin_principal),
    profiles: ProfileService = Depends(profile_service_dependency),
) -> dict[str, Any]:
    profile = await profiles.set_account_status(user_id, body.account_status)
    logger.info(
        "Account status changed",
        extra={
            "request_id": request.state.request_id,
            "action": "admin_account_status_change",
            "target_id": str(user_id),
            "outcome": body.account_status.value,
            "audit_reason": body.reason.strip(),
        },
    )
    return {
        "data": PublicUserResponse.from_profile(profile).model_dump(mode="json"),
        "request_id": request.state.request_id,
    }
