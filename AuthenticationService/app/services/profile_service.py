import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import AppError
from app.models.user_profile import AccountStatus, AppRole, UserProfile
from app.repositories.profile_repository import ProfileRepository

logger = logging.getLogger(__name__)


class ProfileService:
    def __init__(self, repository: ProfileRepository) -> None:
        self.repository = repository

    async def get(self, user_id: uuid.UUID) -> UserProfile:
        try:
            profile = await self.repository.get_by_id(user_id)
        except SQLAlchemyError as exc:
            raise self._dependency_error() from exc
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Profile not found", 404)
        return profile

    async def get_by_email(self, email: str) -> UserProfile | None:
        try:
            return await self.repository.get_by_email(email)
        except SQLAlchemyError as exc:
            raise self._dependency_error() from exc

    async def upsert_from_auth(
        self,
        user: dict[str, Any],
        *,
        full_name: str | None = None,
        phone: str | None = None,
    ) -> UserProfile:
        try:
            user_id = uuid.UUID(str(user["id"]))
            email = str(user["email"])
            metadata = user.get("app_metadata")
            role_value = metadata.get("role") if isinstance(metadata, dict) else None
            role = AppRole(role_value)
        except (KeyError, TypeError, ValueError) as exc:
            raise AppError("FORBIDDEN", "Supabase user role is missing or invalid", 403) from exc
        user_metadata = user.get("user_metadata")
        if not isinstance(user_metadata, dict):
            user_metadata = {}
        resolved_name = (
            full_name
            or user_metadata.get("full_name")
            or email.split("@", 1)[0]
        )
        if not isinstance(resolved_name, str) or not resolved_name.strip():
            resolved_name = email.split("@", 1)[0]
        verified_value = user.get("email_confirmed_at") or user.get("confirmed_at")
        verified_at = self._parse_datetime(verified_value)
        try:
            return await self.repository.upsert_auth_user(
                user_id=user_id,
                email=email,
                role=role,
                full_name=resolved_name.strip()[:120],
                phone=phone,
                email_verified_at=verified_at,
            )
        except SQLAlchemyError as exc:
            raise self._dependency_error() from exc

    async def update_profile(
        self, user_id: uuid.UUID, values: dict[str, object]
    ) -> UserProfile:
        try:
            profile = await self.repository.update_profile(user_id, values)
        except SQLAlchemyError as exc:
            raise self._dependency_error() from exc
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Profile not found", 404)
        return profile

    async def update_last_login(self, user_id: uuid.UUID) -> UserProfile:
        try:
            profile = await self.repository.update_last_login(user_id)
        except SQLAlchemyError as exc:
            raise self._dependency_error() from exc
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Profile not found", 404)
        return profile

    async def set_account_status(
        self, user_id: uuid.UUID, status: AccountStatus
    ) -> UserProfile:
        try:
            profile = await self.repository.set_account_status(user_id, status)
        except SQLAlchemyError as exc:
            raise self._dependency_error() from exc
        if profile is None:
            raise AppError("PROFILE_NOT_FOUND", "Profile not found", 404)
        return profile

    async def list_profiles(
        self,
        *,
        role: AppRole | None,
        account_status: AccountStatus | None,
        query: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[UserProfile], int]:
        try:
            return await self.repository.list_profiles(
                role=role,
                account_status=account_status,
                query=query,
                offset=(page - 1) * page_size,
                limit=page_size,
            )
        except SQLAlchemyError as exc:
            raise self._dependency_error() from exc

    async def authorization_context(
        self, user_id: uuid.UUID, auth_user: dict[str, Any]
    ) -> dict[str, str]:
        profile = await self.get(user_id)
        metadata = auth_user.get("app_metadata")
        auth_role = metadata.get("role") if isinstance(metadata, dict) else None
        if not auth_role or auth_role != profile.role.value:
            logger.warning(
                "Auth role and profile role do not match",
                extra={
                    "action": "auth_role_mismatch",
                    "target_id": str(user_id),
                    "outcome": "denied",
                },
            )
            raise AppError(
                "FORBIDDEN",
                "Auth role and profile role do not match",
                403,
            )
        return {
            "user_id": str(user_id),
            "role": profile.role.value,
            "account_status": profile.account_status.value,
        }

    @staticmethod
    def _parse_datetime(value: object) -> datetime | None:
        if not isinstance(value, str) or not value:
            return None
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None

    @staticmethod
    def _dependency_error() -> AppError:
        return AppError(
            "DEPENDENCY_UNAVAILABLE",
            "The profile database is unavailable",
            503,
        )
