import pytest

from app.core.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        app_environment="test",
        database_url="postgresql+asyncpg://property:test@127.0.0.1:5432/property",
        internal_service_key="i" * 40,
        supabase_url="https://example.supabase.co",
        supabase_secret_key="test-secret-key",
        freshness_fresh_days=30,
        freshness_needs_update_days=45,
    )
