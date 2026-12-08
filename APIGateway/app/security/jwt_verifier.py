import asyncio
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
import jwt

from app.core.config import Settings
from app.core.errors import AppError

VALID_ROLES = {"TENANT", "OWNER", "ADMIN"}
ACTIVE_STATUS = "ACTIVE"


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    role: str
    access_token: str


class JwksProvider:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self._settings = settings
        self._client = client
        self._keys: dict[str, dict[str, Any]] = {}
        self._expires_at = 0.0
        self._last_fetch_at = 0.0
        self._lock = asyncio.Lock()

    async def key_for(self, kid: str) -> jwt.PyJWK:
        now = time.monotonic()
        if now < self._expires_at and kid in self._keys:
            return self._to_key(self._keys[kid])

        async with self._lock:
            now = time.monotonic()
            if now < self._expires_at and kid in self._keys:
                return self._to_key(self._keys[kid])
            if now < self._expires_at and now - self._last_fetch_at < 1.0:
                raise AppError("UNAUTHENTICATED", "Bearer token signing key is unknown", 401)
            try:
                response = await self._client.get(self._settings.jwt_jwks_url)
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                raise AppError(
                    "DEPENDENCY_UNAVAILABLE",
                    "JWT signing keys could not be retrieved",
                    503,
                ) from exc

            keys = payload.get("keys") if isinstance(payload, dict) else None
            if not isinstance(keys, list):
                raise AppError(
                    "DEPENDENCY_UNAVAILABLE",
                    "JWT signing key response is invalid",
                    503,
                )
            self._keys = {
                item["kid"]: item
                for item in keys
                if isinstance(item, dict)
                and isinstance(item.get("kid"), str)
                and item.get("use", "sig") == "sig"
            }
            self._last_fetch_at = time.monotonic()
            self._expires_at = self._last_fetch_at + self._settings.jwks_cache_seconds
            jwk = self._keys.get(kid)
            if jwk is None:
                raise AppError("UNAUTHENTICATED", "Bearer token signing key is unknown", 401)
            return self._to_key(jwk)

    def _to_key(self, jwk: dict[str, Any]) -> jwt.PyJWK:
        try:
            key = jwt.PyJWK.from_dict(jwk)
        except (jwt.PyJWTError, ValueError, TypeError) as exc:
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "JWT signing key is invalid",
                503,
            ) from exc
        if key.algorithm_name not in self._settings.jwt_algorithms:
            raise AppError("UNAUTHENTICATED", "Bearer token algorithm is not allowed", 401)
        return key


async def verify_access_token(
    token: str,
    provider: JwksProvider,
    settings: Settings,
) -> Principal:
    if not token or len(token) > 16384:
        raise AppError("UNAUTHENTICATED", "A valid bearer token is required", 401)
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise AppError("UNAUTHENTICATED", "Bearer token is invalid", 401) from exc

    algorithm = header.get("alg")
    kid = header.get("kid")
    if (
        algorithm not in settings.jwt_algorithms
        or not isinstance(kid, str)
        or not kid
    ):
        raise AppError("UNAUTHENTICATED", "Bearer token signing key is invalid", 401)

    key = await provider.key_for(kid)
    if key.algorithm_name != algorithm:
        raise AppError("UNAUTHENTICATED", "Bearer token algorithm is invalid", 401)

    try:
        claims = jwt.decode(
            token,
            key.key,
            algorithms=[algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            leeway=settings.jwt_leeway_seconds,
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
        user_id = uuid.UUID(str(claims["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError) as exc:
        raise AppError("UNAUTHENTICATED", "Bearer token is invalid or expired", 401) from exc

    metadata = claims.get("app_metadata")
    role = metadata.get("role") if isinstance(metadata, dict) else None
    if role not in VALID_ROLES:
        raise AppError("FORBIDDEN", "Trusted user role is missing or invalid", 403)
    return Principal(user_id=user_id, role=role, access_token=token)


async def verify_current_authorization(
    principal: Principal,
    client: httpx.AsyncClient,
    settings: Settings,
    request_id: str,
) -> None:
    try:
        response = await client.get(
            f"{settings.auth_service_url}/internal/users/{principal.user_id}/authorization-context",
            headers={
                "X-Internal-Service-Key": settings.internal_service_key,
                "X-Request-ID": request_id,
            },
        )
    except httpx.HTTPError as exc:
        raise AppError(
            "DEPENDENCY_UNAVAILABLE",
            "Current account authorization could not be checked",
            503,
        ) from exc

    if response.status_code == 404:
        raise AppError("UNAUTHENTICATED", "Account was not found", 401)
    if response.status_code in {401, 403}:
        raise AppError("FORBIDDEN", "Current account authorization was denied", 403)
    if response.is_error:
        raise AppError(
            "DEPENDENCY_UNAVAILABLE",
            "Current account authorization could not be checked",
            503,
        )
    try:
        payload = response.json()
        context = payload.get("data") if isinstance(payload, dict) else None
    except ValueError as exc:
        raise AppError(
            "DEPENDENCY_UNAVAILABLE",
            "Current account authorization response is invalid",
            503,
        ) from exc
    if not isinstance(context, dict):
        raise AppError(
            "DEPENDENCY_UNAVAILABLE",
            "Current account authorization response is invalid",
            503,
        )
    if context.get("user_id") != str(principal.user_id):
        raise AppError("FORBIDDEN", "Account identity could not be verified", 403)
    if context.get("role") != principal.role:
        raise AppError("FORBIDDEN", "Auth role and profile role do not match", 403)
    if context.get("account_status") != ACTIVE_STATUS:
        raise AppError("ACCOUNT_SUSPENDED", "This account is not active", 403)
