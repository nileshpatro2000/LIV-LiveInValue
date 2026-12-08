import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models import external_refs  # noqa: F401


class BookingStatus(str, enum.Enum):
    REQUESTED = "REQUESTED"
    APPROVED_PENDING_PAYMENT = "APPROVED_PENDING_PAYMENT"
    CONFIRMED = "CONFIRMED"
    ACTIVE = "ACTIVE"
    CANCELLATION_PENDING_REFUND = "CANCELLATION_PENDING_REFUND"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
    COMPLETED = "COMPLETED"


class PaymentStatus(str, enum.Enum):
    CREATED = "CREATED"
    PENDING = "PENDING"
    AUTHORIZED = "AUTHORIZED"
    CAPTURED = "CAPTURED"
    REFUND_PENDING = "REFUND_PENDING"
    REFUNDED = "REFUNDED"
    FAILED = "FAILED"
    EXPIRED = "EXPIRED"


class AppRole(str, enum.Enum):
    TENANT = "TENANT"
    OWNER = "OWNER"
    ADMIN = "ADMIN"


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        Index("ix_bookings_tenant_status", "tenant_id", "status", "created_at"),
        Index("ix_bookings_owner_status", "owner_id", "status", "created_at"),
        Index(
            "ix_bookings_reconciliation",
            "reconciliation_next_at",
            postgresql_where=text("status = 'CANCELLATION_PENDING_REFUND'"),
        ),
        {"schema": "booking"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profile.user_profiles.id"), nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profile.user_profiles.id"), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("property.properties.id"), nullable=False)
    room_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("property.rooms.id"), nullable=False)
    beds_requested: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("1"))
    status: Mapped[BookingStatus] = mapped_column(
        Enum(BookingStatus, name="booking_status", schema="booking", create_type=False),
        nullable=False,
        server_default=text("'REQUESTED'"),
    )
    move_in_date: Mapped[date] = mapped_column(Date, nullable=False)
    expected_move_out_date: Mapped[date | None] = mapped_column(Date)
    monthly_rent_per_bed_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_monthly_rent_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    booking_deposit_per_bed_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_booking_deposit_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    security_deposit_per_bed_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_security_deposit_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tenant_message: Mapped[str | None] = mapped_column(Text)
    owner_response_note: Mapped[str | None] = mapped_column(Text)
    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    refund_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    inventory_released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reconciliation_attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    reconciliation_next_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_reconciliation_error_code: Mapped[str | None] = mapped_column(String(80))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    owner_responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    moved_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class BookingStatusHistory(Base):
    __tablename__ = "booking_status_history"
    __table_args__ = {"schema": "booking"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    booking_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("booking.bookings.id", ondelete="CASCADE"), nullable=False)
    from_status: Mapped[BookingStatus | None] = mapped_column(
        Enum(BookingStatus, name="booking_status", schema="booking", create_type=False)
    )
    to_status: Mapped[BookingStatus] = mapped_column(
        Enum(BookingStatus, name="booking_status", schema="booking", create_type=False),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("profile.user_profiles.id"))
    actor_role: Mapped[AppRole | None] = mapped_column(
        Enum(AppRole, name="app_role", schema="profile", create_type=False)
    )
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        Index(
            "ix_payments_refund_pending",
            "updated_at",
            postgresql_where=text("status = 'REFUND_PENDING'"),
        ),
        {"schema": "booking"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    booking_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("booking.bookings.id"), nullable=False, unique=True
    )
    provider: Mapped[str] = mapped_column(String(30), nullable=False, server_default=text("'RAZORPAY'"))
    provider_order_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    provider_payment_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    provider_refund_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    amount_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default=text("'INR'"))
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(PaymentStatus, name="payment_status", schema="booking", create_type=False),
        nullable=False,
        server_default=text("'CREATED'"),
    )
    provider_signature: Mapped[str | None] = mapped_column(Text)
    failure_code: Mapped[str | None] = mapped_column(String(100))
    failure_description: Mapped[str | None] = mapped_column(Text)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PaymentEvent(Base):
    __tablename__ = "payment_events"
    __table_args__ = {"schema": "booking"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("booking.payments.id"), nullable=False)
    provider_event_id: Mapped[str | None] = mapped_column(String(120), unique=True)
    provider_refund_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload_redacted: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    signature_verified: Mapped[bool] = mapped_column(nullable=False, server_default=text("false"))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
