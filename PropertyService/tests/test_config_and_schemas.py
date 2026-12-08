import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.property import (
    PropertyCreate,
    PropertyImageUploadRequest,
    PropertyPatch,
    RoomCreate,
    validate_patch_nulls,
)


def test_supabase_auth_endpoints_derive_from_project_url(settings):
    assert settings.jwks_url == "https://example.supabase.co/auth/v1/.well-known/jwks.json"
    assert settings.jwt_issuer == "https://example.supabase.co/auth/v1"


def test_freshness_defaults_match_the_requested_bands():
    settings = Settings(
        _env_file=None,
        app_environment="test",
        database_url="postgresql+asyncpg://property:test@127.0.0.1:5432/property",
        internal_service_key="i" * 40,
        supabase_url="https://example.supabase.co",
        supabase_secret_key="test-secret-key",
    )

    assert settings.freshness_fresh_days == 30
    assert settings.freshness_needs_update_days == 45


def test_upload_request_rejects_path_traversal():
    with pytest.raises(ValidationError):
        PropertyImageUploadRequest(
            file_name="../image.png",
            content_type="image/png",
            file_size_bytes=100,
        )


def test_upload_request_rejects_non_positive_size():
    with pytest.raises(ValidationError):
        PropertyImageUploadRequest(
            file_name="image.png",
            content_type="image/png",
            file_size_bytes=0,
        )


def test_room_create_keeps_paisee_amounts_as_integers():
    room = RoomCreate(
        room_number="A-1",
        room_type="SINGLE",
        furnishing_status="FURNISHED",
        monthly_rent_paise=1250000,
        booking_deposit_paise=100000,
        total_beds=1,
    )
    assert room.monthly_rent_paise == 1250000


def test_patch_rejects_null_for_non_nullable_fields():
    payload = PropertyPatch(name=None)
    with pytest.raises(AppError) as raised:
        validate_patch_nulls(payload, {"description", "address_line2"})
    assert raised.value.code == "VALIDATION_ERROR"
    assert raised.value.details["fields"] == ["name"]


def test_create_schemas_reject_unknown_identity_fields():
    with pytest.raises(ValidationError):
        RoomCreate(
            room_number="A-1",
            room_type="SINGLE",
            furnishing_status="FURNISHED",
            monthly_rent_paise=1,
            booking_deposit_paise=1,
            total_beds=1,
            owner_id="663c47dc-ecfb-4b04-b7dd-2430cf64a427",
        )


def test_amenity_ids_are_unique():
    amenity_id = "663c47dc-ecfb-4b04-b7dd-2430cf64a427"
    with pytest.raises(ValidationError):
        PropertyCreate(
            name="Listing",
            property_type="PG",
            address_line1="Street 1",
            locality="Area",
            city="Pune",
            state="Maharashtra",
            pincode="411001",
            amenity_ids=[amenity_id, amenity_id],
        )
