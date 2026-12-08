from typing import Any

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response

from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import AuthenticatedPrincipal
from app.dependencies import (
    auth_service_dependency,
    current_principal,
    profile_service_dependency,
    settings_dependency,
)
from app.schemas.auth import LoginRequest, RegisterRequest
from app.schemas.profile import ProfilePatch, PublicUserResponse, UserProfileResponse
from app.services.auth_service import AuthService
from app.services.profile_service import ProfileService

router = APIRouter(prefix="/auth", tags=["authentication"])
COOKIE_NAME = "liv_refresh"
COOKIE_PATH = "/api/v1/auth"


def _request_id(request: Request) -> str:
    return request.state.request_id


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
        path=COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=COOKIE_NAME,
        path=COOKIE_PATH,
        secure=settings.refresh_cookie_secure,
        httponly=True,
        samesite=settings.refresh_cookie_samesite,
    )


def _session_token(session: dict[str, Any], key: str) -> str | None:
    value = session.get(key)
    return value if isinstance(value, str) and value else None


@router.post("/register")
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    auth_service: AuthService = Depends(auth_service_dependency),
    settings: Settings = Depends(settings_dependency),
) -> dict[str, Any]:
    profile, session = await auth_service.register(
        email=str(body.email),
        password=body.password.get_secret_value(),
        full_name=body.full_name,
        phone=body.phone,
        requested_role=body.requested_role,
    )
    data: dict[str, Any] = {
        "user": PublicUserResponse.from_profile(profile).model_dump(mode="json"),
        "email_confirmation_required": session is None,
    }
    if session is not None:
        access_token = _session_token(session, "access_token")
        refresh_token = _session_token(session, "refresh_token")
        if not access_token or not refresh_token:
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Supabase returned an incomplete session",
                503,
            )
        data["access_token"] = access_token
        _set_refresh_cookie(response, refresh_token, settings)
    return {"data": data, "request_id": _request_id(request)}


@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    auth_service: AuthService = Depends(auth_service_dependency),
    settings: Settings = Depends(settings_dependency),
) -> dict[str, Any]:
    profile, session = await auth_service.login(
        str(body.email),
        body.password.get_secret_value(),
    )
    access_token = _session_token(session, "access_token")
    refresh_token = _session_token(session, "refresh_token")
    if not access_token or not refresh_token:
        raise AppError("DEPENDENCY_UNAVAILABLE", "Supabase returned an incomplete session", 503)
    _set_refresh_cookie(response, refresh_token, settings)
    expires_in = session.get("expires_in", 0)
    return {
        "data": {
            "access_token": access_token,
            "token_type": "bearer",
            "expires_in": int(expires_in),
            "user": PublicUserResponse.from_profile(profile).model_dump(mode="json"),
        },
        "request_id": _request_id(request),
    }


@router.post("/refresh")
async def refresh(
    request: Request,
    response: Response,
    refresh_token: str | None = Cookie(default=None, alias=COOKIE_NAME),
    auth_service: AuthService = Depends(auth_service_dependency),
    settings: Settings = Depends(settings_dependency),
) -> dict[str, Any]:
    if not refresh_token:
        raise AppError("UNAUTHENTICATED", "Refresh cookie is required", 401)
    try:
        profile, session = await auth_service.refresh(refresh_token)
    except AppError as exc:
        if exc.code in {"UNAUTHENTICATED", "INVALID_CREDENTIALS", "ACCOUNT_SUSPENDED"}:
            _clear_refresh_cookie(response, settings)
        raise
    access_token = _session_token(session, "access_token")
    if not access_token:
        raise AppError("DEPENDENCY_UNAVAILABLE", "Supabase returned an incomplete session", 503)
    rotated_token = _session_token(session, "refresh_token")
    if rotated_token:
        _set_refresh_cookie(response, rotated_token, settings)
    return {
        "data": {
            "access_token": access_token,
            "token_type": "bearer",
            "expires_in": int(session.get("expires_in", 0)),
            "user": PublicUserResponse.from_profile(profile).model_dump(mode="json"),
        },
        "request_id": _request_id(request),
    }


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    authorization: str | None = Header(default=None),
    refresh_token: str | None = Cookie(default=None, alias=COOKIE_NAME),
    auth_service: AuthService = Depends(auth_service_dependency),
    settings: Settings = Depends(settings_dependency),
) -> dict[str, Any]:
    access_token = None
    if authorization:
        scheme, _, value = authorization.partition(" ")
        if scheme.lower() == "bearer" and value:
            access_token = value
    await auth_service.logout(access_token=access_token, refresh_token=refresh_token)
    _clear_refresh_cookie(response, settings)
    return {"data": {"logged_out": True}, "request_id": _request_id(request)}


@router.get("/me")
async def get_me(
    request: Request,
    principal: AuthenticatedPrincipal = Depends(current_principal),
) -> dict[str, Any]:
    return {
        "data": UserProfileResponse.model_validate(principal.profile).model_dump(mode="json"),
        "request_id": _request_id(request),
    }


@router.patch("/me")
async def patch_me(
    body: ProfilePatch,
    request: Request,
    principal: AuthenticatedPrincipal = Depends(current_principal),
    profiles: ProfileService = Depends(profile_service_dependency),
) -> dict[str, Any]:
    profile = await profiles.update_profile(
        principal.user_id,
        body.model_dump(exclude_unset=True),
    )
    return {
        "data": UserProfileResponse.model_validate(profile).model_dump(mode="json"),
        "request_id": _request_id(request),
    }
