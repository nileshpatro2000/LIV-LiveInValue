import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    BigInteger,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models import external_refs  # noqa: F401


class PropertyRoomType(str, enum.Enum):
    SINGLE = "SINGLE"
    DOUBLE_SHARING = "DOUBLE_SHARING"
    TRIPLE_SHARING = "TRIPLE_SHARING"
    FOUR_SHARING = "FOUR_SHARING"
    PRIVATE = "PRIVATE"
    STUDIO = "STUDIO"


class MatchingRunStatus(str, enum.Enum):
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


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


class ComplaintPriority(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    URGENT = "URGENT"


def _enum(enum_class: type[enum.Enum], name: str, schema: str):
    return Enum(
        enum_class,
        name=name,
        schema=schema,
        create_type=False,
        values_callable=lambda members: [member.value for member in members],
    )


class UserPreference(Base):
    __tablename__ = "user_preferences"
    __table_args__ = (
        {"schema": "intelligence"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profile.user_profiles.id"), nullable=False, unique=True
    )
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    minimum_budget_paise: Mapped[int | None] = mapped_column(BigInteger)
    maximum_budget_paise: Mapped[int | None] = mapped_column(BigInteger)
    available_from: Mapped[date | None] = mapped_column(Date)
    strict_budget: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    locations: Mapped[list["PreferenceLocation"]] = relationship(
        cascade="all, delete-orphan", order_by="PreferenceLocation.priority_order"
    )
    room_types: Mapped[list["PreferenceRoomType"]] = relationship(cascade="all, delete-orphan")
    amenities: Mapped[list["PreferenceAmenity"]] = relationship(cascade="all, delete-orphan")


class PreferenceLocation(Base):
    __tablename__ = "preference_locations"
    __table_args__ = ({"schema": "intelligence"},)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    preference_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("intelligence.user_preferences.id", ondelete="CASCADE"),
        nullable=False,
    )
    locality: Mapped[str] = mapped_column(String(120), nullable=False)
    priority_order: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PreferenceRoomType(Base):
    __tablename__ = "preference_room_types"
    __table_args__ = ({"schema": "intelligence"},)

    preference_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("intelligence.user_preferences.id", ondelete="CASCADE"),
        primary_key=True,
    )
    room_type: Mapped[PropertyRoomType] = mapped_column(
        _enum(PropertyRoomType, "room_type", "property"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PreferenceAmenity(Base):
    __tablename__ = "preference_amenities"
    __table_args__ = ({"schema": "intelligence"},)

    preference_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("intelligence.user_preferences.id", ondelete="CASCADE"),
        primary_key=True,
    )
    amenity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("property.amenities.id"), primary_key=True
    )
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MatchingConfiguration(Base):
    __tablename__ = "matching_configurations"
    __table_args__ = ({"schema": "intelligence"},)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    version: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    weights: Mapped[dict[str, int]] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profile.user_profiles.id")
    )


class MatchingRun(Base):
    __tablename__ = "matching_runs"
    __table_args__ = ({"schema": "intelligence"},)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profile.user_profiles.id"), nullable=False
    )
    configuration_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("intelligence.matching_configurations.id"), nullable=False
    )
    filters_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    status: Mapped[MatchingRunStatus] = mapped_column(
        _enum(MatchingRunStatus, "matching_run_status", "intelligence"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    configuration: Mapped[MatchingConfiguration] = relationship()


class MatchingResult(Base):
    __tablename__ = "matching_results"
    __table_args__ = (
        UniqueConstraint("run_id", "room_id", name="uq_matching_results_run_room"),
        {"schema": "intelligence"},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("intelligence.matching_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    property_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("property.properties.id"), nullable=False
    )
    room_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("property.rooms.id"), nullable=False
    )
    total_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    component_scores: Mapped[dict[str, float]] = mapped_column(JSONB, nullable=False)
    explanations: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    rank: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ComplaintClassificationResult(Base):
    __tablename__ = "complaint_classification_results"
    __table_args__ = ({"schema": "intelligence"},)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    complaint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    input_text_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    predicted_category: Mapped[ComplaintCategory | None] = mapped_column(
        _enum(ComplaintCategory, "complaint_category", "complaint")
    )
    category_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    predicted_sentiment: Mapped[SentimentLabel | None] = mapped_column(
        _enum(SentimentLabel, "sentiment_label", "complaint")
    )
    sentiment_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    predicted_priority: Mapped[ComplaintPriority | None] = mapped_column(
        _enum(ComplaintPriority, "complaint_priority", "complaint")
    )
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    features_summary: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
