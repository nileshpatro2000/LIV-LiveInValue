import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.complaint import (
    ClassificationStatus,
    ComplaintCategory,
    ComplaintPriority,
    ComplaintStatus,
    SentimentLabel,
)

ShortText = Annotated[str, Field(min_length=1, max_length=160)]
NoteText = Annotated[str, Field(min_length=1, max_length=2000)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ComplaintCreate(StrictModel):
    booking_id: uuid.UUID
    title: ShortText
    description: Annotated[str, Field(min_length=1, max_length=10000)]


class OptionalNote(StrictModel):
    note: Annotated[str, Field(max_length=2000)] | None = None
    audit_reason: NoteText | None = None


class ResolveComplaint(StrictModel):
    resolution_note: NoteText
    audit_reason: NoteText | None = None


class ConfirmComplaint(StrictModel):
    feedback_note: Annotated[str, Field(max_length=2000)] | None = None
    audit_reason: NoteText | None = None


class ReopenComplaint(StrictModel):
    reason: NoteText
    audit_reason: NoteText | None = None


class AttachmentUploadRequest(StrictModel):
    file_name: Annotated[str, Field(min_length=1, max_length=255)]
    content_type: Annotated[str, Field(min_length=1, max_length=120)]
    file_size_bytes: Annotated[int, Field(gt=0, le=10 * 1024 * 1024)]


class AttachmentFinalizeRequest(AttachmentUploadRequest):
    storage_path: Annotated[str, Field(min_length=1, max_length=1000)]


class ClassificationResult(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    complaint_id: uuid.UUID
    predicted_category: ComplaintCategory
    category_confidence: Annotated[Decimal, Field(ge=0, le=1)]
    predicted_sentiment: SentimentLabel
    sentiment_score: Annotated[Decimal, Field(ge=-1, le=1)]
    predicted_priority: ComplaintPriority
    model_version: Annotated[str, Field(min_length=1, max_length=80)]


class ComplaintListQuery(StrictModel):
    status: ComplaintStatus | None = None
    priority: ComplaintPriority | None = None
    category: ComplaintCategory | None = None


class ReviewCreate(StrictModel):
    booking_id: uuid.UUID
    overall_rating: Annotated[int, Field(ge=1, le=5)]
    cleanliness_rating: Annotated[int, Field(ge=1, le=5)] | None = None
    food_rating: Annotated[int, Field(ge=1, le=5)] | None = None
    wifi_rating: Annotated[int, Field(ge=1, le=5)] | None = None
    maintenance_rating: Annotated[int, Field(ge=1, le=5)] | None = None
    location_rating: Annotated[int, Field(ge=1, le=5)] | None = None
    comment: Annotated[str, Field(max_length=5000)] | None = None


class ReviewUpdate(StrictModel):
    overall_rating: Annotated[int, Field(ge=1, le=5)] | None = None
    cleanliness_rating: Annotated[int, Field(ge=1, le=5)] | None = None
    food_rating: Annotated[int, Field(ge=1, le=5)] | None = None
    wifi_rating: Annotated[int, Field(ge=1, le=5)] | None = None
    maintenance_rating: Annotated[int, Field(ge=1, le=5)] | None = None
    location_rating: Annotated[int, Field(ge=1, le=5)] | None = None
    comment: Annotated[str, Field(max_length=5000)] | None = None

    @model_validator(mode="after")
    def require_a_change(self):
        if not self.model_fields_set:
            raise ValueError("At least one review field must be provided.")
        if "overall_rating" in self.model_fields_set and self.overall_rating is None:
            raise ValueError("overall_rating cannot be cleared.")
        return self


class ComplaintHistoryItem(BaseModel):
    id: uuid.UUID
    from_status: ComplaintStatus | None
    to_status: ComplaintStatus
    actor_user_id: uuid.UUID | None
    actor_role: str | None
    note: str | None
    created_at: datetime


class AttachmentItem(BaseModel):
    id: uuid.UUID
    file_name: str
    content_type: str
    file_size_bytes: int
    download_url: str
    created_at: datetime


class ReviewOut(BaseModel):
    id: uuid.UUID
    booking_id: uuid.UUID
    tenant_id: uuid.UUID
    property_id: uuid.UUID
    overall_rating: int
    cleanliness_rating: int | None
    food_rating: int | None
    wifi_rating: int | None
    maintenance_rating: int | None
    location_rating: int | None
    comment: str | None
    moderation_status: str
    created_at: datetime
    updated_at: datetime
