import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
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
from app.models.profile_reference import user_profiles  # noqa: F401


class PropertyType(str, enum.Enum):
    PG = "PG"
    FLAT = "FLAT"
    HOSTEL = "HOSTEL"
    COLIVING = "COLIVING"


class GenderPreference(str, enum.Enum):
    MALE = "MALE"
    FEMALE = "FEMALE"
    ANY = "ANY"


class RoomType(str, enum.Enum):
    SINGLE = "SINGLE"
    DOUBLE_SHARING = "DOUBLE_SHARING"
    TRIPLE_SHARING = "TRIPLE_SHARING"
    FOUR_SHARING = "FOUR_SHARING"
    PRIVATE = "PRIVATE"
    STUDIO = "STUDIO"


class FurnishingStatus(str, enum.Enum):
    FURNISHED = "FURNISHED"
    SEMI_FURNISHED = "SEMI_FURNISHED"
    UNFURNISHED = "UNFURNISHED"


class ListingStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    INACTIVE = "INACTIVE"
    ARCHIVED = "ARCHIVED"


class ReservationStatus(str, enum.Enum):
    HELD = "HELD"
    CONFIRMED = "CONFIRMED"
    CONVERTED_TO_OCCUPANCY = "CONVERTED_TO_OCCUPANCY"
    RELEASED = "RELEASED"
    EXPIRED = "EXPIRED"


class Property(Base):
    __tablename__ = "properties"
    __table_args__ = (
        Index("ix_properties_city_locality", "city", "locality"),
        Index("ix_properties_owner_status", "owner_id", "listing_status"),
        {"schema": "property"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profile.user_profiles.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    property_type: Mapped[PropertyType] = mapped_column(
        Enum(PropertyType, name="property_type", schema="property", create_type=False),
        nullable=False,
    )
    gender_preference: Mapped[GenderPreference] = mapped_column(
        Enum(GenderPreference, name="gender_preference", schema="property", create_type=False),
        nullable=False,
        server_default=text("'ANY'"),
    )
    address_line1: Mapped[str] = mapped_column(String(200), nullable=False)
    address_line2: Mapped[str | None] = mapped_column(String(200))
    locality: Mapped[str] = mapped_column(String(120), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    pincode: Mapped[str] = mapped_column(String(10), nullable=False)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    rules: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    contact_phone: Mapped[str | None] = mapped_column(String(20))
    listing_status: Mapped[ListingStatus] = mapped_column(
        Enum(ListingStatus, name="listing_status", schema="property", create_type=False),
        nullable=False,
        server_default=text("'DRAFT'"),
    )
    details_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PropertyImage(Base):
    __tablename__ = "property_images"
    __table_args__ = (
        Index(
            "uq_property_cover_image",
            "property_id",
            unique=True,
            postgresql_where=text("is_cover"),
        ),
        {"schema": "property"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property.properties.id", ondelete="CASCADE"),
        nullable=False,
    )
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    caption: Mapped[str | None] = mapped_column(String(200))
    display_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    is_cover: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (
        CheckConstraint("occupied_beds + reserved_beds <= total_beds", name="ck_rooms_capacity"),
        UniqueConstraint("property_id", "room_number", name="uq_rooms_property_room_number"),
        Index("ix_rooms_property_status", "property_id", "listing_status"),
        Index("ix_rooms_rent_type", "monthly_rent_paise", "room_type"),
        {"schema": "property"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("property.properties.id"), nullable=False)
    room_number: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    room_type: Mapped[RoomType] = mapped_column(
        Enum(RoomType, name="room_type", schema="property", create_type=False),
        nullable=False,
    )
    floor_number: Mapped[int | None] = mapped_column(SmallInteger)
    furnishing_status: Mapped[FurnishingStatus] = mapped_column(
        Enum(FurnishingStatus, name="furnishing_status", schema="property", create_type=False),
        nullable=False,
    )
    has_attached_bathroom: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    has_balcony: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    monthly_rent_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    security_deposit_paise: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    booking_deposit_paise: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_beds: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    occupied_beds: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    reserved_beds: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    available_from: Mapped[date | None] = mapped_column(Date)
    listing_status: Mapped[ListingStatus] = mapped_column(
        Enum(ListingStatus, name="listing_status", schema="property", create_type=False),
        nullable=False,
        server_default=text("'DRAFT'"),
    )
    details_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rent_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    availability_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RoomImage(Base):
    __tablename__ = "room_images"
    __table_args__ = {"schema": "property"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    room_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property.rooms.id", ondelete="CASCADE"),
        nullable=False,
    )
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    caption: Mapped[str | None] = mapped_column(String(200))
    display_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Amenity(Base):
    __tablename__ = "amenities"
    __table_args__ = {"schema": "property"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    name: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PropertyAmenity(Base):
    __tablename__ = "property_amenities"
    __table_args__ = {"schema": "property"}

    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property.properties.id", ondelete="CASCADE"),
        primary_key=True,
    )
    amenity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property.amenities.id"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class RoomAmenity(Base):
    __tablename__ = "room_amenities"
    __table_args__ = {"schema": "property"}

    room_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property.rooms.id", ondelete="CASCADE"),
        primary_key=True,
    )
    amenity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property.amenities.id"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class InventoryReservation(Base):
    __tablename__ = "room_inventory_reservations"
    __table_args__ = {"schema": "property"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    room_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("property.rooms.id"), nullable=False)
    booking_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, unique=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profile.user_profiles.id"),
        nullable=False,
    )
    beds: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("1"))
    status: Mapped[ReservationStatus] = mapped_column(
        Enum(
            ReservationStatus,
            name="inventory_reservation_status",
            schema="property",
            create_type=False,
        ),
        nullable=False,
        server_default=text("'HELD'"),
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class SavedProperty(Base):
    __tablename__ = "saved_properties"
    __table_args__ = {"schema": "property"}

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profile.user_profiles.id", ondelete="CASCADE"),
        primary_key=True,
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property.properties.id", ondelete="CASCADE"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class PropertyVisitEvent(Base):
    __tablename__ = "visit_events"
    __table_args__ = (
        Index("ix_visit_events_property_created", "property_id", "created_at"),
        Index("ix_visit_events_created_at", "created_at"),
        {"schema": "property"},
    )

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    property_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("property.properties.id", ondelete="CASCADE"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class PropertyReviewSummary(Base):
    __tablename__ = "v_property_review_summary"
    __table_args__ = {"schema": "analytics"}

    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    review_count: Mapped[int | None] = mapped_column(BigInteger)
    average_rating: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
