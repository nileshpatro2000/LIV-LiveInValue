from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_health_and_internal_service_authentication():
    settings = Settings(
        _env_file=None,
        app_environment="test",
        database_url="postgresql+asyncpg://user:password@localhost/liv",
        internal_service_key="x" * 40,
        supabase_url="https://example.supabase.co",
        supabase_secret_key="test-secret-key",
        booking_service_url="http://booking.test",
        intelligence_service_url="http://intelligence.test",
    )
    client = TestClient(create_app(settings))
    assert client.get("/health").json() == {"status": "ok"}
    response = client.get("/api/v1/complaints")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_openapi_contains_all_documented_complaint_routes():
    app = create_app(
        Settings(
            _env_file=None,
            app_environment="test",
            database_url="postgresql+asyncpg://user:password@localhost/liv",
            internal_service_key="x" * 40,
            supabase_url="https://example.supabase.co",
            supabase_secret_key="test-secret-key",
            booking_service_url="http://booking.test",
            intelligence_service_url="http://intelligence.test",
        )
    )
    paths = app.openapi()["paths"]
    assert "/api/v1/complaints/{complaint_id}/start" in paths
    assert "/api/v1/complaints/{complaint_id}/attachments/upload-url" in paths
    assert "/api/v1/admin/complaints/{complaint_id}" in paths
    assert "/api/v1/reviews/booking/{booking_id}" in paths
    assert "/api/v1/reviews/{review_id}" in paths
