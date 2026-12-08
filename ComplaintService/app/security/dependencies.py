from collections.abc import AsyncIterator

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.security.auth import Principal


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session


async def optional_principal(
    request: Request,
    authorization: str | None = Header(default=None),
) -> Principal | None:
    if authorization is None:
        return None
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise AppError("UNAUTHENTICATED", "A valid bearer access token is required.", 401)
    return await request.app.state.jwt_verifier.verify(token.strip())


async def current_principal(principal: Principal | None = Depends(optional_principal)) -> Principal:
    if principal is None:
        raise AppError("UNAUTHENTICATED", "Authentication is required.", 401)
    return principal


def require_roles(*roles: str):
    async def dependency(principal: Principal = Depends(current_principal)) -> Principal:
        if principal.role not in roles:
            raise AppError("FORBIDDEN", "This action is not permitted for your role.", 403)
        return principal

    return dependency
