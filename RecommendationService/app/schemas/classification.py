import uuid

from pydantic import Field, field_validator

from app.models.intelligence import ComplaintCategory, ComplaintPriority, SentimentLabel
from app.schemas.preferences import StrictModel


class ComplaintClassificationRequest(StrictModel):
    complaint_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=10000)

    @field_validator("title", "description")
    @classmethod
    def validate_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("text must not be blank")
        return normalized


class ComplaintClassificationResponse(StrictModel):
    complaint_id: uuid.UUID
    predicted_category: ComplaintCategory
    category_confidence: float = Field(ge=0, le=1)
    predicted_sentiment: SentimentLabel
    sentiment_score: float = Field(ge=-1, le=1)
    predicted_priority: ComplaintPriority
    model_version: str
