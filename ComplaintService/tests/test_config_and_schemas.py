from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.complaint import (
    AttachmentUploadRequest,
    ComplaintCreate,
    ReviewCreate,
    ReviewUpdate,
)


def test_settings_normalize_urls_and_expose_allowed_upload_types(settings):
    assert settings.supabase_url == "https://example.supabase.co"
    assert "application/pdf" in settings.upload_allowed_mime_types_set


def test_settings_reject_short_internal_service_key():
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(
            _env_file=None,
            app_environment="test",
            database_url="postgresql+asyncpg://user:password@localhost/liv",
            internal_service_key="short",
            supabase_url="https://example.supabase.co",
            supabase_secret_key="secret",
            booking_service_url="http://booking.test",
            intelligence_service_url="http://intelligence.test",
        )


def test_complaint_create_rejects_fields_that_could_override_identity():
    with pytest.raises(ValidationError, match="extra"):
        ComplaintCreate(
            booking_id=uuid4(),
            title="Water leak",
            description="There is a leak.",
            tenant_id=str(uuid4()),
        )


def test_attachment_size_is_bounded():
    with pytest.raises(ValidationError):
        AttachmentUploadRequest(
            file_name="large.pdf",
            content_type="application/pdf",
            file_size_bytes=10 * 1024 * 1024 + 1,
        )


def test_review_ratings_and_patch_payload_are_validated():
    with pytest.raises(ValidationError):
        ReviewCreate(booking_id=uuid4(), overall_rating=6)
    with pytest.raises(ValidationError, match="At least one review field"):
        ReviewUpdate()
    with pytest.raises(ValidationError, match="overall_rating cannot be cleared"):
        ReviewUpdate(overall_rating=None)
