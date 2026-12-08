import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models import external_refs  # noqa: F401


class ComplaintStatus(str, enum.Enum):
    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    USER_CONFIRMED = "USER_CONFIRMED"


class ComplaintPriority(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


class ComplaintCategory(str, enum.Enum):
    WIFI = "WIFI"
    WATER = "WATER"
    ELECTRICITY = "ELECTRICITY"
    CLEANLINESS = "CLEANLINESS"
    FOOD = "FOOD"
    MAINTENANCE = "MAINTENANCE"
    SECURITY = "SECURITY"
    NOISE = "NOISE"
    OTHER = "OTHER"


class SentimentLabel(str, enum.Enum):
    POSITIVE = "POSITIVE"
    NEUTRAL = "NEUTRAL"
    NEGATIVE = "NEGATIVE"


class ClassificationStatus(str, enum.Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ReviewModerationStatus(str, enum.Enum):
    VISIBLE = "VISIBLE"
    HIDDEN = "HIDDEN"
    PENDING_REVIEW = "PENDING_REVIEW"


def _enum(enum_class: type[enum.Enum], name: str):
    return Enum(
        enum_class,
        name=name,
        schema="complaint",
        create_type=False,
        values_callable=lambda members: [member.value for member in members],
    )


class Complaint(Base):
    __tablename__ = "complaints"
    __table_args__ = (
        CheckConstraint(
            "classification_confidence IS NULL OR classification_confidence BETWEEN 0 AND 1",
            name="ck_complaints_classification_confidence",
        ),
        Index("ix_complaints_owner_status", "owner_id", "status", "created_at"),
        Index("ix_complaints_tenant_status", "tenant_id", "status", "created_at"),
        {"schema": "complaint"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profile.user_profiles.id"), nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profile.user_profiles.id"), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("property.properties.id"), nullable=False)
    room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("property.rooms.id"))
    booking_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("booking.bookings.id"), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[ComplaintCategory | None] = mapped_column(_enum(ComplaintCategory, "complaint_category"))
    predicted_category: Mapped[ComplaintCategory | None] = mapped_column(_enum(ComplaintCategory, "complaint_category"))
    priority: Mapped[ComplaintPriority] = mapped_column(
        _enum(ComplaintPriority, "complaint_priority"),
        nullable=False,
        server_default=text("'MEDIUM'"),
    )
    predicted_priority: Mapped[ComplaintPriority | None] = mapped_column(_enum(ComplaintPriority, "complaint_priority"))
    sentiment: Mapped[SentimentLabel | None] = mapped_column(_enum(SentimentLabel, "sentiment_label"))
    predicted_sentiment: Mapped[SentimentLabel | None] = mapped_column(_enum(SentimentLabel, "sentiment_label"))
    classification_confidence: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 4)
    )
    classification_model_version: Mapped[str | None] = mapped_column(String(80))
    classification_status: Mapped[ClassificationStatus] = mapped_column(
        _enum(ClassificationStatus, "classification_status"),
        nullable=False,
        server_default=text("'PENDING'"),
    )
    classification_attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    classification_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    classification_error_code: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[ComplaintStatus] = mapped_column(
        _enum(ComplaintStatus, "complaint_status"),
        nullable=False,
        server_default=text("'OPEN'"),
    )
    resolution_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    history: Mapped[list["ComplaintStatusHistory"]] = relationship(
        back_populates="complaint",
        order_by="ComplaintStatusHistory.created_at",
        lazy="selectin",
        cascade="all, delete-orphan",
    )
    attachments: Mapped[list["ComplaintAttachment"]] = relationship(
        back_populates="complaint",
        order_by="ComplaintAttachment.created_at",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class ComplaintStatusHistory(Base):
    __tablename__ = "complaint_status_history"
    __table_args__ = {"schema": "complaint"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    complaint_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("complaint.complaints.id", ondelete="CASCADE"),
        nullable=False,
    )
    from_status: Mapped[ComplaintStatus | None] = mapped_column(_enum(ComplaintStatus, "complaint_status"))
    to_status: Mapped[ComplaintStatus] = mapped_column(_enum(ComplaintStatus, "complaint_status"), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("profile.user_profiles.id"))
    actor_role: Mapped[str | None] = mapped_column(
        Enum(
            "TENANT",
            "OWNER",
            "ADMIN",
            name="app_role",
            schema="profile",
            create_type=False,
        )
    )
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    complaint: Mapped[Complaint] = relationship(back_populates="history")


class ComplaintAttachment(Base):
    __tablename__ = "complaint_attachments"
    __table_args__ = {"schema": "complaint"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    complaint_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("complaint.complaints.id", ondelete="CASCADE"),
        nullable=False,
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profile.user_profiles.id"), nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    complaint: Mapped[Complaint] = relationship(back_populates="attachments")


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("booking_id", name="uq_reviews_booking_id"),
        CheckConstraint("overall_rating BETWEEN 1 AND 5", name="ck_reviews_overall_rating"),
        CheckConstraint("cleanliness_rating IS NULL OR cleanliness_rating BETWEEN 1 AND 5", name="ck_reviews_cleanliness_rating"),
        CheckConstraint("food_rating IS NULL OR food_rating BETWEEN 1 AND 5", name="ck_reviews_food_rating"),
        CheckConstraint("wifi_rating IS NULL OR wifi_rating BETWEEN 1 AND 5", name="ck_reviews_wifi_rating"),
        CheckConstraint("maintenance_rating IS NULL OR maintenance_rating BETWEEN 1 AND 5", name="ck_reviews_maintenance_rating"),
        CheckConstraint("location_rating IS NULL OR location_rating BETWEEN 1 AND 5", name="ck_reviews_location_rating"),
        {"schema": "complaint"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    booking_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("booking.bookings.id"),
        nullable=False,
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("profile.user_profiles.id"), nullable=False)
    property_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("property.properties.id"), nullable=False)
    overall_rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    cleanliness_rating: Mapped[int | None] = mapped_column(SmallInteger)
    food_rating: Mapped[int | None] = mapped_column(SmallInteger)
    wifi_rating: Mapped[int | None] = mapped_column(SmallInteger)
    maintenance_rating: Mapped[int | None] = mapped_column(SmallInteger)
    location_rating: Mapped[int | None] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(Text)
    moderation_status: Mapped[ReviewModerationStatus] = mapped_column(
        _enum(ReviewModerationStatus, "review_moderation_status"),
        nullable=False,
        server_default=text("'VISIBLE'"),
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
