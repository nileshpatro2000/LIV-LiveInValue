from collections.abc import AsyncIterator

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import AuthenticatedPrincipal
from app.integrations.supabase_auth import SupabaseAuthClient
from app.models.user_profile import AppRole
from app.repositories.profile_repository import ProfileRepository
from app.services.auth_service import AuthService
from app.services.profile_service import ProfileService

bearer_scheme = HTTPBearer(auto_error=False)


def settings_dependency() -> Settings:
    return get_settings()


def supabase_dependency(request: Request) -> SupabaseAuthClient:
    return request.app.state.supabase_auth


async def database_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        yield session


def profile_service_dependency(
    session: AsyncSession = Depends(database_session),
) -> ProfileService:
    return ProfileService(ProfileRepository(session))


def auth_service_dependency(
    supabase: SupabaseAuthClient = Depends(supabase_dependency),
    profiles: ProfileService = Depends(profile_service_dependency),
    settings: Settings = Depends(settings_dependency),
) -> AuthService:
    return AuthService(
        supabase,
        profiles,
        email_confirmation_required=settings.auth_email_confirmation_required,
    )


async def current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    auth_service: AuthService = Depends(auth_service_dependency),
) -> AuthenticatedPrincipal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError("UNAUTHENTICATED", "Bearer access token is required", 401)
    auth_user, profile = await auth_service.get_current_user(credentials.credentials)
    return AuthenticatedPrincipal(
        user_id=profile.id,
        role=profile.role,
        access_token=credentials.credentials,
        profile=profile,
    )


async def admin_principal(
    principal: AuthenticatedPrincipal = Depends(current_principal),
) -> AuthenticatedPrincipal:
    if principal.role is not AppRole.ADMIN:
        raise AppError("FORBIDDEN", "Administrator role is required", 403)
    return principal
