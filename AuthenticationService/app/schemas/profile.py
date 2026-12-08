import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.models.user_profile import AccountStatus, AppRole


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    phone: str | None
    city: str | None
    state: str | None
    profile_image_path: str | None
    role: AppRole
    account_status: AccountStatus
    email_verified_at: datetime | None
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PublicUserResponse(BaseModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    phone: str | None
    role: AppRole
    account_status: AccountStatus

    @classmethod
    def from_profile(cls, profile: object) -> "PublicUserResponse":
        return cls.model_validate(profile, from_attributes=True)


class ProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    profile_image_path: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def full_name_must_not_be_null(self) -> "ProfilePatch":
        if "full_name" in self.model_fields_set and self.full_name is None:
            raise ValueError("full_name cannot be null")
        return self


class AdminStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_status: AccountStatus
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def reason_must_not_be_blank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("reason cannot be blank")
        return normalized
