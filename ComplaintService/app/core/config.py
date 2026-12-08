from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SERVICE_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "liv-complaint-service"
    app_environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    port: int = Field(default=8004, ge=1, le=65535)

    database_url: str = Field(min_length=1)
    internal_service_key: str = Field(min_length=32)
    supabase_url: str = Field(min_length=1)
    supabase_secret_key: str = Field(min_length=1)
    supabase_jwks_url: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str = "authenticated"
    jwt_allowed_algorithms: str = "ES256,RS256"

    booking_service_url: str = Field(min_length=1)
    intelligence_service_url: str = Field(min_length=1)
    complaint_attachments_bucket: str = "complaint-attachments"
    upload_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1, le=10 * 1024 * 1024)
    upload_allowed_mime_types: str = "image/jpeg,image/png,image/webp,application/pdf"
    signed_url_expires_seconds: int = Field(default=300, ge=60, le=3600)
    unfinalized_upload_retention_hours: int = Field(default=24, ge=1, le=720)
    attachment_cleanup_batch_size: int = Field(default=100, ge=1, le=1000)
    classification_max_attempts: int = Field(default=2, ge=1, le=5)
    http_timeout_seconds: float = Field(default=10.0, gt=0, le=60)

    @field_validator("supabase_url", "booking_service_url", "intelligence_service_url")
    @classmethod
    def validate_http_urls(cls, value: str) -> str:
        normalized = value.strip().rstrip("/")
        parsed = urlsplit(normalized)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("must be an absolute HTTP(S) URL")
        return normalized

    @field_validator("supabase_jwks_url", "supabase_jwt_issuer")
    @classmethod
    def normalize_optional_urls(cls, value: str | None) -> str | None:
        return value.strip().rstrip("/") if value else None

    @field_validator("internal_service_key")
    @classmethod
    def validate_internal_service_key(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("INTERNAL_SERVICE_KEY must contain at least 32 characters")
        return value

    @field_validator("complaint_attachments_bucket")
    @classmethod
    def validate_bucket_name(cls, value: str) -> str:
        if not value or "/" in value or "\\" in value:
            raise ValueError("COMPLAINT_ATTACHMENTS_BUCKET must be one bucket name")
        return value

    @field_validator("jwt_allowed_algorithms")
    @classmethod
    def validate_algorithms(cls, value: str) -> str:
        values = [item.strip() for item in value.split(",") if item.strip()]
        allowed = {"ES256", "RS256", "EdDSA"}
        if not values or any(item not in allowed for item in values):
            raise ValueError("JWT_ALLOWED_ALGORITHMS contains an unsupported algorithm")
        return ",".join(dict.fromkeys(values))

    @property
    def jwks_url(self) -> str:
        return self.supabase_jwks_url or f"{self.supabase_url}/auth/v1/.well-known/jwks.json"

    @property
    def jwt_issuer(self) -> str:
        return self.supabase_jwt_issuer or f"{self.supabase_url}/auth/v1"

    @property
    def jwt_algorithms(self) -> list[str]:
        return [item.strip() for item in self.jwt_allowed_algorithms.split(",")]

    @property
    def upload_allowed_mime_types_set(self) -> frozenset[str]:
        return frozenset(
            item.strip().lower()
            for item in self.upload_allowed_mime_types.split(",")
            if item.strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
