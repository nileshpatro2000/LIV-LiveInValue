from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SERVICE_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "liv-api-gateway"
    app_environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    port: int = Field(default=8000, ge=1, le=65535)

    allowed_origins: str = "http://localhost:5173"
    jwt_jwks_url: str = Field(min_length=1)
    jwt_issuer: str = Field(min_length=1)
    jwt_audience: str = "authenticated"
    jwt_allowed_algorithms: str = "ES256,RS256"
    jwt_leeway_seconds: int = Field(default=30, ge=0, le=120)
    jwks_cache_seconds: int = Field(default=300, ge=1, le=3600)

    internal_service_key: str = Field(min_length=32)
    auth_service_url: str = Field(min_length=1)
    property_service_url: str = Field(min_length=1)
    booking_service_url: str = Field(min_length=1)
    complaint_service_url: str = Field(min_length=1)
    matching_service_url: str = Field(min_length=1)
    analytics_service_url: str = Field(min_length=1)

    http_connect_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    http_read_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    http_write_timeout_seconds: float = Field(default=15.0, gt=0, le=120)
    http_pool_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    rate_limit_auth_per_window: int = Field(default=15, ge=1, le=10000)
    rate_limit_write_per_window: int = Field(default=60, ge=1, le=50000)
    refresh_cookie_secure: bool = False
    refresh_cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    @field_validator(
        "auth_service_url",
        "property_service_url",
        "booking_service_url",
        "complaint_service_url",
        "matching_service_url",
        "analytics_service_url",
        "jwt_jwks_url",
        "jwt_issuer",
    )
    @classmethod
    def validate_http_url(cls, value: str) -> str:
        value = value.strip().rstrip("/")
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("must be an absolute HTTP(S) URL")
        return value

    @field_validator("allowed_origins")
    @classmethod
    def validate_origins(cls, value: str) -> str:
        origins = [origin.strip() for origin in value.split(",") if origin.strip()]
        if not origins:
            raise ValueError("at least one allowed origin is required")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                "*" in origin
                or parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.path
                or parsed.query
                or parsed.fragment
                or origin.endswith("/")
            ):
                raise ValueError("origins must be exact HTTP(S) origins without paths or wildcards")
        return ",".join(origins)

    @field_validator("jwt_allowed_algorithms")
    @classmethod
    def validate_algorithms(cls, value: str) -> str:
        algorithms = [algorithm.strip() for algorithm in value.split(",") if algorithm.strip()]
        supported = {"ES256", "RS256", "EdDSA"}
        if not algorithms or any(algorithm not in supported for algorithm in algorithms):
            raise ValueError("JWT algorithms must be selected from ES256, RS256, and EdDSA")
        return ",".join(dict.fromkeys(algorithms))

    @field_validator("refresh_cookie_samesite", mode="before")
    @classmethod
    def normalize_samesite(cls, value: str) -> str:
        return str(value).lower()

    @model_validator(mode="after")
    def validate_production_cookie(self) -> "Settings":
        if self.app_environment in {"staging", "production"}:
            if not self.refresh_cookie_secure:
                raise ValueError("REFRESH_COOKIE_SECURE must be true in staging and production")
            if any(urlsplit(origin).scheme != "https" for origin in self.allowed_origins_list):
                raise ValueError("staging and production CORS origins must use HTTPS")
        if self.refresh_cookie_samesite == "none" and not self.refresh_cookie_secure:
            raise ValueError("REFRESH_COOKIE_SECURE must be true with SameSite=None")
        return self

    @property
    def allowed_origins_list(self) -> frozenset[str]:
        return frozenset(origin.strip() for origin in self.allowed_origins.split(","))

    @property
    def jwt_algorithms(self) -> list[str]:
        return [algorithm.strip() for algorithm in self.jwt_allowed_algorithms.split(",")]

    @property
    def service_urls(self) -> dict[str, str]:
        return {
            "auth": self.auth_service_url,
            "property": self.property_service_url,
            "booking": self.booking_service_url,
            "complaint": self.complaint_service_url,
            "matching": self.matching_service_url,
            "analytics": self.analytics_service_url,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
