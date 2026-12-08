from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SERVICE_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "liv-authentication-service"
    app_environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    port: int = Field(default=8001, ge=1, le=65535)

    supabase_url: str = Field(min_length=1)
    supabase_publishable_key: str = Field(min_length=1)
    supabase_secret_key: str = Field(min_length=1)
    supabase_jwks_url: str = Field(min_length=1)
    supabase_jwt_issuer: str = Field(min_length=1)
    supabase_jwt_audience: str = "authenticated"

    database_url: str = Field(min_length=1)
    internal_service_key: str = Field(min_length=32)

    auth_email_confirmation_required: bool = True
    refresh_cookie_secure: bool = False
    refresh_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    supabase_timeout_seconds: float = Field(default=8.0, gt=0, le=60)

    @field_validator("refresh_cookie_samesite", mode="before")
    @classmethod
    def normalize_samesite(cls, value: str) -> str:
        return value.lower()

    @field_validator("supabase_url", "supabase_jwks_url", "supabase_jwt_issuer")
    @classmethod
    def trim_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
