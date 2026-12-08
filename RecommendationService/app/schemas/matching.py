import uuid
from datetime import date, datetime
from typing import Any

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.models.intelligence import PropertyRoomType
from app.schemas.preferences import StrictModel


class MatchingFiltersOverride(StrictModel):
    city: str | None = Field(default=None, min_length=1, max_length=100)
    minimum_budget_paise: int | None = Field(default=None, ge=0, le=9_223_372_036_854_775_807)
    maximum_budget_paise: int | None = Field(default=None, ge=0, le=9_223_372_036_854_775_807)
    strict_budget: bool | None = None
    preferred_locations: list[str] | None = Field(default=None, max_length=20)
    room_types: list[PropertyRoomType] | None = Field(default=None, max_length=6)
    required_amenity_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)
    optional_amenity_ids: list[uuid.UUID] | None = Field(default=None, max_length=50)
    available_from: date | None = None
    property_types: list[str] = Field(default_factory=list, max_length=4)
    freshness: list[str] = Field(default_factory=list, max_length=3)

    @field_validator("city")
    @classmethod
    def normalize_city(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("city must not be blank")
        return normalized

    @field_validator("preferred_locations")
    @classmethod
    def validate_locations(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        normalized = [value.strip() for value in values]
        if any(not value for value in normalized):
            raise ValueError("preferred locations must not be blank")
        if len({value.casefold() for value in normalized}) != len(normalized):
            raise ValueError("preferred locations must not contain duplicates")
        return normalized

    @field_validator("room_types")
    @classmethod
    def unique_room_types(cls, values: list[PropertyRoomType] | None) -> list[PropertyRoomType] | None:
        if values is not None and len(set(values)) != len(values):
            raise ValueError("room_types must not contain duplicates")
        return values

    @field_validator("required_amenity_ids", "optional_amenity_ids")
    @classmethod
    def unique_amenities(cls, values: list[uuid.UUID] | None) -> list[uuid.UUID] | None:
        if values is not None and len(set(values)) != len(values):
            raise ValueError("amenity IDs must not contain duplicates")
        return values

    @field_validator("property_types")
    @classmethod
    def validate_property_types(cls, values: list[str]) -> list[str]:
        allowed = {"PG", "FLAT", "HOSTEL", "COLIVING"}
        normalized = [value.upper() for value in values]
        if len(set(normalized)) != len(normalized) or any(value not in allowed for value in normalized):
            raise ValueError("property_types contains an unsupported or duplicate value")
        return normalized

    @field_validator("freshness")
    @classmethod
    def validate_freshness(cls, values: list[str]) -> list[str]:
        allowed = {"FRESH", "NEEDS_UPDATE", "STALE"}
        normalized = [value.upper() for value in values]
        if len(set(normalized)) != len(normalized) or any(value not in allowed for value in normalized):
            raise ValueError("freshness contains an unsupported or duplicate value")
        return normalized

    @model_validator(mode="after")
    def validate_ranges(self) -> "MatchingFiltersOverride":
        if (
            self.minimum_budget_paise is not None
            and self.maximum_budget_paise is not None
            and self.maximum_budget_paise < self.minimum_budget_paise
        ):
            raise ValueError("maximum_budget_paise must be greater than or equal to minimum_budget_paise")
        if (
            self.required_amenity_ids is not None
            and self.optional_amenity_ids is not None
            and set(self.required_amenity_ids).intersection(self.optional_amenity_ids)
        ):
            raise ValueError("an amenity cannot be both required and optional")
        return self


class MatchingRunCreate(StrictModel):
    filters_override: MatchingFiltersOverride | None = None
    limit: int = Field(default=20, ge=1, le=100)


class CandidateFreshness(StrictModel):
    overall: str
    details: str | None = None
    rent: str | None = None
    availability: str | None = None
    last_verified_at: datetime | None = None


class CandidateAmenity(StrictModel):
    model_config = ConfigDict(extra="ignore")

    id: uuid.UUID
    name: str | None = None


class PropertyCandidate(StrictModel):
    model_config = ConfigDict(extra="ignore")

    property_id: uuid.UUID
    property_name: str
    room_id: uuid.UUID
    room_number: str
    room_type: PropertyRoomType
    monthly_rent_paise: int = Field(ge=0)
    available_beds: int = Field(ge=0)
    available_from: date | None = None
    amenities: list[CandidateAmenity] = Field(default_factory=list)
    property_type: str
    locality: str
    city: str
    average_rating: float = Field(ge=0, le=5)
    review_count: int = Field(ge=0)
    freshness: CandidateFreshness


class MatchingResultRead(StrictModel):
    rank: int
    property_id: uuid.UUID
    room_id: uuid.UUID
    total_score: float
    component_scores: dict[str, float]
    explanations: list[str]
    property_name: str
    room_number: str
    room_type: PropertyRoomType
    monthly_rent_paise: int
    available_beds: int
    available_from: date | None
    amenities: list[CandidateAmenity]
    property_type: str
    locality: str
    city: str
    average_rating: float
    review_count: int
    freshness: CandidateFreshness


class MatchingRunSummary(StrictModel):
    run_id: uuid.UUID
    configuration_version: str
    status: str
    created_at: datetime
    completed_at: datetime | None
    filters_snapshot: dict[str, Any]


class MatchingResultsRead(StrictModel):
    run_id: uuid.UUID
    configuration_version: str
    results: list[MatchingResultRead]
