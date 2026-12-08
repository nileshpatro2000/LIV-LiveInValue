from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.booking import BookingComplete, BookingCreate, BookingDateOverride


def build_settings(**overrides) -> Settings:
    values = {
        "database_url": "postgresql+asyncpg://user:password@localhost/liv",
        "internal_service_key": "x" * 40,
        "supabase_url": "https://example.supabase.co",
        "property_service_url": "http://property.test",
        "app_environment": "test",
        "payment_mode": "mock",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_mock_payment_mode_is_rejected_outside_development_and_test() -> None:
    with pytest.raises(ValidationError, match="Mock payments are forbidden"):
        build_settings(app_environment="production")


def test_test_payment_mode_requires_all_razorpay_credentials() -> None:
    with pytest.raises(ValidationError, match="requires all three Razorpay credentials"):
        build_settings(payment_mode="test")


def test_mock_payment_mode_is_accepted_in_test() -> None:
    assert build_settings().payment_mode == "mock"


def test_booking_requires_move_out_after_move_in() -> None:
    move_in = date.today() + timedelta(days=10)
    with pytest.raises(ValidationError, match="expected_move_out_date"):
        BookingCreate(
            room_id="eebbb7b5-f77a-4bf8-927c-59d7c0e12075",
            move_in_date=move_in,
            expected_move_out_date=move_in,
        )


def test_booking_request_rejects_unexpected_fields() -> None:
    with pytest.raises(ValidationError, match="extra"):
        BookingCreate(
            room_id="eebbb7b5-f77a-4bf8-927c-59d7c0e12075",
            move_in_date=date.today() + timedelta(days=10),
            price_paise=1,
        )


@pytest.mark.parametrize(
    ("model", "field"),
    [(BookingDateOverride, "moved_in_at"), (BookingComplete, "completed_at")],
)
def test_lifecycle_timestamps_require_timezone(model, field: str) -> None:
    with pytest.raises(ValidationError, match="must include a timezone"):
        model(**{field: "2030-01-01T10:00:00"})
