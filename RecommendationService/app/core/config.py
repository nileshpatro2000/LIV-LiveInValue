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

    app_name: str = "liv-recommendation-service"
    app_environment: Literal["development", "test", "staging", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    port: int = Field(default=8005, ge=1, le=65535)

    database_url: str = Field(min_length=1)
    internal_service_key: str = Field(min_length=32)
    property_service_url: str = Field(min_length=1)
    jwt_jwks_url: str = Field(min_length=1)
    jwt_issuer: str = Field(min_length=1)
    jwt_audience: str = "authenticated"
    jwt_allowed_algorithms: str = "ES256,RS256"

    model_artifact_path: Path = Path("artifacts/classifier.joblib")
    classification_timeout_seconds: float = Field(default=5.0, gt=0, le=30)
    property_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    max_candidates: int = Field(default=1000, ge=1, le=1000)

    @field_validator("property_service_url", "jwt_jwks_url", "jwt_issuer")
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
        values = [item.strip() for item in value.split(",") if item.strip()]
        allowed = {"ES256", "RS256", "EdDSA"}
        if not values or any(item not in allowed for item in values):
            raise ValueError("JWT_ALLOWED_ALGORITHMS contains an unsupported algorithm")
        return ",".join(dict.fromkeys(values))

    @property
    def jwt_algorithms(self) -> list[str]:
        return [item.strip() for item in self.jwt_allowed_algorithms.split(",")]

    @property
    def resolved_model_artifact_path(self) -> Path:
        path = self.model_artifact_path
        return path if path.is_absolute() else SERVICE_ROOT / path


@lru_cache
def get_settings() -> Settings:
    return Settings()
