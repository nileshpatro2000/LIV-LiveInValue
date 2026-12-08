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

    app_name: str = "liv-property-service"
    app_environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    port: int = Field(default=8002, ge=1, le=65535)

    database_url: str = Field(min_length=1)
    internal_service_key: str = Field(min_length=32)

    supabase_url: str = Field(min_length=1)
    supabase_secret_key: str = Field(min_length=1)
    supabase_jwks_url: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str = "authenticated"
    jwt_allowed_algorithms: str = "ES256,RS256"

    property_media_bucket: str = "property-media"
    upload_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1, le=10 * 1024 * 1024)
    upload_allowed_mime_types: str = "image/jpeg,image/png,image/webp"
    signed_url_expires_seconds: int = Field(default=300, ge=60, le=3600)
    unfinalized_upload_retention_hours: int = Field(default=24, ge=1, le=720)
    media_cleanup_interval_seconds: int = Field(default=3600, ge=60, le=86400)
    media_cleanup_batch_size: int = Field(default=100, ge=1, le=1000)
    freshness_fresh_days: int = Field(default=30, ge=0, le=365)
    freshness_needs_update_days: int = Field(default=45, ge=1, le=730)
    inventory_cleanup_interval_seconds: int = Field(default=30, ge=5, le=3600)
    inventory_cleanup_batch_size: int = Field(default=100, ge=1, le=1000)
    inventory_hold_minutes: int = Field(default=30, ge=1, le=120)
    supabase_http_timeout_seconds: float = Field(default=15.0, gt=0, le=120)

    @field_validator("supabase_url")
    @classmethod
    def validate_supabase_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("SUPABASE_URL must be an absolute HTTP(S) URL")
        return value

    @field_validator("supabase_jwks_url", "supabase_jwt_issuer")
    @classmethod
    def normalize_optional_url(cls, value: str | None) -> str | None:
        return value.strip().rstrip("/") if value else None

    @field_validator("jwt_allowed_algorithms")
    @classmethod
    def validate_algorithms(cls, value: str) -> str:
        algorithms = [item.strip() for item in value.split(",") if item.strip()]
        if not algorithms or any(item not in {"ES256", "RS256", "EdDSA"} for item in algorithms):
            raise ValueError("JWT algorithms must be selected from ES256, RS256, and EdDSA")
        return ",".join(dict.fromkeys(algorithms))

    @field_validator("property_media_bucket")
    @classmethod
    def validate_bucket_name(cls, value: str) -> str:
        if not value or "/" in value or "\\" in value:
            raise ValueError("PROPERTY_MEDIA_BUCKET must be one bucket name")
        return value

    @field_validator("freshness_needs_update_days")
    @classmethod
    def needs_update_after_freshness(cls, value: int, info) -> int:
        fresh_days = info.data.get("freshness_fresh_days", 30)
        if value < fresh_days:
            raise ValueError("FRESHNESS_NEEDS_UPDATE_DAYS must be at least FRESHNESS_FRESH_DAYS")
        return value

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
    def upload_allowed_mime_types_list(self) -> frozenset[str]:
        values = {item.strip().lower() for item in self.upload_allowed_mime_types.split(",") if item.strip()}
        return frozenset(values)


@lru_cache
def get_settings() -> Settings:
    return Settings()
