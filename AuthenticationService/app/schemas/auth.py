from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr

from app.schemas.profile import PublicUserResponse


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr
    full_name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    requested_role: str = Field(min_length=1, max_length=20)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: SecretStr


class RegistrationResult(BaseModel):
    user: PublicUserResponse
    email_confirmation_required: bool


class LoginResult(BaseModel):
    access_token: str
    expires_in: int
    user: PublicUserResponse


class RefreshResult(BaseModel):
    access_token: str
    expires_in: int
    user: PublicUserResponse
