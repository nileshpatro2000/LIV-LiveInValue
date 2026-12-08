from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SERVICE_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "liv-booking-service"
    app_environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    port: int = Field(default=8003, ge=1, le=65535)

    database_url: str = Field(min_length=1)
    internal_service_key: str = Field(min_length=32)

    supabase_url: str = Field(min_length=1)
    supabase_jwks_url: str | None = None
    supabase_jwt_issuer: str | None = None
    supabase_jwt_audience: str = "authenticated"
    jwt_allowed_algorithms: str = "ES256,RS256"

    property_service_url: str = Field(min_length=1)
    payment_mode: Literal["test", "mock"] = "mock"
    razorpay_key_id: str | None = None
    razorpay_key_secret: str | None = None
    razorpay_webhook_secret: str | None = None
    reservation_hold_seconds: int = Field(default=1800, ge=60, le=7200)
    http_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    reconciliation_interval_seconds: int = Field(default=60, ge=10, le=3600)
    reconciliation_batch_size: int = Field(default=50, ge=1, le=500)

    @model_validator(mode="after")
    def validate_integrations(self) -> "Settings":
        for field_name in ("supabase_url", "property_service_url"):
            parsed = urlsplit(getattr(self, field_name).rstrip("/"))
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError(f"{field_name.upper()} must be an absolute HTTP(S) URL")
        if self.payment_mode == "mock" and self.app_environment not in {"development", "test"}:
            raise ValueError("Mock payments are forbidden outside development/test")
        if self.payment_mode == "test" and not all(
            (self.razorpay_key_id, self.razorpay_key_secret, self.razorpay_webhook_secret)
        ):
            raise ValueError("Razorpay test mode requires all three Razorpay credentials")
        return self

    @property
    def jwks_url(self) -> str:
        return self.supabase_jwks_url or f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"

    @property
    def jwt_issuer(self) -> str:
        return self.supabase_jwt_issuer or f"{self.supabase_url.rstrip('/')}/auth/v1"

    @property
    def jwt_algorithms(self) -> list[str]:
        values = [value.strip() for value in self.jwt_allowed_algorithms.split(",") if value.strip()]
        if not values or any(value not in {"ES256", "RS256", "EdDSA"} for value in values):
            raise ValueError("JWT_ALLOWED_ALGORITHMS contains an unsupported algorithm")
        return list(dict.fromkeys(values))


@lru_cache
def get_settings() -> Settings:
    return Settings()
