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

    app_name: str = "liv-analytics-service"
    app_environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    port: int = Field(default=8006, ge=1, le=65535)

    database_url: str = Field(min_length=1)
    migration_database_url: str | None = None
    internal_service_key: str = Field(min_length=32)
    jwt_jwks_url: str = Field(min_length=1)
    jwt_issuer: str = Field(min_length=1)
    jwt_audience: str = "authenticated"
    jwt_allowed_algorithms: str = "ES256,RS256"
    jwt_leeway_seconds: int = Field(default=30, ge=0, le=120)
    http_timeout_seconds: float = Field(default=5.0, gt=0, le=30)

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized.startswith(("postgresql://", "postgresql+asyncpg://")):
            raise ValueError("DATABASE_URL must use PostgreSQL")
        return normalized

    @field_validator("migration_database_url")
    @classmethod
    def validate_migration_database_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        normalized = value.strip()
        if not normalized.startswith(("postgresql://", "postgresql+asyncpg://")):
            raise ValueError("MIGRATION_DATABASE_URL must use PostgreSQL")
        return normalized

    @field_validator("jwt_jwks_url", "jwt_issuer")
    @classmethod
    def validate_http_urls(cls, value: str) -> str:
        normalized = value.strip().rstrip("/")
        parsed = urlsplit(normalized)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("must be an absolute HTTP(S) URL")
        return normalized

    @field_validator("internal_service_key")
    @classmethod
    def validate_internal_service_key(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("INTERNAL_SERVICE_KEY must contain at least 32 characters")
        return value

    @field_validator("jwt_allowed_algorithms")
    @classmethod
    def validate_algorithms(cls, value: str) -> str:
        algorithms = [item.strip() for item in value.split(",") if item.strip()]
        supported = {"ES256", "RS256", "EdDSA"}
        if not algorithms or any(item not in supported for item in algorithms):
            raise ValueError("JWT_ALLOWED_ALGORITHMS contains an unsupported algorithm")
        return ",".join(dict.fromkeys(algorithms))

    @property
    def jwt_algorithms(self) -> list[str]:
        return [item.strip() for item in self.jwt_allowed_algorithms.split(",")]


@lru_cache
def get_settings() -> Settings:
    return Settings()
