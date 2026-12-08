import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.booking import BookingStatus, PaymentStatus


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BookingCreate(StrictModel):
    room_id: uuid.UUID
    beds_requested: int = Field(default=1, ge=1, le=32767)
    move_in_date: date
    expected_move_out_date: date | None = None
    tenant_message: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def valid_dates(self) -> "BookingCreate":
        if self.expected_move_out_date and self.expected_move_out_date <= self.move_in_date:
            raise ValueError("expected_move_out_date must be later than move_in_date")
        return self


class BookingDecision(StrictModel):
    owner_response_note: str | None = Field(default=None, max_length=4000)


class BookingReject(StrictModel):
    reason: str = Field(min_length=1, max_length=1000)


class BookingCancel(StrictModel):
    reason: str | None = Field(default=None, max_length=1000)


class BookingDateOverride(StrictModel):
    moved_in_at: datetime | None = None

    @field_validator("moved_in_at")
    @classmethod
    def moved_in_must_have_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("moved_in_at must include a timezone")
        return value


class BookingComplete(StrictModel):
    completed_at: datetime | None = None

    @field_validator("completed_at")
    @classmethod
    def completed_at_must_have_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("completed_at must include a timezone")
        return value


class RazorpayVerify(StrictModel):
    booking_id: uuid.UUID
    razorpay_order_id: str = Field(min_length=1, max_length=100)
    razorpay_payment_id: str = Field(min_length=1, max_length=100)
    razorpay_signature: str = Field(min_length=1, max_length=512)


class BookingRead(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    room_id: uuid.UUID
    beds_requested: int
    status: BookingStatus
    move_in_date: date
    expected_move_out_date: date | None
    monthly_rent_per_bed_paise: int
    total_monthly_rent_paise: int
    booking_deposit_per_bed_paise: int
    total_booking_deposit_paise: int
    security_deposit_per_bed_paise: int
    total_security_deposit_paise: int
    tenant_message: str | None
    owner_response_note: str | None
    cancellation_reason: str | None
    requested_at: datetime
    owner_responded_at: datetime | None
    confirmed_at: datetime | None
    moved_in_at: datetime | None
    cancelled_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    payment: dict[str, Any] | None = None


class PaymentRead(BaseModel):
    id: uuid.UUID
    booking_id: uuid.UUID
    provider: str
    provider_order_id: str | None
    provider_payment_id: str | None
    provider_refund_id: str | None
    amount_paise: int
    currency: str
    status: PaymentStatus
    paid_at: datetime | None
    refunded_at: datetime | None


class PaymentOrderRead(BaseModel):
    booking_id: uuid.UUID
    payment_id: uuid.UUID
    provider_order_id: str
    amount_paise: int
    currency: str
    key_id: str
    checkout_prefill: dict[str, str] = Field(default_factory=dict)


class ListResult(BaseModel):
    items: list[dict[str, Any]]
    page: int
    page_size: int
    total: int
    total_pages: int


class BookingEligibility(BaseModel):
    booking_id: uuid.UUID
    tenant_id: uuid.UUID
    owner_id: uuid.UUID
    property_id: uuid.UUID
    room_id: uuid.UUID
    status: BookingStatus
    eligible: bool
