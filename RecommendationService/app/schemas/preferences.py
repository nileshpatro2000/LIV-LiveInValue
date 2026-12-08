import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.intelligence import PropertyRoomType


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PreferenceWrite(StrictModel):
    city: str = Field(min_length=1, max_length=100)
    minimum_budget_paise: int | None = Field(default=None, ge=0, le=9_223_372_036_854_775_807)
    maximum_budget_paise: int | None = Field(default=None, ge=0, le=9_223_372_036_854_775_807)
    strict_budget: bool = False
    preferred_locations: list[str] = Field(default_factory=list, max_length=20)
    room_types: list[PropertyRoomType] = Field(default_factory=list, max_length=6)
    required_amenity_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
    optional_amenity_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
    available_from: date | None = None

    @field_validator("city")
    @classmethod
    def normalize_city(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("city must not be blank")
        return normalized

    @field_validator("preferred_locations")
    @classmethod
    def validate_locations(cls, values: list[str]) -> list[str]:
        normalized = [value.strip() for value in values]
        if any(not value for value in normalized):
            raise ValueError("preferred locations must not be blank")
        if len({value.casefold() for value in normalized}) != len(normalized):
            raise ValueError("preferred locations must not contain duplicates")
        return normalized

    @field_validator("room_types")
    @classmethod
    def unique_room_types(cls, values: list[PropertyRoomType]) -> list[PropertyRoomType]:
        if len(set(values)) != len(values):
            raise ValueError("room_types must not contain duplicates")
        return values

    @field_validator("required_amenity_ids", "optional_amenity_ids")
    @classmethod
    def unique_amenities(cls, values: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(values)) != len(values):
            raise ValueError("amenity IDs must not contain duplicates")
        return values

    @model_validator(mode="after")
    def validate_preferences(self) -> "PreferenceWrite":
        if (
            self.minimum_budget_paise is not None
            and self.maximum_budget_paise is not None
            and self.maximum_budget_paise < self.minimum_budget_paise
        ):
            raise ValueError("maximum_budget_paise must be greater than or equal to minimum_budget_paise")
        if set(self.required_amenity_ids).intersection(self.optional_amenity_ids):
            raise ValueError("an amenity cannot be both required and optional")
        return self


class PreferenceRead(BaseModel):
    id: uuid.UUID
    city: str
    minimum_budget_paise: int | None
    maximum_budget_paise: int | None
    strict_budget: bool
    preferred_locations: list[str]
    room_types: list[PropertyRoomType]
    required_amenity_ids: list[uuid.UUID]
    optional_amenity_ids: list[uuid.UUID]
    available_from: date | None
    created_at: datetime
    updated_at: datetime
