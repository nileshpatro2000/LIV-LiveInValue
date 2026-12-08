import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.property import (
    FurnishingStatus,
    GenderPreference,
    ListingStatus,
    PropertyType,
    ReservationStatus,
    RoomType,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PropertyCreate(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    property_type: PropertyType
    gender_preference: GenderPreference = GenderPreference.ANY
    address_line1: str = Field(min_length=1, max_length=200)
    address_line2: str | None = Field(default=None, max_length=200)
    locality: str = Field(min_length=1, max_length=120)
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    pincode: str = Field(min_length=4, max_length=10)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    rules: dict[str, Any] = Field(default_factory=dict)
    contact_phone: str | None = Field(default=None, max_length=20)
    amenity_ids: list[uuid.UUID] = Field(default_factory=list)

    @field_validator("amenity_ids")
    @classmethod
    def unique_amenity_ids(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(value)) != len(value):
            raise ValueError("amenity_ids must not contain duplicates")
        return value


class PropertyPatch(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    property_type: PropertyType | None = None
    gender_preference: GenderPreference | None = None
    address_line1: str | None = Field(default=None, min_length=1, max_length=200)
    address_line2: str | None = Field(default=None, max_length=200)
    locality: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = Field(default=None, min_length=1, max_length=100)
    state: str | None = Field(default=None, min_length=1, max_length=100)
    pincode: str | None = Field(default=None, min_length=4, max_length=10)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    rules: dict[str, Any] | None = None
    contact_phone: str | None = Field(default=None, max_length=20)
    amenity_ids: list[uuid.UUID] | None = None

    @field_validator("amenity_ids")
    @classmethod
    def unique_amenity_ids(cls, value: list[uuid.UUID] | None) -> list[uuid.UUID] | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError("amenity_ids must not contain duplicates")
        return value


class VisitCaptureRequest(StrictModel):
    event_id: uuid.UUID
    property_id: uuid.UUID | None = None


class RoomCreate(StrictModel):
    room_number: str = Field(min_length=1, max_length=40)
    title: str | None = Field(default=None, max_length=120)
    description: str | None = None
    room_type: RoomType
    floor_number: int | None = Field(default=None, ge=-10, le=200)
    furnishing_status: FurnishingStatus
    has_attached_bathroom: bool = False
    has_balcony: bool = False
    monthly_rent_paise: int = Field(ge=0, le=10_000_000_000)
    security_deposit_paise: int = Field(default=0, ge=0, le=10_000_000_000)
    booking_deposit_paise: int = Field(ge=0, le=10_000_000_000)
    total_beds: int = Field(ge=1, le=32767)
    available_from: date | None = None
    amenity_ids: list[uuid.UUID] = Field(default_factory=list)

    @field_validator("amenity_ids")
    @classmethod
    def unique_amenity_ids(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(value)) != len(value):
            raise ValueError("amenity_ids must not contain duplicates")
        return value


class RoomPatch(StrictModel):
    room_number: str | None = Field(default=None, min_length=1, max_length=40)
    title: str | None = Field(default=None, max_length=120)
    description: str | None = None
    room_type: RoomType | None = None
    floor_number: int | None = Field(default=None, ge=-10, le=200)
    furnishing_status: FurnishingStatus | None = None
    has_attached_bathroom: bool | None = None
    has_balcony: bool | None = None
    monthly_rent_paise: int | None = Field(default=None, ge=0, le=10_000_000_000)
    security_deposit_paise: int | None = Field(default=None, ge=0, le=10_000_000_000)
    booking_deposit_paise: int | None = Field(default=None, ge=0, le=10_000_000_000)
    total_beds: int | None = Field(default=None, ge=1, le=32767)
    available_from: date | None = None
    amenity_ids: list[uuid.UUID] | None = None

    @field_validator("amenity_ids")
    @classmethod
    def unique_amenity_ids(cls, value: list[uuid.UUID] | None) -> list[uuid.UUID] | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError("amenity_ids must not contain duplicates")
        return value


class PropertyImageUploadRequest(StrictModel):
    file_name: str = Field(min_length=1, max_length=180)
    content_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)

    @field_validator("file_name")
    @classmethod
    def safe_file_name(cls, value: str) -> str:
        if value in {".", ".."} or "/" in value or "\\" in value or "\x00" in value:
            raise ValueError("file_name must be a plain file name")
        return value

    @field_validator("content_type")
    @classmethod
    def normalize_content_type(cls, value: str) -> str:
        return value.strip().lower()


class PropertyImageFinalizeRequest(StrictModel):
    storage_path: str = Field(min_length=1, max_length=500)
    caption: str | None = Field(default=None, max_length=200)
    display_order: int = Field(default=0, ge=0, le=32767)
    is_cover: bool = False


class RoomImageFinalizeRequest(StrictModel):
    storage_path: str = Field(min_length=1, max_length=500)
    caption: str | None = Field(default=None, max_length=200)
    display_order: int = Field(default=0, ge=0, le=32767)


class ListingStatusUpdate(StrictModel):
    listing_status: ListingStatus
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def non_blank_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("reason must contain at least three non-space characters")
        return value


class AmenityRead(BaseModel):
    id: uuid.UUID
    name: str
    category: str
    description: str | None

    model_config = ConfigDict(from_attributes=True)


class PropertyImageRead(BaseModel):
    id: uuid.UUID
    storage_path: str
    image_url: str
    caption: str | None
    display_order: int
    is_cover: bool
    created_at: datetime


class RoomImageRead(BaseModel):
    id: uuid.UUID
    storage_path: str
    image_url: str
    caption: str | None
    display_order: int
    created_at: datetime


class PropertyRead(BaseModel):
    id: uuid.UUID
    owner_id: uuid.UUID
    name: str
    description: str | None
    property_type: PropertyType
    gender_preference: GenderPreference
    address_line1: str
    address_line2: str | None
    locality: str
    city: str
    state: str
    pincode: str
    latitude: float | None
    longitude: float | None
    rules: dict[str, Any]
    contact_phone: str | None
    listing_status: ListingStatus
    details_verified_at: datetime | None
    created_at: datetime
    updated_at: datetime
    images: list[PropertyImageRead] = Field(default_factory=list)
    amenities: list[AmenityRead] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class FreshnessRead(BaseModel):
    overall: str
    details: str
    rent: str
    availability: str
    last_verified_at: datetime | None


class RoomRead(BaseModel):
    id: uuid.UUID
    property_id: uuid.UUID
    room_number: str
    title: str | None
    description: str | None
    room_type: RoomType
    floor_number: int | None
    furnishing_status: str
    has_attached_bathroom: bool
    has_balcony: bool
    monthly_rent_paise: int
    security_deposit_paise: int
    booking_deposit_paise: int
    total_beds: int
    occupied_beds: int
    reserved_beds: int
    available_beds: int
    available_from: date | None
    listing_status: ListingStatus
    details_verified_at: datetime | None
    rent_verified_at: datetime | None
    availability_verified_at: datetime | None
    freshness: FreshnessRead
    created_at: datetime
    updated_at: datetime
    images: list[RoomImageRead] = Field(default_factory=list)
    amenities: list[AmenityRead] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class SearchRoomRead(BaseModel):
    property_id: uuid.UUID
    property_name: str
    room_id: uuid.UUID
    room_number: str
    room_type: RoomType
    monthly_rent_paise: int
    security_deposit_paise: int
    booking_deposit_paise: int
    total_beds: int
    occupied_beds: int
    reserved_beds: int
    available_beds: int
    available_from: date | None
    amenities: list[AmenityRead]
    property_type: PropertyType
    gender_preference: GenderPreference
    locality: str
    city: str
    latitude: float | None
    longitude: float | None
    cover_image_url: str | None
    average_rating: float
    review_count: int
    freshness: FreshnessRead


class PropertyDiscoveryRead(BaseModel):
    property_id: uuid.UUID
    property_name: str
    property_type: PropertyType
    gender_preference: GenderPreference
    locality: str
    city: str
    cover_image_url: str | None
    min_rent_paise: int
    max_rent_paise: int
    available_room_count: int
    available_beds: int
    average_rating: float
    review_count: int


class SearchFilters(StrictModel):
    city: str | None = None
    localities: list[str] = Field(default_factory=list)
    min_rent_paise: int | None = Field(default=None, ge=0)
    max_rent_paise: int | None = Field(default=None, ge=0)
    property_types: list[PropertyType] = Field(default_factory=list)
    room_types: list[RoomType] = Field(default_factory=list)
    amenity_ids: list[uuid.UUID] = Field(default_factory=list)
    available_from: date | None = None
    freshness: list[str] = Field(default_factory=list)
    sort: str = "freshness"

    @model_validator(mode="after")
    def validate_ranges(self) -> "SearchFilters":
        if self.min_rent_paise is not None and self.max_rent_paise is not None:
            if self.max_rent_paise < self.min_rent_paise:
                raise ValueError("max_rent_paise must be greater than or equal to min_rent_paise")
        if any(value not in {"FRESH", "NEEDS_UPDATE", "STALE"} for value in self.freshness):
            raise ValueError("freshness values must be FRESH, NEEDS_UPDATE, or STALE")
        if self.sort not in {"rent_asc", "rent_desc", "rating_desc", "freshness"}:
            raise ValueError("sort must be rent_asc, rent_desc, rating_desc, or freshness")
        return self


class PageQuery(StrictModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class ReservationCreate(StrictModel):
    booking_id: uuid.UUID
    tenant_id: uuid.UUID
    beds: int = Field(default=1, ge=1, le=32767)
    expires_at: datetime

    @field_validator("expires_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("expires_at must include a timezone")
        return value


class ReservationRelease(StrictModel):
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def non_blank_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("reason must not be blank")
        return value


class ReservationConvert(StrictModel):
    move_in_date: date


class BookingSnapshot(BaseModel):
    room_id: uuid.UUID
    property_id: uuid.UUID
    owner_id: uuid.UUID
    room_number: str
    room_type: RoomType
    monthly_rent_paise: int
    security_deposit_paise: int
    booking_deposit_paise: int
    total_beds: int
    occupied_beds: int
    reserved_beds: int
    available_beds: int
    available_from: date | None
    listing_status: ListingStatus
    property_listing_status: ListingStatus


class ReservationRead(BaseModel):
    booking_id: uuid.UUID
    room_id: uuid.UUID
    tenant_id: uuid.UUID
    beds: int
    status: ReservationStatus
    expires_at: datetime | None
    converted_at: datetime | None


def validate_patch_nulls(payload: BaseModel, nullable_fields: set[str]) -> None:
    invalid = sorted(
        field
        for field in payload.model_fields_set
        if getattr(payload, field) is None and field not in nullable_fields
    )
    if invalid:
        from app.core.errors import AppError

        raise AppError(
            "VALIDATION_ERROR",
            "Non-nullable fields cannot be set to null.",
            422,
            {"fields": invalid},
        )


def safe_extension(file_name: str) -> str:
    suffix = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if not re.fullmatch(r"[a-z0-9]{1,8}", suffix):
        return ""
    return suffix
