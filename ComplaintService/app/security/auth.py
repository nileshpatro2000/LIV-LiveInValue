import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
import jwt
from jwt import PyJWK

from app.core.config import Settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    role: str


class JwtVerifier:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client
        self._keys: dict[str, Any] = {}
        self._expires_at = 0.0
        self._lock = asyncio.Lock()

    async def verify(self, token: str) -> Principal:
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if header.get("alg") not in self.settings.jwt_algorithms or not kid:
                raise AppError("UNAUTHENTICATED", "Invalid access token.", 401)
            key = await self._signing_key(kid)
            claims = jwt.decode(
                token,
                key,
                algorithms=self.settings.jwt_algorithms,
                audience=self.settings.supabase_jwt_audience,
                issuer=self.settings.jwt_issuer,
                options={"require": ["exp", "iat", "sub"]},
                leeway=30,
            )
            user_id = uuid.UUID(claims["sub"])
            role = claims.get("app_metadata", {}).get("role")
            if role not in {"TENANT", "OWNER", "ADMIN"}:
                raise AppError("UNAUTHENTICATED", "Invalid access token.", 401)
            return Principal(user_id, role)
        except AppError:
            raise
        except (jwt.PyJWTError, ValueError, TypeError, KeyError) as exc:
            raise AppError("UNAUTHENTICATED", "Invalid or expired access token.", 401) from exc

    async def _signing_key(self, kid: str) -> Any:
        if self._expires_at > time.monotonic() and kid in self._keys:
            return self._keys[kid]
        async with self._lock:
            if self._expires_at > time.monotonic() and kid in self._keys:
                return self._keys[kid]
            try:
                response = await self.client.get(self.settings.jwks_url)
                response.raise_for_status()
                body = response.json()
                if not isinstance(body, dict) or not isinstance(body.get("keys"), list):
                    raise ValueError("Invalid JWKS response")
                keys = {
                    item["kid"]: PyJWK.from_dict(item).key
                    for item in body["keys"]
                    if isinstance(item, dict) and item.get("kid") and item.get("use") in {None, "sig"}
                }
            except (httpx.HTTPError, jwt.PyJWKError, ValueError, KeyError, TypeError) as exc:
                logger.warning("Unable to load Supabase JWKS")
                raise AppError("DEPENDENCY_UNAVAILABLE", "Authentication verification is unavailable.", 503) from exc
            if kid not in keys:
                self._keys = {}
                self._expires_at = 0
                raise AppError("UNAUTHENTICATED", "Invalid access token.", 401)
            self._keys = keys
            self._expires_at = time.monotonic() + 300
            return keys[kid]
