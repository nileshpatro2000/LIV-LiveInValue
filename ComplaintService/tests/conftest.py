import pytest

from app.core.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        app_environment="test",
        database_url="postgresql+asyncpg://user:password@localhost/liv",
        internal_service_key="x" * 40,
        supabase_url="https://example.supabase.co",
        supabase_secret_key="test-secret-key",
        booking_service_url="http://booking.test",
        intelligence_service_url="http://intelligence.test",
    )
