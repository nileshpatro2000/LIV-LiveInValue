from collections.abc import AsyncIterator

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.security.auth import Principal


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session


async def get_principal(
    request: Request,
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> Principal:
    if not authorization or not authorization.startswith("Bearer "):
        raise AppError("UNAUTHENTICATED", "A bearer access token is required.", 401)
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise AppError("UNAUTHENTICATED", "A bearer access token is required.", 401)
    return await request.app.state.jwt_verifier.verify(token)


async def require_tenant(principal: Principal = Depends(get_principal)) -> Principal:
    if principal.role != "TENANT":
        raise AppError("FORBIDDEN", "Tenant access is required.", 403)
    return principal
