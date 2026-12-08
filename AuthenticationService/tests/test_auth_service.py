from typing import Any

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import AppError, SupabaseAuthError
from app.services.auth_service import AuthService

USER_ID = "11111111-1111-4111-8111-111111111111"


class FakeSupabase:
    def __init__(self, *, session: dict[str, Any] | None = None) -> None:
        self.session = session
        self.sign_up_calls = 0
        self.metadata_updates: list[dict[str, Any]] = []
        self.metadata_user_ids: list[object] = []
        self.deleted_users: list[str] = []
        self.refreshed_tokens: list[str] = []
        self.signed_out_tokens: list[str] = []
        self.user = {
            "id": USER_ID,
            "email": "tenant@example.com",
            "identities": [{"provider": "email"}],
            "user_metadata": {"full_name": "Test Tenant"},
            "app_metadata": {},
        }

    async def sign_up(self, email: str, password: str, full_name: str) -> dict[str, Any]:
        self.sign_up_calls += 1
        assert password == "not-logged-password"
        self.user["email"] = email
        self.user["user_metadata"] = {"full_name": full_name}
        return {"user": self.user, "session": self.session}

    async def set_app_metadata(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        self.metadata_user_ids.append(user_id)
        self.metadata_updates.append(updates)
        self.user["app_metadata"] = updates
        return self.user

    async def refresh_session(self, refresh_token: str) -> dict[str, Any]:
        self.refreshed_tokens.append(refresh_token)
        return {
            "access_token": "fresh-access",
            "refresh_token": "fresh-refresh",
            "expires_in": 3600,
            "user": self.user,
        }

    async def sign_out(self, access_token: str) -> None:
        self.signed_out_tokens.append(access_token)

    async def delete_user(self, user_id: str) -> None:
        self.deleted_users.append(user_id)


class FakeProfiles:
    def __init__(self, profile: Any) -> None:
        self.profile = profile
        self.fail = False
        self.upserted_users: list[dict[str, Any]] = []

    async def upsert_from_auth(self, user: dict[str, Any], **kwargs: Any) -> Any:
        if self.fail:
            raise SQLAlchemyError("database unavailable")
        self.upserted_users.append(user)
        return self.profile


@pytest.mark.asyncio
async def test_register_sets_trusted_role_and_keeps_confirmation_sessionless(
    tenant_profile: Any,
) -> None:
    supabase = FakeSupabase()
    profiles = FakeProfiles(tenant_profile)
    service = AuthService(
        supabase, profiles, email_confirmation_required=False
    )  # type: ignore[arg-type]

    profile, session = await service.register(
        email="tenant@example.com",
        password="not-logged-password",
        full_name="Test Tenant",
        phone=None,
        requested_role="TENANT",
    )

    assert profile is tenant_profile
    assert session is None
    assert supabase.metadata_updates == [{"role": "TENANT"}]
    assert supabase.deleted_users == []


@pytest.mark.asyncio
async def test_register_refreshes_signup_session_after_role_update(
    tenant_profile: Any,
) -> None:
    supabase = FakeSupabase(
        session={"access_token": "stale-access", "refresh_token": "signup-refresh"}
    )
    profiles = FakeProfiles(tenant_profile)
    service = AuthService(
        supabase, profiles, email_confirmation_required=False
    )  # type: ignore[arg-type]

    _, session = await service.register(
        email="tenant@example.com",
        password="not-logged-password",
        full_name="Test Tenant",
        phone=None,
        requested_role="TENANT",
    )

    assert session is not None
    assert session["access_token"] == "fresh-access"
    assert supabase.refreshed_tokens == ["signup-refresh"]


@pytest.mark.asyncio
async def test_required_email_confirmation_revokes_unexpected_signup_session(
    tenant_profile: Any,
) -> None:
    supabase = FakeSupabase(
        session={"access_token": "stale-access", "refresh_token": "signup-refresh"}
    )
    profiles = FakeProfiles(tenant_profile)
    service = AuthService(
        supabase, profiles, email_confirmation_required=True
    )  # type: ignore[arg-type]

    _, session = await service.register(
        email="tenant@example.com",
        password="not-logged-password",
        full_name="Test Tenant",
        phone=None,
        requested_role="TENANT",
    )

    assert session is None
    assert supabase.signed_out_tokens == ["stale-access"]
    assert supabase.refreshed_tokens == []


@pytest.mark.asyncio
async def test_public_registration_rejects_admin_before_calling_supabase(
    tenant_profile: Any,
) -> None:
    supabase = FakeSupabase()
    service = AuthService(supabase, FakeProfiles(tenant_profile))  # type: ignore[arg-type]

    with pytest.raises(AppError) as error:
        await service.register(
            email="admin@example.com",
            password="not-logged-password",
            full_name="Admin",
            phone=None,
            requested_role="ADMIN",
        )

    assert error.value.code == "ROLE_NOT_ALLOWED"
    assert supabase.sign_up_calls == 0


@pytest.mark.asyncio
async def test_promote_admin_passes_string_user_id_and_synchronizes_profile(
    tenant_profile: Any,
) -> None:
    supabase = FakeSupabase()
    profiles = FakeProfiles(tenant_profile)
    service = AuthService(supabase, profiles)  # type: ignore[arg-type]

    profile = await service.promote_admin(supabase.user)

    assert profile is tenant_profile
    assert supabase.metadata_user_ids == [USER_ID]
    assert isinstance(supabase.metadata_user_ids[0], str)
    assert supabase.metadata_updates == [{"role": "ADMIN"}]
    assert profiles.upserted_users[0]["app_metadata"] == {"role": "ADMIN"}


@pytest.mark.asyncio
async def test_profile_failure_compensates_by_deleting_supabase_user(
    tenant_profile: Any,
) -> None:
    supabase = FakeSupabase()
    profiles = FakeProfiles(tenant_profile)
    profiles.fail = True
    service = AuthService(supabase, profiles)  # type: ignore[arg-type]

    with pytest.raises(AppError) as error:
        await service.register(
            email="tenant@example.com",
            password="not-logged-password",
            full_name="Test Tenant",
            phone=None,
            requested_role="TENANT",
        )

    assert error.value.code == "DEPENDENCY_UNAVAILABLE"
    assert supabase.deleted_users == [USER_ID]


def test_supabase_auth_rate_limit_is_returned_as_rate_limited() -> None:
    error = AuthService._map_auth_error(
        SupabaseAuthError(429, "over_email_send_rate_limit", "Too many requests"),
        registering=True,
    )

    assert error.code == "RATE_LIMITED"
    assert error.status_code == 429


def test_supabase_duplicate_user_code_is_returned_as_email_already_registered() -> None:
    error = AuthService._map_auth_error(
        SupabaseAuthError(400, "user_already_exists", "User already exists"),
        registering=True,
    )

    assert error.code == "EMAIL_ALREADY_REGISTERED"
    assert error.status_code == 409
