import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.booking import Booking, BookingStatus, Payment, PaymentStatus
from app.services.booking_service import BookingService
from tests.test_config_and_schemas import build_settings


class RefundProvider:
    def __init__(self, refunds: list[dict], created_refund: dict | None = None) -> None:
        self.refunds = refunds
        self.created_refund = created_refund or {
            "id": "rfnd-new",
            "amount": 0,
            "status": "processed",
        }
        self.create_refund = AsyncMock(side_effect=self._create_refund)

    async def list_refunds(self, payment_id: str) -> list[dict]:
        return self.refunds

    async def _create_refund(
        self,
        payment_id: str,
        amount_paise: int,
        booking_id: uuid.UUID,
        *,
        request_id: str | None = None,
        refund_sequence: int = 0,
    ) -> dict:
        del request_id, refund_sequence
        self.created_refund["amount"] = amount_paise
        return self.created_refund


class FailingRefundProvider:
    async def list_refunds(self, payment_id: str) -> list[dict]:
        raise AppError("DEPENDENCY_UNAVAILABLE", "Refund provider unavailable.", 503)


class PartialRefundRemainderFailureProvider:
    def __init__(self) -> None:
        self.create_refund = AsyncMock(
            side_effect=AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Remaining refund rejected.",
                503,
                {"provider_status": 400},
            )
        )

    async def list_refunds(self, _payment_id: str) -> list[dict]:
        return [
            {"id": "rfnd-newest", "amount": 200, "status": "processed", "created_at": 2},
            {"id": "rfnd-oldest", "amount": 100, "status": "processed", "created_at": 1},
        ]


class BookingWithExpiringId:
    def __init__(self, booking_id: uuid.UUID) -> None:
        self._booking_id = booking_id
        self._id_read = False

    @property
    def id(self) -> uuid.UUID:
        if self._id_read:
            raise RuntimeError("Booking ID was reloaded after session rollback.")
        self._id_read = True
        return self._booking_id


def make_booking_and_payment() -> tuple[Booking, Payment]:
    booking_id = uuid.uuid4()
    booking = Booking(id=booking_id, status=BookingStatus.CANCELLATION_PENDING_REFUND)
    payment = Payment(
        id=uuid.uuid4(),
        booking_id=booking_id,
        provider_payment_id="pay-1",
        amount_paise=1000,
        status=PaymentStatus.CAPTURED,
    )
    return booking, payment


@pytest.mark.asyncio
async def test_refund_creates_only_the_remaining_amount_after_partial_refund() -> None:
    booking, payment = make_booking_and_payment()
    provider = RefundProvider([{"id": "rfnd-partial", "amount": 300, "status": "processed"}])
    service = BookingService(build_settings(), AsyncMock(), provider)
    session = AsyncMock(spec=AsyncSession)
    session.scalar.return_value = payment

    await service._refund_payment(session, booking, payment, "request-1")

    provider.create_refund.assert_awaited_once_with(
        "pay-1",
        700,
        booking.id,
        request_id="request-1",
        refund_sequence=1,
    )
    assert payment.status == PaymentStatus.REFUNDED
    assert payment.provider_refund_id == "rfnd-new"


@pytest.mark.asyncio
async def test_test_mode_refund_caps_each_provider_request_at_one_thousand_rupees() -> None:
    booking, payment = make_booking_and_payment()
    payment.amount_paise = 250000
    provider = RefundProvider([])
    service = BookingService(
        build_settings(
            payment_mode="test",
            razorpay_key_id="rzp_test_id",
            razorpay_key_secret="test-secret",
            razorpay_webhook_secret="test-webhook",
        ),
        AsyncMock(),
        provider,
    )
    session = AsyncMock(spec=AsyncSession)
    session.scalar.return_value = payment

    await service._refund_payment(session, booking, payment, "request-1")

    provider.create_refund.assert_awaited_once_with(
        "pay-1",
        100000,
        booking.id,
        request_id="request-1",
        refund_sequence=0,
    )
    assert payment.status == PaymentStatus.REFUND_PENDING


@pytest.mark.asyncio
async def test_refund_reuses_existing_pending_full_refund() -> None:
    booking, payment = make_booking_and_payment()
    provider = RefundProvider([{"id": "rfnd-pending", "amount": 1000, "status": "pending"}])
    service = BookingService(build_settings(), AsyncMock(), provider)
    session = AsyncMock(spec=AsyncSession)
    session.scalar.return_value = payment

    await service._refund_payment(session, booking, payment, "request-1")

    provider.create_refund.assert_not_awaited()
    assert payment.status == PaymentStatus.REFUND_PENDING
    assert payment.provider_refund_id == "rfnd-pending"


@pytest.mark.asyncio
async def test_refund_waits_for_existing_pending_partial_refund() -> None:
    booking, payment = make_booking_and_payment()
    provider = RefundProvider([{"id": "rfnd-pending-partial", "amount": 300, "status": "pending"}])
    service = BookingService(build_settings(), AsyncMock(), provider)
    session = AsyncMock(spec=AsyncSession)
    session.scalar.return_value = payment

    await service._refund_payment(session, booking, payment, "request-1")

    provider.create_refund.assert_not_awaited()
    assert payment.status == PaymentStatus.REFUND_PENDING
    assert payment.provider_refund_id == "rfnd-pending-partial"


@pytest.mark.asyncio
async def test_refund_preserves_existing_partial_when_remaining_request_fails() -> None:
    booking, payment = make_booking_and_payment()
    provider = PartialRefundRemainderFailureProvider()
    service = BookingService(build_settings(), AsyncMock(), provider)
    service._record_reconciliation_error = AsyncMock()
    session = AsyncMock(spec=AsyncSession)
    session.scalar.return_value = payment

    await service._refund_payment(session, booking, payment, "request-1")

    assert payment.status == PaymentStatus.REFUND_PENDING
    assert payment.provider_refund_id == "rfnd-newest"
    session.commit.assert_awaited_once()
    session.rollback.assert_not_awaited()
    provider.create_refund.assert_awaited_once_with(
        "pay-1",
        700,
        booking.id,
        request_id="request-1",
        refund_sequence=2,
    )
    service._record_reconciliation_error.assert_awaited_once_with(
        session,
        booking.id,
        "DEPENDENCY_UNAVAILABLE",
    )


@pytest.mark.asyncio
async def test_refund_provider_error_records_reconciliation_without_reloading_booking() -> None:
    booking_id = uuid.uuid4()
    booking = BookingWithExpiringId(booking_id)
    payment = Payment(
        id=uuid.uuid4(),
        booking_id=booking_id,
        provider_payment_id="pay-1",
        amount_paise=1000,
        status=PaymentStatus.CAPTURED,
    )
    service = BookingService(build_settings(), AsyncMock(), FailingRefundProvider())
    service._record_reconciliation_error = AsyncMock()
    session = AsyncMock(spec=AsyncSession)
    session.scalar.return_value = payment

    await service._refund_payment(session, booking, payment, "request-1")

    session.rollback.assert_awaited_once()
    service._record_reconciliation_error.assert_awaited_once_with(
        session,
        booking_id,
        "DEPENDENCY_UNAVAILABLE",
    )


class AmbiguousRefundProvider:
    def __init__(self) -> None:
        self.refunds: list[dict] = []
        self.create_refund = AsyncMock(side_effect=self._create_refund)

    async def list_refunds(self, _payment_id: str) -> list[dict]:
        del _payment_id
        return list(self.refunds)

    async def _create_refund(
        self,
        _payment_id: str,
        amount_paise: int,
        _booking_id: uuid.UUID,
        *,
        request_id: str | None = None,
        refund_sequence: int = 0,
    ) -> dict:
        del _payment_id, _booking_id, request_id, refund_sequence
        refund = {"id": "rfnd-ambiguous", "amount": amount_paise, "status": "pending"}
        self.refunds.append(refund)
        raise AppError("DEPENDENCY_UNAVAILABLE", "Refund response was lost.", 503)


@pytest.mark.asyncio
async def test_ambiguous_refund_response_is_reconciled_without_duplicate_refund() -> None:
    booking, payment = make_booking_and_payment()
    provider = AmbiguousRefundProvider()
    service = BookingService(build_settings(), AsyncMock(), provider)
    service._record_reconciliation_error = AsyncMock()
    session = AsyncMock(spec=AsyncSession)
    session.scalar.return_value = payment

    await service._refund_payment(session, booking, payment, "request-1")

    assert payment.status == PaymentStatus.CAPTURED
    assert provider.create_refund.await_count == 1
    service._record_reconciliation_error.assert_awaited_once_with(
        session,
        booking.id,
        "DEPENDENCY_UNAVAILABLE",
    )

    await service._refund_payment(session, booking, payment, "request-2")

    assert payment.status == PaymentStatus.REFUND_PENDING
    assert payment.provider_refund_id == "rfnd-ambiguous"
    assert provider.create_refund.await_count == 1

    provider.refunds[0]["status"] = "processed"
    await service._refund_payment(session, booking, payment, "request-3")

    assert payment.status == PaymentStatus.REFUNDED
    assert provider.create_refund.await_count == 1
    assert booking.status == BookingStatus.CANCELLATION_PENDING_REFUND


@pytest.mark.asyncio
async def test_late_capture_after_hold_expiry_releases_inventory_and_refunds_without_reviving(
    monkeypatch,
) -> None:
    booking_id = uuid.uuid4()
    booking = Booking(
        id=booking_id,
        status=BookingStatus.APPROVED_PENDING_PAYMENT,
        owner_responded_at=datetime.now(timezone.utc) - timedelta(hours=1),
    )
    payment = Payment(
        id=uuid.uuid4(),
        booking_id=booking_id,
        provider_order_id="order-late",
        amount_paise=100,
        status=PaymentStatus.PENDING,
    )

    class Repository:
        def __init__(self, _session) -> None:
            del _session

        async def get(self, requested_id, *, lock=False):
            del lock
            return booking if requested_id == booking_id else None

        async def payment_for_booking(self, requested_id, *, lock=False):
            del lock
            return payment if requested_id == booking_id else None

    monkeypatch.setattr("app.services.booking_service.BookingRepository", Repository)
    property_client = SimpleNamespace(
        confirm_hold=AsyncMock(side_effect=AppError("STATE_CONFLICT", "Hold expired.", 409)),
        release_hold=AsyncMock(),
    )

    class LateCaptureProvider:
        list_order_payments = AsyncMock(return_value=[{"id": "pay-late", "status": "captured"}])
        fetch_payment = AsyncMock(return_value={
            "id": "pay-late",
            "order_id": "order-late",
            "status": "captured",
            "amount": 100,
            "currency": "INR",
        })
        list_refunds = AsyncMock(return_value=[])
        create_refund = AsyncMock(return_value={
            "id": "refund-late",
            "amount": 100,
            "status": "processed",
        })

    provider = LateCaptureProvider()
    service = BookingService(build_settings(), property_client, provider)
    session = AsyncMock(spec=AsyncSession)
    session.scalar.return_value = payment

    await service.expire_stale_approval(session, booking_id, "request-late")

    assert booking.status == BookingStatus.EXPIRED
    assert payment.status == PaymentStatus.REFUNDED
    assert payment.failure_code == "LATE_CAPTURE"
    property_client.confirm_hold.assert_awaited()
    property_client.release_hold.assert_awaited_once()
    provider.create_refund.assert_awaited_once_with(
        "pay-late",
        100,
        booking_id,
        request_id="request-late",
        refund_sequence=0,
    )
