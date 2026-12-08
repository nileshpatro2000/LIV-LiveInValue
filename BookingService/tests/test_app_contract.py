from app.core.config import Settings
from app.main import create_app


def test_openapi_exposes_booking_routes_without_internal_routes() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://user:password@localhost/liv",
        internal_service_key="x" * 40,
        supabase_url="https://example.supabase.co",
        property_service_url="http://property.test",
        app_environment="test",
        payment_mode="mock",
    )
    paths = create_app(settings).openapi()["paths"]

    assert "/api/v1/bookings" in paths
    assert "/api/v1/bookings/{booking_id}/payment-order" in paths
    assert "/api/v1/payments/razorpay/webhook" in paths
    assert "/internal/bookings/{booking_id}/eligibility" in paths
