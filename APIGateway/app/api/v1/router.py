import hmac
import secrets

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.responses import Response

from app.core.errors import AppError, error_body
from app.proxy.forwarding import forward_request
from app.proxy.routes import resolve_route
from app.security.jwt_verifier import (
    Principal,
    verify_access_token,
    verify_current_authorization,
)

router = APIRouter(prefix="/api/v1", tags=["gateway"])
HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
CSRF_COOKIE_NAME = "liv_csrf"
REFRESH_COOKIE_NAME = "liv_refresh"


@router.api_route("/{path:path}", methods=HTTP_METHODS)
async def dispatch(path: str, request: Request) -> Response:
    full_path = "/" + path
    if _contains_internal_segment(full_path):
        raise AppError("NOT_FOUND", "Route not found", 404)

    if full_path == "/auth/csrf":
        return _issue_csrf_token(request)

    if full_path in {"/auth/refresh", "/auth/logout"}:
        _validate_origin_and_csrf(request)

    rule = resolve_route(full_path, request.method.upper())
    if rule is None:
        raise AppError("NOT_FOUND", "Route not found", 404)

    principal: Principal | None = None
    authorization = request.headers.get("authorization")
    if rule.roles is not None:
        principal = await _authenticate(request, authorization)
        if rule.roles is not None and principal.role not in rule.roles:
            raise AppError("FORBIDDEN", "The request is not permitted for this role", 403)
    elif full_path == "/auth/logout" and authorization:
        try:
            principal = await _authenticate(
                request,
                authorization,
                check_current_authorization=False,
            )
        except AppError:
            if not request.cookies.get(REFRESH_COOKIE_NAME):
                raise
    elif rule.optional_auth and authorization:
        principal = await _authenticate(request, authorization)

    return await forward_request(
        request,
        rule,
        principal,
        request.app.state.http_client,
        request.app.state.settings,
    )


async def _authenticate(
    request: Request,
    authorization: str | None,
    *,
    check_current_authorization: bool = True,
) -> Principal:
    if not authorization:
        raise AppError("UNAUTHENTICATED", "Bearer authentication is required", 401)
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise AppError("UNAUTHENTICATED", "A valid bearer token is required", 401)
    principal = await verify_access_token(
        token.strip(),
        request.app.state.jwks_provider,
        request.app.state.settings,
    )
    if check_current_authorization:
        await verify_current_authorization(
            principal,
            request.app.state.http_client,
            request.app.state.settings,
            request.state.request_id,
        )
    return principal


def _validate_origin_and_csrf(request: Request) -> None:
    settings = request.app.state.settings
    origin = request.headers.get("origin")
    if origin not in settings.allowed_origins_list:
        raise AppError("FORBIDDEN", "A trusted Origin is required", 403)
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    header_token = request.headers.get("x-csrf-token")
    if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
        raise AppError("CSRF_VALIDATION_FAILED", "CSRF token is missing or invalid", 403)
    if request.url.path == "/api/v1/auth/refresh" and not request.cookies.get(REFRESH_COOKIE_NAME):
        raise AppError("UNAUTHENTICATED", "Refresh cookie is required", 401)


def _issue_csrf_token(request: Request) -> Response:
    origin = request.headers.get("origin")
    settings = request.app.state.settings
    if origin and origin not in settings.allowed_origins_list:
        raise AppError("FORBIDDEN", "A trusted Origin is required", 403)
    token = request.cookies.get(CSRF_COOKIE_NAME) or secrets.token_urlsafe(32)
    response = JSONResponse(
        content={
            "data": {"csrf_token": token},
            "request_id": request.state.request_id,
        }
    )
    if not request.cookies.get(CSRF_COOKIE_NAME):
        secure = "; Secure" if settings.refresh_cookie_secure else ""
        same_site = settings.refresh_cookie_samesite.capitalize()
        response.raw_headers.append(
            (
                b"set-cookie",
                f"{CSRF_COOKIE_NAME}={token}; Path=/api/v1/auth; SameSite={same_site}{secure}".encode(
                    "latin-1"
                ),
            )
        )
    response.headers["X-CSRF-Token"] = token
    return response


def _contains_internal_segment(path: str) -> bool:
    return any(segment.lower() == "internal" for segment in path.split("/"))
