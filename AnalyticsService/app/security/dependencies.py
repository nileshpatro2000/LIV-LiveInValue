from fastapi import Depends, Header, Request

from app.core.errors import AppError
from app.security.auth import Principal


async def current_principal(
    request: Request,
    authorization: str | None = Header(default=None),
) -> Principal:
    if authorization is None:
        raise AppError("UNAUTHENTICATED", "Authentication is required.", 401)
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise AppError("UNAUTHENTICATED", "A valid bearer access token is required.", 401)
    return await request.app.state.jwt_verifier.verify(token.strip())


def require_roles(*roles: str):
    async def dependency(
        principal: Principal = Depends(current_principal),
    ) -> Principal:
        if principal.role not in roles:
            raise AppError("FORBIDDEN", "This action is not permitted for your role.", 403)
        return principal

    return dependency


require_owner = require_roles("OWNER")
require_admin = require_roles("ADMIN")
