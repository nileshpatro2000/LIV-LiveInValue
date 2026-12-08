import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request

from app.dependencies import auth_service_dependency
from app.services.auth_service import AuthService

router = APIRouter(prefix="/internal/users", tags=["internal-users"])


@router.get("/{user_id}/authorization-context")
async def authorization_context(
    user_id: uuid.UUID,
    request: Request,
    auth_service: AuthService = Depends(auth_service_dependency),
) -> dict[str, Any]:
    context = await auth_service.authorization_context(user_id)
    return {"data": context, "request_id": request.state.request_id}
