import asyncio
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.errors import AppError
from app.models.complaint import (
    ClassificationStatus,
    Complaint,
    ComplaintCategory,
    ComplaintPriority,
    ComplaintStatus,
    ComplaintStatusHistory,
    SentimentLabel,
)
from app.repositories.complaint_repository import ComplaintRepository
from app.schemas.complaint import ClassificationResult, ComplaintCreate
from app.security.auth import Principal
from app.services.complaint_service import ComplaintService


class FakeSession:
    def __init__(self):
        self.added = []
        self.commits = 0

    def add(self, item):
        self.added.append(item)

    async def flush(self):
        for item in self.added:
            if getattr(item, "id", None) is None:
                item.id = uuid.uuid4()

    async def commit(self):
        self.commits += 1


def service(settings, booking=None, intelligence=None, storage=None):
    return ComplaintService(
        settings,
        booking or SimpleNamespace(get_eligibility=AsyncMock()),
        intelligence or SimpleNamespace(classify=AsyncMock()),
        storage or SimpleNamespace(create_signed_read_url=AsyncMock(return_value="https://signed.test/file")),
    )


def test_creation_derives_booking_parties_and_saves_before_classifier(settings, monkeypatch):
    tenant_id, booking_id = uuid.uuid4(), uuid.uuid4()
    saved = []

    async def eligibility(*args):
        return {
            "booking_id": str(booking_id),
            "tenant_id": str(tenant_id),
            "owner_id": str(uuid.uuid4()),
            "property_id": str(uuid.uuid4()),
            "room_id": str(uuid.uuid4()),
            "status": "ACTIVE",
            "eligible": True,
        }

    async def add_complaint(repo, complaint):
        complaint.id = uuid.uuid4()
        complaint.classification_attempts = 0
        complaint.created_at = datetime.now(timezone.utc)
        complaint.updated_at = complaint.created_at
        complaint.history = []
        complaint.attachments = []
        saved.append(complaint)

    async def get_complaint(self, principal, complaint_id):
        return {"id": complaint_id, "classification_status": saved[0].classification_status}

    intelligence = SimpleNamespace(
        classify=AsyncMock(
            return_value=ClassificationResult(
                complaint_id=uuid.uuid4(),
                predicted_category="WATER",
                category_confidence=0.93,
                predicted_sentiment="NEGATIVE",
                sentiment_score=-0.7,
                predicted_priority="HIGH",
                model_version="fake-v1",
            )
        )
    )
    async def classify_correct_id(complaint_id, *args):
        return ClassificationResult(
            complaint_id=complaint_id,
            predicted_category=ComplaintCategory.WATER,
            category_confidence=0.93,
            predicted_sentiment=SentimentLabel.NEGATIVE,
            sentiment_score=-0.7,
            predicted_priority=ComplaintPriority.HIGH,
            model_version="fake-v1",
        )
    intelligence.classify = AsyncMock(side_effect=classify_correct_id)
    subject = service(
        settings,
        booking=SimpleNamespace(get_eligibility=AsyncMock(side_effect=eligibility)),
        intelligence=intelligence,
    )
    monkeypatch.setattr(ComplaintRepository, "add_complaint", add_complaint)
    monkeypatch.setattr(subject, "get_complaint", get_complaint)
    session = FakeSession()
    result = asyncio.run(
        subject.create_complaint(
            session,
            Principal(tenant_id, "TENANT"),
            ComplaintCreate(booking_id=booking_id, title="Leak", description="Water is leaking"),
            "req-1",
        )
    )
    complaint = saved[0]
    assert complaint.tenant_id == tenant_id
    assert complaint.status == ComplaintStatus.OPEN
    assert complaint.classification_status == ClassificationStatus.COMPLETED
    assert complaint.predicted_category == ComplaintCategory.WATER
    assert complaint.category is None
    assert complaint.predicted_priority == ComplaintPriority.HIGH
    assert session.commits == 2
    assert result["classification_status"] == ClassificationStatus.COMPLETED


def test_creation_rejects_non_active_booking(settings):
    booking = SimpleNamespace(
        get_eligibility=AsyncMock(
            return_value={
                "booking_id": str(uuid.uuid4()),
                "tenant_id": str(uuid.uuid4()),
                "owner_id": str(uuid.uuid4()),
                "property_id": str(uuid.uuid4()),
                "room_id": str(uuid.uuid4()),
                "status": "CONFIRMED",
                "eligible": False,
            }
        )
    )
    subject = service(settings, booking=booking)
    payload = ComplaintCreate(booking_id=uuid.uuid4(), title="Issue", description="Details")
    booking.get_eligibility.return_value["booking_id"] = str(payload.booking_id)
    booking.get_eligibility.return_value["tenant_id"] = str(uuid.uuid4())
    with pytest.raises(AppError) as error:
        asyncio.run(
            subject.create_complaint(
                FakeSession(),
                Principal(uuid.UUID(booking.get_eligibility.return_value["tenant_id"]), "TENANT"),
                payload,
                "req-1",
            )
        )
    assert error.value.code == "STATE_CONFLICT"


def test_classifier_failure_is_bounded_and_persisted_without_failing_creation(settings):
    complaint = Complaint(
        id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        owner_id=uuid.uuid4(),
        property_id=uuid.uuid4(),
        booking_id=uuid.uuid4(),
        title="Issue",
        description="Details",
        classification_status=ClassificationStatus.PENDING,
        classification_attempts=0,
    )
    intelligence = SimpleNamespace(
        classify=AsyncMock(side_effect=AppError("DEPENDENCY_UNAVAILABLE", "Unavailable", 503))
    )
    subject = service(settings, intelligence=intelligence)
    session = FakeSession()
    asyncio.run(subject._classify(session, complaint, "req-2"))
    assert intelligence.classify.await_count == 2
    assert complaint.classification_status == ClassificationStatus.FAILED
    assert complaint.classification_error_code == "DEPENDENCY_UNAVAILABLE"
    assert complaint.classification_attempts == 2
    assert session.commits == 2


def test_lifecycle_enforces_order_and_records_each_transition(settings, monkeypatch):
    tenant_id, owner_id, complaint_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    complaint = Complaint(
        id=complaint_id,
        tenant_id=tenant_id,
        owner_id=owner_id,
        property_id=uuid.uuid4(),
        booking_id=uuid.uuid4(),
        title="Issue",
        description="Details",
        status=ComplaintStatus.OPEN,
        history=[],
        attachments=[],
    )
    async def get_complaint(self, requested_id, lock=False):
        return complaint if requested_id == complaint_id else None
    async def serializable(self, principal, requested_id):
        return {"status": complaint.status}

    monkeypatch.setattr(ComplaintRepository, "get_complaint", get_complaint)
    subject = service(settings)
    monkeypatch.setattr(subject, "get_complaint", serializable)
    session = FakeSession()

    async def run():
        with pytest.raises(AppError) as error:
            await subject.transition(session, Principal(owner_id, "OWNER"), complaint_id, "start", None)
        assert error.value.code == "STATE_CONFLICT"
        with pytest.raises(AppError) as error:
            await subject.transition(session, Principal(uuid.uuid4(), "OWNER"), complaint_id, "acknowledge", None)
        assert error.value.code == "FORBIDDEN"
        await subject.transition(session, Principal(owner_id, "OWNER"), complaint_id, "acknowledge", "Seen")
        await subject.transition(session, Principal(owner_id, "OWNER"), complaint_id, "start", "Started")
        await subject.transition(session, Principal(owner_id, "OWNER"), complaint_id, "resolve", "Fixed")
        await subject.transition(session, Principal(tenant_id, "TENANT"), complaint_id, "reopen", "Still broken")
        await subject.transition(session, Principal(owner_id, "OWNER"), complaint_id, "resolve", "Fixed again")
        await subject.transition(session, Principal(tenant_id, "TENANT"), complaint_id, "confirm", "Confirmed")
        assert complaint.status == ComplaintStatus.USER_CONFIRMED
        assert complaint.user_confirmed_at is not None
        assert complaint.resolution_note == "Fixed again"
        history = [item for item in session.added if isinstance(item, ComplaintStatusHistory)]
        assert [item.to_status for item in history] == [
            ComplaintStatus.ACKNOWLEDGED,
            ComplaintStatus.IN_PROGRESS,
            ComplaintStatus.RESOLVED,
            ComplaintStatus.IN_PROGRESS,
            ComplaintStatus.RESOLVED,
            ComplaintStatus.USER_CONFIRMED,
        ]

    asyncio.run(run())


def test_admin_transition_requires_and_persists_audit_reason(settings, monkeypatch):
    complaint = Complaint(
        id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        owner_id=uuid.uuid4(),
        property_id=uuid.uuid4(),
        booking_id=uuid.uuid4(),
        title="Issue",
        description="Details",
        status=ComplaintStatus.OPEN,
        history=[],
        attachments=[],
    )
    async def get_complaint(self, complaint_id, lock=False):
        return complaint
    async def get_result(self, principal, complaint_id):
        return {"status": complaint.status}

    monkeypatch.setattr(ComplaintRepository, "get_complaint", get_complaint)
    subject = service(settings)
    monkeypatch.setattr(subject, "get_complaint", get_result)
    admin = Principal(uuid.uuid4(), "ADMIN")
    session = FakeSession()
    with pytest.raises(AppError, match="audit_reason"):
        asyncio.run(subject.transition(session, admin, complaint.id, "acknowledge", None))
    asyncio.run(subject.transition(session, admin, complaint.id, "acknowledge", None, "Operator override"))
    history = next(item for item in session.added if isinstance(item, ComplaintStatusHistory))
    assert history.note == "Operator override"
