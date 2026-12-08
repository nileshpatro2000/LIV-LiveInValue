import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.errors import AppError
from app.models.complaint import Complaint, Review
from app.repositories.complaint_repository import ComplaintRepository
from app.schemas.complaint import AttachmentFinalizeRequest, ReviewCreate, ReviewUpdate
from app.security.auth import Principal
from app.services.complaint_service import ComplaintService


class FakeSession:
    def __init__(self):
        self.added = []

    def add(self, item):
        self.added.append(item)

    async def flush(self):
        for item in self.added:
            if getattr(item, "id", None) is None:
                item.id = uuid.uuid4()

    async def commit(self):
        return None

    async def refresh(self, item):
        now = datetime.now(timezone.utc)
        if getattr(item, "id", None) is None:
            item.id = uuid.uuid4()
        if getattr(item, "created_at", None) is None:
            item.created_at = now
        if getattr(item, "updated_at", None) is None:
            item.updated_at = now


def build_service(settings, *, booking=None, storage=None):
    return ComplaintService(
        settings,
        booking or SimpleNamespace(get_eligibility=None),
        SimpleNamespace(classify=None),
        storage or SimpleNamespace(
            get_object=None,
            create_signed_upload_url=None,
            create_signed_read_url=None,
        ),
    )


def test_finalize_attachment_verifies_path_type_and_object_metadata(settings, monkeypatch):
    complaint_id, tenant_id = uuid.uuid4(), uuid.uuid4()
    complaint = Complaint(
        id=complaint_id,
        tenant_id=tenant_id,
        owner_id=uuid.uuid4(),
        property_id=uuid.uuid4(),
        booking_id=uuid.uuid4(),
        title="Issue",
        description="Details",
        history=[],
        attachments=[],
    )
    storage_path = f"pending/complaints/{complaint_id}/{tenant_id}/{uuid.uuid4()}.pdf"
    storage = SimpleNamespace(
        get_object=AsyncMock(return_value={"metadata": {"size": 21, "mimetype": "application/pdf"}}),
        move_object=AsyncMock(),
        remove_objects=AsyncMock(),
    )
    service = build_service(settings, storage=storage)

    async def get_complaint(self, requested_id, lock=False):
        return complaint

    async def add_attachment(repository, attachment):
        attachment.id = uuid.uuid4()
        attachment.created_at = datetime.now(timezone.utc)

    monkeypatch.setattr(ComplaintRepository, "get_complaint", get_complaint)
    monkeypatch.setattr(ComplaintRepository, "add_attachment", add_attachment)
    result = asyncio.run(
        service.finalize_attachment(
            FakeSession(),
            Principal(tenant_id, "TENANT"),
            complaint_id,
            AttachmentFinalizeRequest(
                storage_path=storage_path,
                file_name="damage.pdf",
                content_type="application/pdf",
                file_size_bytes=21,
            ),
        )
    )
    assert result["file_name"] == "damage.pdf"
    assert result["content_type"] == "application/pdf"
    storage.move_object.assert_awaited_once()

    storage.get_object.return_value = {"metadata": {"size": 20, "mimetype": "application/pdf"}}
    with pytest.raises(AppError, match="metadata does not match"):
        asyncio.run(
            service.finalize_attachment(
                FakeSession(),
                Principal(tenant_id, "TENANT"),
                complaint_id,
                AttachmentFinalizeRequest(
                    storage_path=storage_path,
                    file_name="damage.pdf",
                    content_type="application/pdf",
                    file_size_bytes=21,
                ),
            )
        )


def test_attachment_path_cannot_be_finalized_by_another_user(settings, monkeypatch):
    complaint_id, tenant_id, other_user = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    complaint = Complaint(
        id=complaint_id,
        tenant_id=tenant_id,
        owner_id=other_user,
        property_id=uuid.uuid4(),
        booking_id=uuid.uuid4(),
        title="Issue",
        description="Details",
    )
    storage = SimpleNamespace(get_object=None)
    service = build_service(settings, storage=storage)

    async def get_complaint(self, requested_id, lock=False):
        return complaint

    monkeypatch.setattr(ComplaintRepository, "get_complaint", get_complaint)
    with pytest.raises(AppError) as error:
        asyncio.run(
            service.finalize_attachment(
                FakeSession(),
                Principal(other_user, "OWNER"),
                complaint_id,
                AttachmentFinalizeRequest(
                    storage_path=f"pending/complaints/{complaint_id}/{tenant_id}/{uuid.uuid4()}.pdf",
                    file_name="damage.pdf",
                    content_type="application/pdf",
                    file_size_bytes=21,
                ),
            )
        )
    assert error.value.code == "FORBIDDEN"


def test_attachment_finalize_is_idempotent_after_a_completed_move(settings, monkeypatch):
    complaint_id, tenant_id = uuid.uuid4(), uuid.uuid4()
    filename = f"{uuid.uuid4()}.pdf"
    source_path = f"pending/complaints/{complaint_id}/{tenant_id}/{filename}"
    final_path = f"complaints/{complaint_id}/{tenant_id}/{filename}"
    complaint = Complaint(
        id=complaint_id,
        tenant_id=tenant_id,
        owner_id=uuid.uuid4(),
        property_id=uuid.uuid4(),
        booking_id=uuid.uuid4(),
        title="Issue",
        description="Details",
    )
    existing = SimpleNamespace(
        id=uuid.uuid4(),
        complaint_id=complaint_id,
        uploaded_by=tenant_id,
        storage_path=final_path,
        file_name="damage.pdf",
        content_type="application/pdf",
        file_size_bytes=21,
        created_at=datetime.now(timezone.utc),
    )
    storage = SimpleNamespace(
        get_object=AsyncMock(side_effect=[None, {"metadata": {"size": 21, "mimetype": "application/pdf"}}]),
        move_object=AsyncMock(),
        remove_objects=AsyncMock(),
    )
    service = build_service(settings, storage=storage)

    async def get_complaint(self, requested_id, lock=False):
        return complaint

    async def get_attachment(self, requested_path):
        assert requested_path == final_path
        return existing

    monkeypatch.setattr(ComplaintRepository, "get_complaint", get_complaint)
    monkeypatch.setattr(ComplaintRepository, "get_attachment_by_path", get_attachment)
    result = asyncio.run(
        service.finalize_attachment(
            FakeSession(),
            Principal(tenant_id, "TENANT"),
            complaint_id,
            AttachmentFinalizeRequest(
                storage_path=source_path,
                file_name="damage.pdf",
                content_type="application/pdf",
                file_size_bytes=21,
            ),
        )
    )
    assert result["id"] == existing.id
    storage.move_object.assert_not_awaited()


def test_review_requires_completed_booking_and_derives_property(settings):
    tenant_id, booking_id, property_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    booking = SimpleNamespace(
        get_eligibility=AsyncMock(
            return_value={
                "booking_id": str(booking_id),
                "status": "COMPLETED",
                "tenant_id": str(tenant_id),
                "owner_id": str(uuid.uuid4()),
                "property_id": str(property_id),
                "eligible": False,
            }
        )
    )
    service = build_service(settings, booking=booking)
    session = FakeSession()
    review = asyncio.run(
        service.create_review(
            session,
            Principal(tenant_id, "TENANT"),
            ReviewCreate(booking_id=booking_id, overall_rating=5, comment="Great"),
            "request-1",
        )
    )
    assert review.tenant_id == tenant_id
    assert review.property_id == property_id
    assert review.booking_id == booking_id

    booking.get_eligibility.return_value = {
        "booking_id": str(booking_id),
        "status": "ACTIVE",
        "tenant_id": str(tenant_id),
        "owner_id": str(uuid.uuid4()),
        "property_id": str(property_id),
        "eligible": True,
    }
    with pytest.raises(AppError) as error:
        asyncio.run(
            service.create_review(
                FakeSession(),
                Principal(tenant_id, "TENANT"),
                ReviewCreate(booking_id=booking_id, overall_rating=4),
                "request-2",
            )
        )
    assert error.value.code == "STATE_CONFLICT"


def test_review_edit_is_tenant_scoped_and_limited_to_seven_days(settings, monkeypatch):
    tenant_id = uuid.uuid4()
    review = Review(
        id=uuid.uuid4(),
        booking_id=uuid.uuid4(),
        tenant_id=tenant_id,
        property_id=uuid.uuid4(),
        overall_rating=3,
        created_at=datetime.now(timezone.utc) - timedelta(days=6),
    )

    async def get_review(self, review_id, lock=False):
        return review

    monkeypatch.setattr(ComplaintRepository, "get_review", get_review)
    service = build_service(settings)
    updated = asyncio.run(
        service.update_review(
            FakeSession(),
            Principal(tenant_id, "TENANT"),
            review.id,
            ReviewUpdate(overall_rating=5, comment="Updated"),
        )
    )
    assert updated.overall_rating == 5
    assert updated.comment == "Updated"

    review.created_at = datetime.now(timezone.utc) - timedelta(days=8)
    with pytest.raises(AppError) as error:
        asyncio.run(
            service.update_review(
                FakeSession(),
                Principal(tenant_id, "TENANT"),
                review.id,
                ReviewUpdate(overall_rating=4),
            )
        )
    assert error.value.code == "STATE_CONFLICT"


def test_review_lookup_by_booking_is_tenant_scoped(settings, monkeypatch):
    tenant_id, booking_id = uuid.uuid4(), uuid.uuid4()
    review = SimpleNamespace(tenant_id=tenant_id)

    async def get_review_by_booking(self, requested_booking_id):
        return review if requested_booking_id == booking_id else None

    monkeypatch.setattr(ComplaintRepository, "get_review_by_booking", get_review_by_booking)
    service = build_service(settings)

    found = asyncio.run(
        service.get_review_for_booking(
            FakeSession(),
            Principal(tenant_id, "TENANT"),
            booking_id,
        )
    )
    assert found is review

    with pytest.raises(AppError) as error:
        asyncio.run(
            service.get_review_for_booking(
                FakeSession(),
                Principal(uuid.uuid4(), "TENANT"),
                booking_id,
            )
        )
    assert error.value.code == "NOT_FOUND"
    assert asyncio.run(
        service.get_review_for_booking(
            FakeSession(),
            Principal(tenant_id, "TENANT"),
            uuid.uuid4(),
        )
    ) is None


def test_cleanup_removes_only_expired_unfinalized_complaint_uploads(settings, monkeypatch):
    now = datetime.now(timezone.utc)
    expired_path = f"pending/complaints/{uuid.uuid4()}/{uuid.uuid4()}/{uuid.uuid4()}.pdf"
    known_path = f"pending/complaints/{uuid.uuid4()}/{uuid.uuid4()}/{uuid.uuid4()}.pdf"
    recent_path = f"pending/complaints/{uuid.uuid4()}/{uuid.uuid4()}/{uuid.uuid4()}.pdf"
    outside_path = f"pending/other/{uuid.uuid4()}.pdf"
    pending = [
        (expired_path, now - timedelta(hours=settings.unfinalized_upload_retention_hours + 1)),
        (known_path, now - timedelta(hours=settings.unfinalized_upload_retention_hours + 1)),
        (recent_path, now),
        (outside_path, now - timedelta(hours=settings.unfinalized_upload_retention_hours + 1)),
    ]
    storage = SimpleNamespace(
        list_pending_objects=AsyncMock(return_value=pending),
        remove_objects=AsyncMock(),
    )
    service = build_service(settings, storage=storage)

    async def known_attachment_paths(_repository, paths):
        del _repository
        assert paths == [expired_path, known_path]
        return {known_path}

    monkeypatch.setattr(ComplaintRepository, "known_attachment_paths", known_attachment_paths)
    removed = asyncio.run(service.cleanup_unfinalized_attachments(FakeSession(), 20))

    assert removed == 1
    storage.list_pending_objects.assert_awaited_once_with(20)
    storage.remove_objects.assert_awaited_once_with([expired_path])


def test_cleanup_surfaces_storage_list_failures(settings):
    storage = SimpleNamespace(
        list_pending_objects=AsyncMock(
            side_effect=AppError("DEPENDENCY_UNAVAILABLE", "Storage unavailable.", 503)
        ),
        remove_objects=AsyncMock(),
    )
    service = build_service(settings, storage=storage)

    with pytest.raises(AppError) as error:
        asyncio.run(service.cleanup_unfinalized_attachments(FakeSession(), 20))

    assert error.value.code == "DEPENDENCY_UNAVAILABLE"
    storage.remove_objects.assert_not_awaited()
