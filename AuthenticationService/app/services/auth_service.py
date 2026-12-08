import logging
import uuid
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import AppError, SupabaseAuthError, SupabaseUnavailable
from app.integrations.supabase_auth import SupabaseAuthClient
from app.models.user_profile import AccountStatus, AppRole, UserProfile
from app.services.profile_service import ProfileService

logger = logging.getLogger(__name__)


class AuthService:
    def __init__(
        self,
        supabase: SupabaseAuthClient,
        profiles: ProfileService,
        *,
        email_confirmation_required: bool = True,
    ) -> None:
        self.supabase = supabase
        self.profiles = profiles
        self.email_confirmation_required = email_confirmation_required

    async def register(
        self,
        *,
        email: str,
        password: str,
        full_name: str,
        phone: str | None,
        requested_role: str,
    ) -> tuple[UserProfile, dict[str, Any] | None]:
        if requested_role not in {AppRole.TENANT.value, AppRole.OWNER.value}:
            raise AppError("ROLE_NOT_ALLOWED", "Public signup permits TENANT or OWNER only", 403)
        try:
            result = await self.supabase.sign_up(email, password, full_name)
        except SupabaseAuthError as exc:
            raise self._map_auth_error(exc, registering=True) from exc
        except SupabaseUnavailable as exc:
            raise self._dependency_error() from exc

        auth_user = self._extract_user(result)
        if not auth_user:
            raise self._dependency_error()
        identities = auth_user.get("identities")
        if isinstance(identities, list) and not identities:
            raise AppError("EMAIL_ALREADY_REGISTERED", "An account with this email already exists", 409)

        user_id = str(auth_user.get("id", ""))
        if not user_id:
            raise self._dependency_error()
        try:
            auth_user = await self.supabase.set_app_metadata(
                user_id, {"role": requested_role}
            )
        except (SupabaseAuthError, SupabaseUnavailable) as exc:
            await self._compensate_user(user_id)
            if isinstance(exc, SupabaseAuthError):
                raise self._map_auth_error(exc, registering=True) from exc
            raise self._dependency_error() from exc

        try:
            profile = await self.profiles.upsert_from_auth(
                auth_user,
                full_name=full_name,
                phone=phone,
            )
        except (SQLAlchemyError, AppError):
            await self._compensate_user(user_id)
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Profile creation failed; retry registration",
                503,
            )

        session = result.get("session")
        if not isinstance(session, dict) and result.get("access_token"):
            session = result
        if self.email_confirmation_required and isinstance(session, dict):
            access_token = session.get("access_token")
            if not isinstance(access_token, str) or not access_token:
                refresh_token = session.get("refresh_token")
                if isinstance(refresh_token, str) and refresh_token:
                    try:
                        session = await self.supabase.refresh_session(refresh_token)
                    except SupabaseAuthError as exc:
                        raise self._map_auth_error(exc) from exc
                    except SupabaseUnavailable as exc:
                        raise self._dependency_error() from exc
                    access_token = session.get("access_token")
            if isinstance(access_token, str) and access_token:
                try:
                    await self.supabase.sign_out(access_token)
                except SupabaseAuthError as exc:
                    raise self._map_auth_error(exc) from exc
                except SupabaseUnavailable as exc:
                    raise self._dependency_error() from exc
            session = None
        elif isinstance(session, dict):
            refresh_token = session.get("refresh_token")
            if isinstance(refresh_token, str) and refresh_token:
                try:
                    session = await self.supabase.refresh_session(refresh_token)
                except SupabaseAuthError as exc:
                    raise self._map_auth_error(exc) from exc
                except SupabaseUnavailable as exc:
                    raise self._dependency_error() from exc
        return profile, session if isinstance(session, dict) else None

    async def login(
        self, email: str, password: str
    ) -> tuple[UserProfile, dict[str, Any]]:
        try:
            result = await self.supabase.sign_in(email, password)
        except SupabaseAuthError as exc:
            raise self._map_auth_error(exc) from exc
        except SupabaseUnavailable as exc:
            raise self._dependency_error() from exc
        return await self._finish_session(result, update_last_login=True)

    async def refresh(self, refresh_token: str) -> tuple[UserProfile, dict[str, Any]]:
        try:
            result = await self.supabase.refresh_session(refresh_token)
        except SupabaseAuthError as exc:
            raise self._map_auth_error(exc) from exc
        except SupabaseUnavailable as exc:
            raise self._dependency_error() from exc
        return await self._finish_session(result, update_last_login=False)

    async def logout(
        self, *, access_token: str | None, refresh_token: str | None
    ) -> None:
        token = access_token
        if not token and refresh_token:
            try:
                session = await self.supabase.refresh_session(refresh_token)
            except SupabaseAuthError as exc:
                raise self._map_auth_error(exc) from exc
            except SupabaseUnavailable as exc:
                raise self._dependency_error() from exc
            token = session.get("access_token")
        if not token:
            raise AppError("UNAUTHENTICATED", "A valid session is required to log out", 401)
        try:
            await self.supabase.sign_out(str(token))
        except SupabaseAuthError as exc:
            raise self._map_auth_error(exc) from exc
        except SupabaseUnavailable as exc:
            raise self._dependency_error() from exc

    async def get_current_user(self, access_token: str) -> tuple[dict[str, Any], UserProfile]:
        try:
            auth_user = await self.supabase.get_current_user(access_token)
        except SupabaseAuthError as exc:
            raise self._map_auth_error(exc) from exc
        except SupabaseUnavailable as exc:
            raise self._dependency_error() from exc
        user_id = self._user_uuid(auth_user)
        profile = await self.profiles.get(user_id)
        role = self._role(auth_user)
        self._ensure_role_match(role, profile)
        self._ensure_active(profile)
        return auth_user, profile

    async def promote_admin(self, auth_user: dict[str, Any]) -> UserProfile:
        user_id = str(self._user_uuid(auth_user))
        updated = await self.supabase.set_app_metadata(user_id, {"role": AppRole.ADMIN.value})
        return await self.profiles.upsert_from_auth(updated)

    async def authorization_context(self, user_id: uuid.UUID) -> dict[str, str]:
        try:
            auth_user = await self.supabase.get_user_by_id(str(user_id))
        except SupabaseAuthError as exc:
            if exc.status_code == 404:
                raise AppError("NOT_FOUND", "User not found", 404) from exc
            if exc.status_code >= 500 or exc.status_code == 429:
                raise self._dependency_error() from exc
            raise AppError("FORBIDDEN", "Authorization context could not be verified", 403) from exc
        except SupabaseUnavailable as exc:
            raise self._dependency_error() from exc
        return await self.profiles.authorization_context(user_id, auth_user)

    async def _finish_session(
        self, result: dict[str, Any], *, update_last_login: bool
    ) -> tuple[UserProfile, dict[str, Any]]:
        auth_user = self._extract_user(result)
        access_token = result.get("access_token")
        if not auth_user or not isinstance(access_token, str) or not access_token:
            raise self._dependency_error()
        role = self._role(auth_user)
        user_id = self._user_uuid(auth_user)
        try:
            profile = await self.profiles.get(user_id)
        except AppError as exc:
            if exc.code != "PROFILE_NOT_FOUND":
                raise
            profile = await self.profiles.upsert_from_auth(auth_user)
        self._ensure_role_match(role, profile)
        if profile.account_status is not AccountStatus.ACTIVE:
            try:
                await self.supabase.sign_out(access_token)
            except (SupabaseAuthError, SupabaseUnavailable):
                logger.warning("Could not revoke a suspended user's session")
            raise AppError("ACCOUNT_SUSPENDED", "This account is not active", 403)
        if update_last_login:
            profile = await self.profiles.update_last_login(user_id)
        return profile, result

    async def _compensate_user(self, user_id: str) -> None:
        try:
            await self.supabase.delete_user(user_id)
        except (SupabaseAuthError, SupabaseUnavailable):
            logger.error(
                "Auth user compensation failed",
                extra={"action": "auth_signup_compensation", "target_id": user_id, "outcome": "failed"},
            )

    @staticmethod
    def _extract_user(payload: dict[str, Any]) -> dict[str, Any]:
        user = payload.get("user")
        return user if isinstance(user, dict) else payload

    @staticmethod
    def _user_uuid(user: dict[str, Any]) -> uuid.UUID:
        try:
            return uuid.UUID(str(user["id"]))
        except (KeyError, ValueError, TypeError) as exc:
            raise AppError("UNAUTHENTICATED", "Supabase returned an invalid user identity", 401) from exc

    @staticmethod
    def _role(user: dict[str, Any]) -> AppRole:
        metadata = user.get("app_metadata")
        value = metadata.get("role") if isinstance(metadata, dict) else None
        try:
            return AppRole(value)
        except (ValueError, TypeError) as exc:
            raise AppError("FORBIDDEN", "Trusted user role is missing or invalid", 403) from exc

    @staticmethod
    def _ensure_role_match(role: AppRole, profile: UserProfile) -> None:
        if role is not profile.role:
            logger.warning(
                "Auth role and profile role do not match",
                extra={
                    "action": "auth_role_mismatch",
                    "target_id": str(profile.id),
                    "outcome": "denied",
                },
            )
            raise AppError("FORBIDDEN", "Auth role and profile role do not match", 403)

    @staticmethod
    def _ensure_active(profile: UserProfile) -> None:
        if profile.account_status is not AccountStatus.ACTIVE:
            raise AppError("ACCOUNT_SUSPENDED", "This account is not active", 403)

    @staticmethod
    def _map_auth_error(
        error: SupabaseAuthError, *, registering: bool = False
    ) -> AppError:
        code = f"{error.code} {error.message}".lower()
        if registering and (
            "already registered" in code
            or "already exists" in code
            or "email_exists" in code
            or "user_already_exists" in code
        ):
            return AppError("EMAIL_ALREADY_REGISTERED", "An account with this email already exists", 409)
        if 400 <= error.status_code < 500:
            logger.warning(
                "Supabase Auth request rejected",
                extra={
                    "action": "supabase_auth_rejection",
                    "outcome": "registration" if registering else "authentication",
                    "provider_code": error.code[:64],
                    "provider_status_code": error.status_code,
                },
            )
        if "email not confirmed" in code or "email_not_confirmed" in code:
            return AppError("EMAIL_NOT_CONFIRMED", "Confirm your email before signing in", 403)
        if "invalid login credentials" in code or "invalid_credentials" in code:
            return AppError("INVALID_CREDENTIALS", "Email or password is incorrect", 401)
        if error.status_code == 429:
            return AppError("RATE_LIMITED", "Too many authentication requests. Please retry later.", 429)
        if error.status_code in {401, 403}:
            return AppError("UNAUTHENTICATED", "Supabase rejected the session", 401)
        if error.status_code >= 500:
            return AuthService._dependency_error()
        return AppError("VALIDATION_ERROR", "Supabase rejected the authentication request", 400)

    @staticmethod
    def _dependency_error() -> AppError:
        return AppError(
            "DEPENDENCY_UNAVAILABLE",
            "An authentication dependency is unavailable",
            503,
        )
