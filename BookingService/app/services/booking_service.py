import json
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.db.transaction import atomic
from app.integrations.property_client import PropertyClient
from app.integrations.razorpay_client import RazorpayClient
from app.models.booking import (
    Booking,
    BookingStatus,
    BookingStatusHistory,
    Payment,
    PaymentEvent,
    PaymentStatus,
)
from app.repositories.booking_repository import BookingRepository
from app.schemas.booking import BookingCreate
from app.security.auth import Principal
from app.services.idempotency import execute_idempotently

logger = logging.getLogger(__name__)
TERMINAL_BOOKING_STATES = {
    BookingStatus.CANCELLED,
    BookingStatus.EXPIRED,
    BookingStatus.REJECTED,
    BookingStatus.COMPLETED,
}
MAX_TEST_REFUND_REQUEST_PAISE = 100_000


def _refund_created_at(refund: dict[str, Any]) -> int:
    try:
        return int(refund.get("created_at", 0) or 0)
    except (TypeError, ValueError):
        return 0


class BookingService:
    def __init__(
        self,
        settings: Settings,
        property_client: PropertyClient,
        payment_provider: RazorpayClient,
    ) -> None:
        self.settings = settings
        self.property = property_client
        self.provider = payment_provider

    async def create_booking(
        self,
        session: AsyncSession,
        principal: Principal,
        payload: BookingCreate,
        request_id: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        async def create() -> dict[str, Any]:
            snapshot = await self.property.booking_snapshot(payload.room_id, request_id)
            self._validate_snapshot(snapshot, payload)
            try:
                prices = {
                    "monthly_rent_paise": int(snapshot["monthly_rent_paise"]),
                    "booking_deposit_paise": int(snapshot["booking_deposit_paise"]),
                    "security_deposit_paise": int(snapshot["security_deposit_paise"]),
                }
            except (KeyError, TypeError, ValueError) as exc:
                raise AppError(
                    "DEPENDENCY_UNAVAILABLE",
                    "Property Service returned invalid booking prices.",
                    503,
                ) from exc
            if (
                prices["monthly_rent_paise"] <= 0
                or prices["booking_deposit_paise"] < 0
                or prices["security_deposit_paise"] < 0
                or any(
                    price > 9_223_372_036_854_775_807 // payload.beds_requested
                    for price in prices.values()
                )
            ):
                raise AppError(
                    "DEPENDENCY_UNAVAILABLE",
                    "Property Service returned invalid booking prices.",
                    503,
                )
            now = datetime.now(timezone.utc)
            booking = Booking(
                tenant_id=principal.user_id,
                owner_id=uuid.UUID(str(snapshot["owner_id"])),
                property_id=uuid.UUID(str(snapshot["property_id"])),
                room_id=payload.room_id,
                beds_requested=payload.beds_requested,
                status=BookingStatus.REQUESTED,
                move_in_date=payload.move_in_date,
                expected_move_out_date=payload.expected_move_out_date,
                monthly_rent_per_bed_paise=prices["monthly_rent_paise"],
                total_monthly_rent_paise=prices["monthly_rent_paise"] * payload.beds_requested,
                booking_deposit_per_bed_paise=prices["booking_deposit_paise"],
                total_booking_deposit_paise=prices["booking_deposit_paise"] * payload.beds_requested,
                security_deposit_per_bed_paise=prices["security_deposit_paise"],
                total_security_deposit_paise=prices["security_deposit_paise"] * payload.beds_requested,
                tenant_message=payload.tenant_message,
                requested_at=now,
                created_at=now,
                updated_at=now,
            )
            session.add(booking)
            await session.flush()
            self._add_history(session, booking, None, BookingStatus.REQUESTED, principal, "Booking requested.")
            return await self._read(session, booking)

        return await execute_idempotently(
            session,
            scope="booking:create",
            key=idempotency_key,
            payload={
                "tenant_id": str(principal.user_id),
                "body": payload.model_dump(mode="json"),
            },
            operation=create,
        )

    async def get_booking(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        principal: Principal,
    ) -> dict[str, Any]:
        booking = await BookingRepository(session).get(booking_id)
        if booking is None:
            raise self._not_found()
        self._require_participant_or_admin(booking, principal)
        return await self._read(session, booking)

    async def list_bookings(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        status: BookingStatus | None,
        page: int,
        page_size: int,
        owner_queue: bool = False,
        admin_only: bool = False,
    ) -> dict[str, Any]:
        if owner_queue and principal.role != "OWNER":
            raise AppError("FORBIDDEN", "Owner role is required.", 403)
        if admin_only and principal.role != "ADMIN":
            raise AppError("FORBIDDEN", "Admin role is required.", 403)
        rows, total = await BookingRepository(session).list_for_principal(
            user_id=principal.user_id,
            role=principal.role,
            status=status,
            page=page,
            page_size=page_size,
        )
        items = [await self._read(session, booking) for booking in rows]
        return {
            "items": items,
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size,
        }

    async def approve(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        principal: Principal,
        note: str | None,
        request_id: str,
    ) -> dict[str, Any]:
        async with atomic(session):
            repo = BookingRepository(session)
            booking = await repo.get(booking_id, lock=True)
            self._require_owner(booking, principal)
            self._require_status(booking, BookingStatus.REQUESTED)
            expires_at = datetime.now(timezone.utc) + timedelta(seconds=self.settings.reservation_hold_seconds)
            await self.property.create_hold(
                booking.room_id,
                booking_id=booking.id,
                tenant_id=booking.tenant_id,
                beds=booking.beds_requested,
                expires_at=expires_at,
                request_id=request_id,
            )
            old_status = booking.status
            booking.status = BookingStatus.APPROVED_PENDING_PAYMENT
            booking.owner_response_note = note
            booking.owner_responded_at = datetime.now(timezone.utc)
            booking.updated_at = booking.owner_responded_at
            self._add_history(session, booking, old_status, booking.status, principal, note or "Booking approved.")
            await session.flush()
        return await self._read(session, booking)

    async def reject(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        principal: Principal,
        reason: str,
    ) -> dict[str, Any]:
        async with atomic(session):
            booking = await BookingRepository(session).get(booking_id, lock=True)
            self._require_owner(booking, principal)
            self._require_status(booking, BookingStatus.REQUESTED)
            old_status = booking.status
            booking.status = BookingStatus.REJECTED
            booking.owner_response_note = reason
            booking.owner_responded_at = datetime.now(timezone.utc)
            booking.updated_at = booking.owner_responded_at
            self._add_history(session, booking, old_status, booking.status, principal, reason)
            await session.flush()
        return await self._read(session, booking)

    async def create_payment_order(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        principal: Principal,
    ) -> dict[str, Any]:
        async with atomic(session):
            repo = BookingRepository(session)
            booking = await repo.get(booking_id, lock=True)
            if booking is None:
                raise self._not_found()
            if booking.tenant_id != principal.user_id or principal.role != "TENANT":
                raise AppError("FORBIDDEN", "Only the booking tenant can create its payment order.", 403)
            if booking.status != BookingStatus.APPROVED_PENDING_PAYMENT:
                raise AppError("STATE_CONFLICT", "Payment order is available only for an approved booking.", 409)
            if (
                booking.owner_responded_at is not None
                and datetime.now(timezone.utc)
                >= booking.owner_responded_at + timedelta(seconds=self.settings.reservation_hold_seconds)
            ):
                raise AppError("STATE_CONFLICT", "The inventory hold has expired.", 409)
            payment = await repo.payment_for_booking(booking.id, lock=True)
            if payment is None:
                receipt = booking.id.hex[:40]
                provider_order = await self.provider.find_order_by_receipt(receipt)
                if provider_order is None:
                    provider_order = await self.provider.create_order(
                        booking.id,
                        booking.total_booking_deposit_paise,
                    )
                try:
                    provider_amount = int(provider_order.get("amount", -1))
                except (TypeError, ValueError) as exc:
                    raise AppError(
                        "DEPENDENCY_UNAVAILABLE",
                        "Payment provider returned an invalid order.",
                        503,
                    ) from exc
                if (
                    provider_amount != booking.total_booking_deposit_paise
                    or provider_order.get("currency") != "INR"
                    or not provider_order.get("id")
                ):
                    raise AppError("DEPENDENCY_UNAVAILABLE", "Payment provider returned an invalid order.", 503)
                payment = Payment(
                    booking_id=booking.id,
                    provider="RAZORPAY",
                    provider_order_id=str(provider_order["id"]),
                    amount_paise=booking.total_booking_deposit_paise,
                    currency="INR",
                    status=PaymentStatus.CREATED,
                )
                session.add(payment)
                await session.flush()
            elif payment.amount_paise != booking.total_booking_deposit_paise:
                raise AppError("STATE_CONFLICT", "Stored payment amount does not match the booking snapshot.", 409)
            result = {
                "booking_id": str(booking.id),
                "payment_id": str(payment.id),
                "provider_order_id": payment.provider_order_id,
                "amount_paise": payment.amount_paise,
                "currency": payment.currency,
                "key_id": self.settings.razorpay_key_id or "rzp_test_mock",
                "checkout_prefill": {},
            }
        return result

    async def verify_payment(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        booking_id: uuid.UUID,
        order_id: str,
        payment_id: str,
        signature: str,
        request_id: str,
    ) -> dict[str, Any]:
        repo = BookingRepository(session)
        booking = await repo.get(booking_id)
        payment = await repo.payment_for_booking(booking_id)
        if booking is None or payment is None:
            raise self._not_found()
        if booking.tenant_id != principal.user_id or principal.role != "TENANT":
            raise AppError("FORBIDDEN", "Only the booking tenant can verify its payment.", 403)
        if payment.provider_order_id != order_id:
            raise AppError("PAYMENT_SIGNATURE_INVALID", "Payment order does not match this booking.", 400)
        if not self.provider.verify_checkout_signature(order_id, payment_id, signature):
            raise AppError("PAYMENT_SIGNATURE_INVALID", "Payment signature is invalid.", 400)
        provider_payment = await self.provider.fetch_payment(payment_id)
        provider_amount = self._provider_amount(provider_payment, payment.amount_paise)
        if (
            provider_payment.get("id") != payment_id
            or provider_payment.get("order_id", order_id) != order_id
            or provider_amount != payment.amount_paise
            or provider_payment.get("currency", "INR") != "INR"
        ):
            raise AppError("PAYMENT_SIGNATURE_INVALID", "Provider payment does not match the order.", 400)
        return await self._process_verified_payment(
            session,
            order_id=order_id,
            payment_id=payment_id,
            provider_payment=provider_payment,
            request_id=request_id,
            event_type="checkout.verify",
        )

    async def handle_webhook(
        self,
        session: AsyncSession,
        raw_body: bytes,
        signature: str,
        event_id: str | None,
        request_id: str,
    ) -> dict[str, Any]:
        if not self.provider.verify_webhook_signature(raw_body, signature):
            raise AppError("PAYMENT_SIGNATURE_INVALID", "Webhook signature is invalid.", 400)
        try:
            payload = json.loads(raw_body)
            event_type = payload["event"]
            entity = payload["payload"]["payment"]["entity"]
            order_id = entity.get("order_id")
            payment_id = entity.get("id")
        except (ValueError, KeyError, TypeError) as exc:
            raise AppError("VALIDATION_ERROR", "Webhook payload is invalid.", 400) from exc
        if not isinstance(order_id, str) or not isinstance(payment_id, str):
            raise AppError("VALIDATION_ERROR", "Webhook payment identifiers are missing.", 400)
        provider_event_id = event_id or payload.get("id")
        if not isinstance(provider_event_id, str) or not provider_event_id:
            raise AppError("VALIDATION_ERROR", "Webhook event ID is required.", 400)

        async with atomic(session):
            payment = await session.scalar(
                select(Payment).where(Payment.provider_order_id == order_id).with_for_update()
            )
            if payment is None:
                raise AppError("NOT_FOUND", "Payment order was not found.", 404)
            redacted = {
                "event": event_type,
                "order_id": order_id,
                "payment_id": payment_id,
                "status": entity.get("status"),
                "amount": entity.get("amount"),
                "currency": entity.get("currency"),
            }
            inserted = await session.scalar(
                insert(PaymentEvent)
                .values(
                    payment_id=payment.id,
                    provider_event_id=provider_event_id,
                    event_type=str(event_type)[:80],
                    payload_redacted=redacted,
                    signature_verified=True,
                )
                .on_conflict_do_nothing(index_elements=[PaymentEvent.provider_event_id])
                .returning(PaymentEvent.id)
            )
            if inserted is None:
                existing_event = await session.scalar(
                    select(PaymentEvent)
                    .where(PaymentEvent.provider_event_id == provider_event_id)
                    .with_for_update()
                )
                if existing_event is not None and existing_event.processed_at is not None:
                    return {"received": True, "duplicate": True}

        if event_type in {"payment.captured", "order.paid"}:
            provider_payment = await self.provider.fetch_payment(payment_id)
            result = await self._process_verified_payment(
                session,
                order_id=order_id,
                payment_id=payment_id,
                provider_payment=provider_payment,
                request_id=request_id,
                event_type=str(event_type),
            )
        elif event_type == "payment.failed":
            async with atomic(session):
                payment = await session.scalar(
                    select(Payment).where(Payment.provider_order_id == order_id).with_for_update()
                )
                booking = await BookingRepository(session).get(payment.booking_id, lock=True)
                if payment.status not in {PaymentStatus.CAPTURED, PaymentStatus.REFUNDED}:
                    payment.status = PaymentStatus.FAILED
                    payment.failure_code = str(entity.get("error_code") or "PAYMENT_FAILED")[:100]
                    payment.failure_description = "Provider reported payment failure."
                    payment.updated_at = datetime.now(timezone.utc)
                result = {"received": True, "booking_status": booking.status.value}
        else:
            result = {"received": True, "ignored": True}
        async with atomic(session):
            event = await session.scalar(
                select(PaymentEvent)
                .where(PaymentEvent.provider_event_id == provider_event_id)
                .with_for_update()
            )
            if event:
                event.processed_at = datetime.now(timezone.utc)
        return result

    async def move_in(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        principal: Principal,
        moved_in_at: datetime | None,
        request_id: str,
    ) -> dict[str, Any]:
        async with atomic(session):
            booking = await BookingRepository(session).get(booking_id, lock=True)
            self._require_owner_or_admin(booking, principal)
            self._require_status(booking, BookingStatus.CONFIRMED)
            await self.property.convert_occupancy(booking.id, booking.move_in_date, request_id)
            old_status = booking.status
            booking.status = BookingStatus.ACTIVE
            booking.moved_in_at = moved_in_at or datetime.now(timezone.utc)
            booking.updated_at = datetime.now(timezone.utc)
            self._add_history(session, booking, old_status, booking.status, principal, "Move-in recorded.")
            await session.flush()
        return await self._read(session, booking)

    async def complete(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        principal: Principal,
        completed_at: datetime | None,
        request_id: str,
    ) -> dict[str, Any]:
        async with atomic(session):
            booking = await BookingRepository(session).get(booking_id, lock=True)
            self._require_owner_or_admin(booking, principal)
            self._require_status(booking, BookingStatus.ACTIVE)
            await self.property.release_occupancy(
                booking.id, "Booking checkout completed.", request_id
            )
            old_status = booking.status
            booking.status = BookingStatus.COMPLETED
            booking.completed_at = completed_at or datetime.now(timezone.utc)
            booking.updated_at = datetime.now(timezone.utc)
            self._add_history(session, booking, old_status, booking.status, principal, "Checkout recorded.")
            await session.flush()
        return await self._read(session, booking)

    async def cancel(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        principal: Principal,
        reason: str | None,
        request_id: str,
    ) -> dict[str, Any]:
        booking = await BookingRepository(session).get(booking_id)
        if booking is None:
            raise self._not_found()
        self._require_participant_or_admin(booking, principal)
        payment = await BookingRepository(session).payment_for_booking(booking_id)

        if booking.status == BookingStatus.REQUESTED:
            async with atomic(session):
                booking = await BookingRepository(session).get(booking_id, lock=True)
                self._require_status(booking, BookingStatus.REQUESTED)
                self._transition(
                    session, booking, BookingStatus.CANCELLED, principal,
                    reason or "Booking cancelled before approval.",
                )
                booking.cancellation_reason = reason
                booking.cancelled_at = datetime.now(timezone.utc)
            return await self._read(session, booking)

        if booking.status == BookingStatus.APPROVED_PENDING_PAYMENT:
            if payment and payment.provider_order_id:
                try:
                    order_payments = await self.provider.list_order_payments(payment.provider_order_id)
                except AppError:
                    await self._mark_cancel_pending(session, booking_id, principal, reason)
                    return await self.get_booking(session, booking_id, principal)
                captured = next(
                    (item for item in order_payments if item.get("status") == "captured"),
                    None,
                )
                if captured:
                    captured_id = captured.get("id")
                    if not isinstance(captured_id, str) or not captured_id:
                        await self._mark_cancel_pending(session, booking_id, principal, reason)
                        await self._record_reconciliation_error(
                            session,
                            booking_id,
                            "PROVIDER_PAYMENT_ID_MISSING",
                        )
                        return await self.get_booking(session, booking_id, principal)
                    await self._mark_cancel_pending(session, booking_id, principal, reason)
                    try:
                        provider_payment = await self.provider.fetch_payment(captured_id)
                        await self._process_verified_payment(
                            session,
                            order_id=payment.provider_order_id,
                            payment_id=captured_id,
                            provider_payment=provider_payment,
                            request_id=request_id,
                            event_type="cancel.reconcile_capture",
                        )
                    except AppError as exc:
                        await self._record_reconciliation_error(session, booking_id, exc.code)
                    return await self.get_booking(session, booking_id, principal)
            await self.property.release_hold(
                booking_id,
                reason or "Booking cancelled before payment.",
                request_id,
            )
            async with atomic(session):
                booking = await BookingRepository(session).get(booking_id, lock=True)
                if booking.status != BookingStatus.APPROVED_PENDING_PAYMENT:
                    raise AppError("STATE_CONFLICT", "Booking status changed during cancellation.", 409)
                self._transition(session, booking, BookingStatus.CANCELLED, principal, reason or "Cancelled unpaid.")
                booking.cancellation_reason = reason
                booking.inventory_released_at = datetime.now(timezone.utc)
                booking.cancelled_at = booking.inventory_released_at
            return await self._read(session, booking)

        if booking.status in {BookingStatus.CONFIRMED, BookingStatus.ACTIVE}:
            await self._mark_cancel_pending(session, booking_id, principal, reason)
            await self.reconcile_booking(session, booking_id, request_id)
            return await self.get_booking(session, booking_id, principal)

        if booking.status == BookingStatus.CANCELLATION_PENDING_REFUND:
            await self.reconcile_booking(session, booking_id, request_id)
            return await self.get_booking(session, booking_id, principal)

        raise AppError("STATE_CONFLICT", "This booking cannot be cancelled in its current state.", 409)

    async def reconcile_booking(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        request_id: str,
    ) -> None:
        booking = await BookingRepository(session).get(booking_id)
        if booking is None:
            return
        payment = await BookingRepository(session).payment_for_booking(booking_id)
        if payment is None:
            if booking.status == BookingStatus.CANCELLATION_PENDING_REFUND:
                await self._record_reconciliation_error(session, booking_id, "PAYMENT_RECORD_MISSING")
            return
        if (
            booking.status == BookingStatus.APPROVED_PENDING_PAYMENT
            and payment.status == PaymentStatus.CAPTURED
        ):
            try:
                await self.property.confirm_hold(booking_id, request_id)
            except AppError as exc:
                if exc.status_code >= 500 or exc.code != "STATE_CONFLICT":
                    await self._record_reconciliation_error(session, booking_id, exc.code)
                    return
                try:
                    await self.property.release_hold(
                        booking_id,
                        "Payment captured after the inventory hold expired.",
                        request_id,
                    )
                except AppError as release_error:
                    await self._record_reconciliation_error(session, booking_id, release_error.code)
                    return
                async with atomic(session):
                    current = await BookingRepository(session).get(booking_id, lock=True)
                    current_payment = await BookingRepository(session).payment_for_booking(booking_id, lock=True)
                    if (
                        current.status == BookingStatus.APPROVED_PENDING_PAYMENT
                        and current_payment.status == PaymentStatus.CAPTURED
                    ):
                        now = datetime.now(timezone.utc)
                        current.status = BookingStatus.EXPIRED
                        current.inventory_released_at = now
                        current.updated_at = now
                        current_payment.status = PaymentStatus.REFUND_PENDING
                        current_payment.failure_code = "LATE_CAPTURE"
                        current_payment.failure_description = "Payment was captured after its inventory hold expired."
                        current_payment.updated_at = now
                        current.reconciliation_next_at = now
                        self._add_history(
                            session,
                            current,
                            BookingStatus.APPROVED_PENDING_PAYMENT,
                            BookingStatus.EXPIRED,
                            None,
                            "Payment was captured after the inventory hold expired.",
                        )
                expired_booking = await BookingRepository(session).get(booking_id)
                expired_payment = await BookingRepository(session).payment_for_booking(booking_id)
                if expired_booking is not None and expired_payment is not None:
                    await self._refund_payment(session, expired_booking, expired_payment, request_id)
                return

            async with atomic(session):
                current = await BookingRepository(session).get(booking_id, lock=True)
                current_payment = await BookingRepository(session).payment_for_booking(booking_id, lock=True)
                if (
                    current.status == BookingStatus.APPROVED_PENDING_PAYMENT
                    and current_payment.status == PaymentStatus.CAPTURED
                ):
                    now = datetime.now(timezone.utc)
                    current.status = BookingStatus.CONFIRMED
                    current.confirmed_at = now
                    current.updated_at = now
                    current.reconciliation_next_at = None
                    current.last_reconciliation_error_code = None
                    self._add_history(
                        session,
                        current,
                        BookingStatus.APPROVED_PENDING_PAYMENT,
                        BookingStatus.CONFIRMED,
                        None,
                        "Payment capture and inventory confirmation recovered.",
                    )
            return
        if booking.status in {BookingStatus.CANCELLED, BookingStatus.EXPIRED}:
            if payment.status != PaymentStatus.REFUND_PENDING:
                return
            await self._refund_payment(session, booking, payment, request_id)
            return
        if booking.status != BookingStatus.CANCELLATION_PENDING_REFUND:
            return

        if payment.status != PaymentStatus.REFUNDED:
            if payment.status not in {PaymentStatus.REFUND_PENDING, PaymentStatus.CAPTURED}:
                if payment.provider_order_id:
                    try:
                        provider_payments = await self.provider.list_order_payments(payment.provider_order_id)
                    except AppError as exc:
                        await self._record_reconciliation_error(session, booking_id, exc.code)
                        return
                    captured = next((item for item in provider_payments if item.get("status") == "captured"), None)
                    if not captured:
                        await self.property.release_hold(
                            booking_id,
                            booking.cancellation_reason or "Cancelled before capture.",
                            request_id,
                        )
                        async with atomic(session):
                            current = await BookingRepository(session).get(booking_id, lock=True)
                            if current.status == BookingStatus.CANCELLATION_PENDING_REFUND:
                                now = datetime.now(timezone.utc)
                                current.status = BookingStatus.CANCELLED
                                current.cancelled_at = now
                                current.inventory_released_at = now
                                current.updated_at = now
                                current.reconciliation_next_at = None
                                self._add_history(
                                    session,
                                    current,
                                    BookingStatus.CANCELLATION_PENDING_REFUND,
                                    BookingStatus.CANCELLED,
                                    None,
                                    "Provider confirmed no captured payment; inventory hold released.",
                                )
                        return
                    captured_id = captured.get("id")
                    if not isinstance(captured_id, str) or not captured_id:
                        await self._record_reconciliation_error(
                            session,
                            booking_id,
                            "PROVIDER_PAYMENT_ID_MISSING",
                        )
                        return
                    try:
                        provider_payment = await self.provider.fetch_payment(captured_id)
                        await self._process_verified_payment(
                            session,
                            order_id=payment.provider_order_id,
                            payment_id=captured_id,
                            provider_payment=provider_payment,
                            request_id=request_id,
                            event_type="cancel.reconcile_capture",
                        )
                    except AppError as exc:
                        await self._record_reconciliation_error(session, booking_id, exc.code)
                        return
                    return
                else:
                    await self._record_reconciliation_error(session, booking_id, "PAYMENT_ORDER_MISSING")
                    return
            await self._refund_payment(session, booking, payment, request_id)

        payment = await BookingRepository(session).payment_for_booking(booking_id)
        if payment is None or payment.status != PaymentStatus.REFUNDED:
            return
        if booking.inventory_released_at is None:
            try:
                if booking.moved_in_at is not None:
                    await self.property.release_occupancy(
                        booking.id, booking.cancellation_reason or "Cancelled booking.", request_id
                    )
                else:
                    await self.property.release_hold(
                        booking.id, booking.cancellation_reason or "Cancelled booking.", request_id
                    )
            except AppError as exc:
                await self._record_reconciliation_error(session, booking_id, exc.code)
                return
        async with atomic(session):
            booking = await BookingRepository(session).get(booking_id, lock=True)
            if booking.status != BookingStatus.CANCELLATION_PENDING_REFUND:
                return
            now = datetime.now(timezone.utc)
            booking.inventory_released_at = booking.inventory_released_at or now
            booking.status = BookingStatus.CANCELLED
            booking.cancelled_at = now
            booking.updated_at = now
            booking.reconciliation_next_at = None
            booking.last_reconciliation_error_code = None
            self._add_history(
                session, booking, BookingStatus.CANCELLATION_PENDING_REFUND,
                BookingStatus.CANCELLED, None, "Refund and inventory release confirmed.",
            )

    async def reconcile_pending(
        self,
        session: AsyncSession,
        batch_size: int,
        request_id: str,
    ) -> int:
        now = datetime.now(timezone.utc)
        async with atomic(session):
            statement = (
                select(Booking.id)
                .where(
                    Booking.status == BookingStatus.CANCELLATION_PENDING_REFUND,
                    (Booking.reconciliation_next_at.is_(None) | (Booking.reconciliation_next_at <= now)),
                )
                .order_by(Booking.updated_at)
                .limit(batch_size)
                .with_for_update(skip_locked=True)
            )
            booking_ids = list((await session.scalars(statement)).all())
            payment_ids = list(
                (
                    await session.scalars(
                        select(Payment.booking_id)
                        .where(Payment.status == PaymentStatus.REFUND_PENDING)
                        .order_by(Payment.updated_at)
                        .limit(max(batch_size - len(booking_ids), 0))
                    )
                ).all()
            )
            captured_booking_ids = list(
                (
                    await session.scalars(
                        select(Booking.id)
                        .join(Payment, Payment.booking_id == Booking.id)
                        .where(
                            Booking.status == BookingStatus.APPROVED_PENDING_PAYMENT,
                            Payment.status == PaymentStatus.CAPTURED,
                            (
                                Booking.reconciliation_next_at.is_(None)
                                | (Booking.reconciliation_next_at <= now)
                            ),
                        )
                        .order_by(Booking.updated_at)
                        .limit(max(batch_size - len(booking_ids) - len(payment_ids), 0))
                        .with_for_update(of=Booking, skip_locked=True)
                    )
                ).all()
            )
            expired_approval_ids = list(
                (
                    await session.scalars(
                        select(Booking.id)
                        .where(
                            Booking.status == BookingStatus.APPROVED_PENDING_PAYMENT,
                            Booking.owner_responded_at
                            <= now - timedelta(seconds=self.settings.reservation_hold_seconds),
                            (
                                Booking.reconciliation_next_at.is_(None)
                                | (Booking.reconciliation_next_at <= now)
                            ),
                        )
                        .order_by(Booking.owner_responded_at)
                        .limit(
                            max(
                                batch_size
                                - len(booking_ids)
                                - len(payment_ids)
                                - len(captured_booking_ids),
                                0,
                            )
                        )
                        .with_for_update(skip_locked=True)
                    )
                ).all()
            )
        targets = list(
            dict.fromkeys(
                [*booking_ids, *payment_ids, *captured_booking_ids, *expired_approval_ids]
            )
        )
        for booking_id in targets[:batch_size]:
            try:
                if booking_id in expired_approval_ids:
                    await self.expire_stale_approval(session, booking_id, request_id)
                else:
                    await self.reconcile_booking(session, booking_id, request_id)
            except AppError as exc:
                await self._record_reconciliation_error(session, booking_id, exc.code)
        return len(targets[:batch_size])

    async def expire_stale_approval(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        request_id: str,
    ) -> None:
        booking = await BookingRepository(session).get(booking_id)
        if booking is None or booking.status != BookingStatus.APPROVED_PENDING_PAYMENT:
            return
        payment = await BookingRepository(session).payment_for_booking(booking_id)
        if payment is not None and payment.status == PaymentStatus.CAPTURED:
            await self.reconcile_booking(session, booking_id, request_id)
            return
        if payment is not None and payment.provider_order_id:
            try:
                provider_payments = await self.provider.list_order_payments(payment.provider_order_id)
            except AppError as exc:
                await self._record_reconciliation_error(session, booking_id, exc.code)
                return
            captured = next((item for item in provider_payments if item.get("status") == "captured"), None)
            if captured is not None:
                captured_id = captured.get("id")
                if not isinstance(captured_id, str) or not captured_id:
                    await self._record_reconciliation_error(session, booking_id, "PROVIDER_PAYMENT_ID_MISSING")
                    return
                try:
                    provider_payment = await self.provider.fetch_payment(captured_id)
                    await self._process_verified_payment(
                        session,
                        order_id=payment.provider_order_id,
                        payment_id=captured_id,
                        provider_payment=provider_payment,
                        request_id=request_id,
                        event_type="reconcile.expired_hold",
                    )
                except AppError as exc:
                    await self._record_reconciliation_error(session, booking_id, exc.code)
                return

        try:
            await self.property.release_hold(
                booking_id,
                "The payment hold expired before the booking was confirmed.",
                request_id,
            )
        except AppError as exc:
            await self._record_reconciliation_error(session, booking_id, exc.code)
            return

        refund_captured = False
        async with atomic(session):
            current = await BookingRepository(session).get(booking_id, lock=True)
            if current is None or current.status != BookingStatus.APPROVED_PENDING_PAYMENT:
                return
            now = datetime.now(timezone.utc)
            current.status = BookingStatus.EXPIRED
            current.inventory_released_at = now
            current.updated_at = now
            current.reconciliation_next_at = None
            if payment is not None:
                current_payment = await BookingRepository(session).payment_for_booking(
                    booking_id,
                    lock=True,
                )
                if current_payment is not None:
                    if current_payment.status == PaymentStatus.CAPTURED:
                        current_payment.status = PaymentStatus.REFUND_PENDING
                        refund_captured = True
                    elif current_payment.status not in {
                        PaymentStatus.REFUND_PENDING,
                        PaymentStatus.REFUNDED,
                    }:
                        current_payment.status = PaymentStatus.EXPIRED
                    current_payment.updated_at = now
            self._add_history(
                session,
                current,
                BookingStatus.APPROVED_PENDING_PAYMENT,
                BookingStatus.EXPIRED,
                None,
                "Payment hold expired before booking confirmation.",
            )
        if refund_captured:
            expired_booking = await BookingRepository(session).get(booking_id)
            expired_payment = await BookingRepository(session).payment_for_booking(booking_id)
            if expired_booking is not None and expired_payment is not None:
                await self._refund_payment(session, expired_booking, expired_payment, request_id)

    async def _process_verified_payment(
        self,
        session: AsyncSession,
        *,
        order_id: str,
        payment_id: str,
        provider_payment: dict[str, Any],
        request_id: str,
        event_type: str,
    ) -> dict[str, Any]:
        async with atomic(session):
            payment = await session.scalar(
                select(Payment).where(Payment.provider_order_id == order_id).with_for_update()
            )
            if payment is None:
                raise AppError("NOT_FOUND", "Payment order was not found.", 404)
            booking = await BookingRepository(session).get(payment.booking_id, lock=True)
            if booking is None:
                raise self._not_found()
            provider_amount = self._provider_amount(provider_payment, payment.amount_paise)
            if (
                provider_payment.get("status") != "captured"
                or provider_payment.get("order_id", order_id) != order_id
                or provider_payment.get("id") != payment_id
                or provider_amount != payment.amount_paise
                or provider_payment.get("currency", "INR") != "INR"
            ):
                if provider_payment.get("status") == "authorized":
                    payment.status = PaymentStatus.AUTHORIZED
                    payment.provider_payment_id = payment_id
                    payment.updated_at = datetime.now(timezone.utc)
                    return {"verified": True, "captured": False, "booking_status": booking.status.value}
                raise AppError("PAYMENT_NOT_CAPTURED", "Provider has not confirmed captured payment.", 409)
            if (
                payment.provider_payment_id == payment_id
                and payment.status in {
                    PaymentStatus.CAPTURED,
                    PaymentStatus.REFUND_PENDING,
                    PaymentStatus.REFUNDED,
                }
            ):
                already_refunded = payment.status == PaymentStatus.REFUNDED
                already_pending_refund = payment.status == PaymentStatus.REFUND_PENDING
                already_processed = True
            else:
                already_refunded = False
                already_pending_refund = False
                already_processed = False
            terminal = False
            if already_processed:
                pass
            elif booking.status in TERMINAL_BOOKING_STATES:
                payment.provider_payment_id = payment_id
                payment.status = PaymentStatus.REFUND_PENDING
                payment.paid_at = datetime.now(timezone.utc)
                payment.updated_at = payment.paid_at
                payment.failure_code = "LATE_CAPTURE"
                payment.failure_description = "Payment captured after booking became terminal."
                payment.updated_at = datetime.now(timezone.utc)
                terminal = True
            elif booking.status == BookingStatus.CANCELLATION_PENDING_REFUND:
                payment.provider_payment_id = payment_id
                payment.status = PaymentStatus.REFUND_PENDING
                payment.paid_at = datetime.now(timezone.utc)
                payment.updated_at = payment.paid_at
                terminal = True
            elif booking.status == BookingStatus.CONFIRMED:
                return {"verified": True, "captured": True, "booking_status": booking.status.value}
            elif booking.status != BookingStatus.APPROVED_PENDING_PAYMENT:
                raise AppError("STATE_CONFLICT", "Payment cannot confirm this booking.", 409)
            else:
                payment.provider_payment_id = payment_id
                payment.status = PaymentStatus.CAPTURED
                payment.paid_at = datetime.now(timezone.utc)
                payment.updated_at = payment.paid_at
                terminal = False

        if already_refunded:
            return {"verified": True, "captured": True, "booking_status": booking.status.value}
        if already_pending_refund or terminal:
            await self.reconcile_booking(session, booking.id, request_id)
            return {"verified": True, "captured": True, "booking_status": booking.status.value}

        try:
            await self.property.confirm_hold(booking.id, request_id)
        except AppError:
            await self.reconcile_booking(session, booking.id, request_id)
            current = await BookingRepository(session).get(booking.id)
            return {"verified": True, "captured": True, "booking_status": current.status.value}
        async with atomic(session):
            payment = await BookingRepository(session).payment_for_booking(booking.id, lock=True)
            booking = await BookingRepository(session).get(booking.id, lock=True)
            if booking.status == BookingStatus.APPROVED_PENDING_PAYMENT:
                old_status = booking.status
                booking.status = BookingStatus.CONFIRMED
                booking.confirmed_at = payment.paid_at
                booking.updated_at = payment.paid_at
                self._add_history(session, booking, old_status, booking.status, None, f"Payment captured ({event_type}).")
            elif booking.status in TERMINAL_BOOKING_STATES or booking.status == BookingStatus.CANCELLATION_PENDING_REFUND:
                payment.provider_payment_id = payment_id
                payment.status = PaymentStatus.REFUND_PENDING
                payment.paid_at = datetime.now(timezone.utc)
                payment.failure_code = "LATE_CAPTURE"
                payment.updated_at = payment.paid_at
        booking = await BookingRepository(session).get(booking.id)
        if booking.status in TERMINAL_BOOKING_STATES or booking.status == BookingStatus.CANCELLATION_PENDING_REFUND:
            await self.reconcile_booking(session, booking.id, request_id)
        return {"verified": True, "captured": True, "booking_status": booking.status.value}

    async def _refund_payment(
        self,
        session: AsyncSession,
        booking: Booking,
        payment: Payment,
        request_id: str,
    ) -> None:
        booking_id = booking.id
        error_code: str | None = None
        provider_error: AppError | None = None
        try:
            async with atomic(session):
                payment = await BookingRepository(session).payment_for_booking(booking_id, lock=True)
                if payment is None or payment.status == PaymentStatus.REFUNDED:
                    return
                if payment.provider_payment_id is None:
                    error_code = "PROVIDER_PAYMENT_ID_MISSING"
                    raise AppError(error_code, "Captured payment ID is unavailable.", 409)

                refunds = await self.provider.list_refunds(payment.provider_payment_id)
                valid_refunds = []
                for existing in refunds:
                    if existing.get("status") not in {"processed", "pending"}:
                        continue
                    try:
                        amount = int(existing.get("amount", 0))
                    except (TypeError, ValueError):
                        error_code = "REFUND_RESPONSE_INVALID"
                        raise AppError(
                            error_code,
                            "Payment provider returned invalid refund data.",
                            503,
                        )
                    if amount <= 0:
                        error_code = "REFUND_RESPONSE_INVALID"
                        raise AppError(
                            error_code,
                            "Payment provider returned invalid refund data.",
                            503,
                        )
                    valid_refunds.append((existing, amount))

                valid_refunds.sort(key=lambda entry: _refund_created_at(entry[0]), reverse=True)
                refunded_paise = sum(amount for _, amount in valid_refunds)
                if refunded_paise > payment.amount_paise:
                    error_code = "REFUND_AMOUNT_CONFLICT"
                    raise AppError(error_code, "Provider refund total exceeds the captured amount.", 409)

                refund = next(
                    (item for item, _ in valid_refunds if item.get("status") == "pending"),
                    None,
                )
                if refunded_paise < payment.amount_paise and refund is None:
                    remaining_total_paise = payment.amount_paise - refunded_paise
                    remaining_paise = (
                        min(remaining_total_paise, MAX_TEST_REFUND_REQUEST_PAISE)
                        if self.settings.payment_mode == "test"
                        else remaining_total_paise
                    )
                    logger.info(
                        "Booking refund request booking_id=%s payment_id=%s amount_paise=%s remaining_total_paise=%s existing_refund_count=%s",
                        booking_id,
                        payment.provider_payment_id,
                        remaining_paise,
                        remaining_total_paise,
                        len(valid_refunds),
                        extra={
                            "request_id": request_id,
                            "action": "booking.refund",
                            "outcome": "requesting",
                        },
                    )
                    try:
                        refund = await self.provider.create_refund(
                            payment.provider_payment_id,
                            remaining_paise,
                            booking_id,
                            request_id=request_id,
                            refund_sequence=len(refunds),
                        )
                    except AppError as exc:
                        if not valid_refunds:
                            raise
                        provider_error = exc
                        refund = valid_refunds[0][0]
                        logger.warning(
                            "Razorpay rejected the remaining refund; preserving existing provider refunds booking_id=%s payment_id=%s",
                            booking_id,
                            payment.provider_payment_id,
                            extra={
                                "request_id": request_id,
                                "action": "booking.refund",
                                "outcome": "partial_refund_preserved",
                            },
                        )
                if refund is None and valid_refunds:
                    refund = valid_refunds[0][0]

                processed_paise = sum(
                    amount for item, amount in valid_refunds if item.get("status") == "processed"
                )
                existing_refund_ids = {
                    str(item.get("id")) for item, _ in valid_refunds if item.get("id")
                }
                if (
                    refund
                    and refund.get("status") == "processed"
                    and str(refund.get("id")) not in existing_refund_ids
                ):
                    try:
                        new_refund_amount = int(refund.get("amount", 0))
                    except (TypeError, ValueError) as exc:
                        error_code = "REFUND_RESPONSE_INVALID"
                        raise AppError(
                            error_code,
                            "Payment provider returned invalid refund data.",
                            503,
                        ) from exc
                    if new_refund_amount <= 0:
                        error_code = "REFUND_RESPONSE_INVALID"
                        raise AppError(
                            error_code,
                            "Payment provider returned invalid refund data.",
                            503,
                        )
                    processed_paise += new_refund_amount

                payment.provider_refund_id = str(refund.get("id")) if refund and refund.get("id") else payment.provider_refund_id
                if processed_paise >= payment.amount_paise:
                    payment.status = PaymentStatus.REFUNDED
                    payment.refunded_at = datetime.now(timezone.utc)
                    payment.updated_at = payment.refunded_at
                else:
                    payment.status = PaymentStatus.REFUND_PENDING
                    payment.updated_at = datetime.now(timezone.utc)

                if refund:
                    event_type = (
                        "refund.processed"
                        if refund.get("status") == "processed"
                        else "refund.pending"
                    )
                    event_key = str(refund.get("id")) if refund.get("id") else None
                    statement = insert(PaymentEvent).values(
                        payment_id=payment.id,
                        provider_refund_id=event_key,
                        event_type=event_type,
                        payload_redacted={
                            "refund_id": event_key,
                            "status": refund.get("status"),
                            "amount": refund.get("amount"),
                        },
                        signature_verified=True,
                        processed_at=datetime.now(timezone.utc),
                    )
                    if event_key:
                        statement = statement.on_conflict_do_nothing(
                            index_elements=[PaymentEvent.provider_refund_id]
                        )
                    await session.execute(statement)
        except AppError as exc:
            logger.error(
                "Booking refund reconciliation failed booking_id=%s error_code=%s provider_status=%s provider_request_id=%s provider_error=%s",
                booking_id,
                error_code or exc.code,
                exc.details.get("provider_status"),
                exc.details.get("provider_request_id"),
                exc.details.get("provider_error"),
                extra={
                    "request_id": request_id,
                    "action": "booking.refund",
                    "outcome": "failed",
                    "error_code": error_code or exc.code,
                },
            )
            await self._record_reconciliation_error(session, booking_id, error_code or exc.code)
            return
        if provider_error:
            logger.error(
                "Booking refund remainder failed; existing refunds were synchronized booking_id=%s error_code=%s provider_status=%s provider_request_id=%s provider_error=%s",
                booking_id,
                provider_error.code,
                provider_error.details.get("provider_status"),
                provider_error.details.get("provider_request_id"),
                provider_error.details.get("provider_error"),
                extra={
                    "request_id": request_id,
                    "action": "booking.refund",
                    "outcome": "partial_refund_pending",
                    "error_code": provider_error.code,
                },
            )
            await self._record_reconciliation_error(
                session,
                booking_id,
                provider_error.code,
            )

    async def _mark_cancel_pending(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        principal: Principal,
        reason: str | None,
    ) -> None:
        async with atomic(session):
            booking = await BookingRepository(session).get(booking_id, lock=True)
            if booking.status == BookingStatus.CANCELLATION_PENDING_REFUND:
                return
            if booking.status not in {
                BookingStatus.APPROVED_PENDING_PAYMENT,
                BookingStatus.CONFIRMED,
                BookingStatus.ACTIVE,
            }:
                raise AppError("STATE_CONFLICT", "Booking cannot enter cancellation reconciliation.", 409)
            old_status = booking.status
            booking.status = BookingStatus.CANCELLATION_PENDING_REFUND
            booking.cancellation_reason = reason
            booking.refund_requested_at = datetime.now(timezone.utc)
            booking.reconciliation_next_at = datetime.now(timezone.utc)
            booking.updated_at = booking.refund_requested_at
            self._add_history(session, booking, old_status, booking.status, principal, reason or "Cancellation requested.")

    async def _record_reconciliation_error(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        error_code: str,
    ) -> None:
        async with atomic(session):
            booking = await BookingRepository(session).get(booking_id, lock=True)
            if booking is None:
                return
            booking.reconciliation_attempts = min(booking.reconciliation_attempts + 1, 32767)
            delay_seconds = min(60 * (2 ** min(booking.reconciliation_attempts, 8)), 21600)
            booking.reconciliation_next_at = datetime.now(timezone.utc) + timedelta(seconds=delay_seconds)
            booking.last_reconciliation_error_code = error_code[:80]
            booking.updated_at = datetime.now(timezone.utc)

    async def _read(self, session: AsyncSession, booking: Booking) -> dict[str, Any]:
        payment = await BookingRepository(session).payment_for_booking(booking.id)
        payment_data = None
        if payment is not None:
            payment_data = {
                "id": payment.id,
                "provider": payment.provider,
                "provider_order_id": payment.provider_order_id,
                "provider_payment_id": payment.provider_payment_id,
                "amount_paise": payment.amount_paise,
                "currency": payment.currency,
                "status": payment.status.value,
                "paid_at": payment.paid_at,
                "refunded_at": payment.refunded_at,
            }
        data = {
            "id": booking.id,
            "tenant_id": booking.tenant_id,
            "owner_id": booking.owner_id,
            "property_id": booking.property_id,
            "room_id": booking.room_id,
            "beds_requested": booking.beds_requested,
            "status": booking.status,
            "move_in_date": booking.move_in_date,
            "expected_move_out_date": booking.expected_move_out_date,
            "monthly_rent_per_bed_paise": booking.monthly_rent_per_bed_paise,
            "total_monthly_rent_paise": booking.total_monthly_rent_paise,
            "booking_deposit_per_bed_paise": booking.booking_deposit_per_bed_paise,
            "total_booking_deposit_paise": booking.total_booking_deposit_paise,
            "security_deposit_per_bed_paise": booking.security_deposit_per_bed_paise,
            "total_security_deposit_paise": booking.total_security_deposit_paise,
            "tenant_message": booking.tenant_message,
            "owner_response_note": booking.owner_response_note,
            "cancellation_reason": booking.cancellation_reason,
            "requested_at": booking.requested_at,
            "owner_responded_at": booking.owner_responded_at,
            "confirmed_at": booking.confirmed_at,
            "moved_in_at": booking.moved_in_at,
            "cancelled_at": booking.cancelled_at,
            "completed_at": booking.completed_at,
            "created_at": booking.created_at,
            "updated_at": booking.updated_at,
            "payment": payment_data,
        }
        from app.schemas.booking import BookingRead

        return BookingRead.model_validate(data).model_dump(mode="json")

    @staticmethod
    def _validate_snapshot(snapshot: dict[str, Any], payload: BookingCreate) -> None:
        if snapshot.get("listing_status") != "PUBLISHED" or snapshot.get("property_listing_status") != "PUBLISHED":
            raise AppError("STATE_CONFLICT", "This room is not accepting booking requests.", 409)
        try:
            available_beds = int(snapshot["available_beds"])
        except (KeyError, TypeError, ValueError) as exc:
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Property Service returned invalid room availability.",
                503,
            ) from exc
        if available_beds < payload.beds_requested:
            raise AppError("ROOM_CAPACITY_UNAVAILABLE", "The requested number of beds is unavailable.", 409)
        available_from = snapshot.get("available_from")
        if isinstance(available_from, str):
            try:
                available_from = date.fromisoformat(available_from)
            except ValueError as exc:
                raise AppError(
                    "DEPENDENCY_UNAVAILABLE",
                    "Property Service returned an invalid availability date.",
                    503,
                ) from exc
        if available_from is not None and payload.move_in_date < available_from:
            raise AppError("VALIDATION_ERROR", "move_in_date cannot precede room availability.", 422)

    def _provider_amount(self, provider_payment: dict[str, Any], expected: int) -> int:
        amount = provider_payment.get("amount")
        if amount is None and self.settings.payment_mode == "mock":
            return expected
        try:
            return int(amount)
        except (TypeError, ValueError) as exc:
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Payment provider returned an invalid payment amount.",
                503,
            ) from exc

    @staticmethod
    def _add_history(
        session: AsyncSession,
        booking: Booking,
        from_status: BookingStatus | None,
        to_status: BookingStatus,
        principal: Principal | None,
        note: str,
    ) -> None:
        session.add(
            BookingStatusHistory(
                booking_id=booking.id,
                from_status=from_status,
                to_status=to_status,
                actor_user_id=principal.user_id if principal else None,
                actor_role=principal.role if principal else None,
                note=note[:4000],
            )
        )

    def _transition(
        self,
        session: AsyncSession,
        booking: Booking,
        to_status: BookingStatus,
        principal: Principal | None,
        note: str,
    ) -> None:
        old_status = booking.status
        booking.status = to_status
        booking.updated_at = datetime.now(timezone.utc)
        self._add_history(session, booking, old_status, to_status, principal, note)

    @staticmethod
    def _require_status(booking: Booking | None, expected: BookingStatus) -> None:
        if booking is None:
            raise BookingService._not_found()
        if booking.status != expected:
            raise AppError("STATE_CONFLICT", f"Booking must be {expected.value}.", 409)

    @staticmethod
    def _require_owner(booking: Booking | None, principal: Principal) -> None:
        if booking is None:
            raise BookingService._not_found()
        if principal.role != "OWNER" or booking.owner_id != principal.user_id:
            raise AppError("FORBIDDEN", "Only the property's owner can perform this action.", 403)

    @staticmethod
    def _require_owner_or_admin(booking: Booking | None, principal: Principal) -> None:
        if booking is None:
            raise BookingService._not_found()
        if principal.role == "ADMIN":
            return
        if principal.role != "OWNER" or booking.owner_id != principal.user_id:
            raise AppError("FORBIDDEN", "Only the property's owner or an admin can perform this action.", 403)

    @staticmethod
    def _require_participant_or_admin(booking: Booking, principal: Principal) -> None:
        if principal.role == "ADMIN":
            return
        if principal.role == "TENANT" and booking.tenant_id == principal.user_id:
            return
        if principal.role == "OWNER" and booking.owner_id == principal.user_id:
            return
        raise AppError("FORBIDDEN", "You cannot access this booking.", 403)

    @staticmethod
    def _not_found() -> AppError:
        return AppError("NOT_FOUND", "Booking was not found.", 404)

