import uuid
from datetime import datetime, timezone

import pytest

from app.core.config import Settings
from app.models.user_profile import AccountStatus, AppRole, UserProfile


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        app_environment="test",
        debug=True,
        supabase_url="https://project.supabase.co",
        supabase_publishable_key="test-publishable-key",
        supabase_secret_key="test-secret-key",
        supabase_jwks_url="https://project.supabase.co/auth/v1/.well-known/jwks.json",
        supabase_jwt_issuer="https://project.supabase.co/auth/v1",
        database_url="postgresql+asyncpg://test:test@localhost:5432/test",
        internal_service_key="i" * 40,
    )


@pytest.fixture
def tenant_profile() -> UserProfile:
    now = datetime.now(timezone.utc)
    return UserProfile(
        id=uuid.UUID("11111111-1111-4111-8111-111111111111"),
        email="tenant@example.com",
        full_name="Test Tenant",
        phone=None,
        city=None,
        state=None,
        profile_image_path=None,
        role=AppRole.TENANT,
        account_status=AccountStatus.ACTIVE,
        email_verified_at=None,
        last_login_at=None,
        created_at=now,
        updated_at=now,
    )
