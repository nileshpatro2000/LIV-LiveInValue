import logging
import posixpath
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import Settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)


class SupabaseStorage:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client
        self.base_url = f"{settings.supabase_url}/storage/v1"
        self.headers = {
            "apikey": settings.supabase_secret_key,
            "Authorization": f"Bearer {settings.supabase_secret_key}",
        }

    async def create_signed_upload_url(self, path: str) -> str:
        url = self._object_url("upload/sign", path)
        try:
            response = await self.client.post(url, headers=self.headers, json={"upsert": False})
            response.raise_for_status()
            payload = response.json()
            signed_path = payload.get("url") or payload.get("signedURL") or payload.get("signedUrl")
            if not isinstance(signed_path, str) or not signed_path:
                raise ValueError("The Storage API returned no signed upload URL")
            return self._absolute_storage_url(signed_path)
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Supabase Storage signed upload URL request failed")
            raise AppError("DEPENDENCY_UNAVAILABLE", "Image upload is temporarily unavailable.", 503) from exc

    async def get_object(self, path: str) -> dict[str, Any] | None:
        parent, name = posixpath.split(path)
        url = f"{self.base_url}/object/list/{quote(self.settings.property_media_bucket, safe='')}"
        try:
            response = await self.client.post(
                url,
                headers=self.headers,
                json={"prefix": parent, "limit": 1000, "offset": 0, "search": name},
            )
            response.raise_for_status()
            objects = response.json()
            if not isinstance(objects, list):
                raise ValueError("Invalid Storage list response")
            for item in objects:
                if item.get("name") == name:
                    return item
            return None
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Supabase Storage object verification failed")
            raise AppError("DEPENDENCY_UNAVAILABLE", "Image verification is temporarily unavailable.", 503) from exc

    async def list_objects(self, prefix: str, limit: int, offset: int) -> list[dict[str, Any]]:
        url = f"{self.base_url}/object/list/{quote(self.settings.property_media_bucket, safe='')}"
        try:
            response = await self.client.post(
                url,
                headers=self.headers,
                json={"prefix": prefix, "limit": limit, "offset": offset},
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, list):
                raise ValueError("Invalid Storage list response")
            return payload
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Supabase Storage list request failed")
            raise AppError("DEPENDENCY_UNAVAILABLE", "Image cleanup is temporarily unavailable.", 503) from exc

    async def create_signed_read_url(self, path: str) -> str:
        url = self._object_url("sign", path)
        try:
            response = await self.client.post(
                url,
                headers=self.headers,
                json={"expiresIn": self.settings.signed_url_expires_seconds},
            )
            response.raise_for_status()
            payload = response.json()
            signed_path = payload.get("signedURL") or payload.get("signedUrl") or payload.get("url")
            if not isinstance(signed_path, str) or not signed_path:
                raise ValueError("The Storage API returned no signed read URL")
            return self._absolute_storage_url(signed_path)
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Supabase Storage signed read URL request failed")
            raise AppError("DEPENDENCY_UNAVAILABLE", "Image display is temporarily unavailable.", 503) from exc

    async def remove_objects(self, paths: list[str]) -> None:
        if not paths:
            return
        url = f"{self.base_url}/object/{quote(self.settings.property_media_bucket, safe='')}"
        try:
            response = await self.client.request(
                "DELETE",
                url,
                headers=self.headers,
                json={"prefixes": paths},
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.exception("Supabase Storage object removal failed")
            raise AppError("DEPENDENCY_UNAVAILABLE", "Image cleanup is temporarily unavailable.", 503) from exc

    def _object_url(self, operation: str, path: str) -> str:
        encoded_path = quote(path, safe="/")
        bucket = quote(self.settings.property_media_bucket, safe="")
        return f"{self.base_url}/object/{operation}/{bucket}/{encoded_path}"

    def _absolute_storage_url(self, value: str) -> str:
        if value.startswith("https://") or value.startswith("http://"):
            return value
        if value.startswith("/storage/v1/"):
            return f"{self.settings.supabase_url}{value}"
        if value.startswith("/"):
            return f"{self.base_url}{value}"
        return f"{self.base_url}/{value.lstrip('/')}"


def storage_metadata(item: dict[str, Any]) -> tuple[int | None, str | None, datetime | None]:
    metadata = item.get("metadata") or {}
    size = metadata.get("size", metadata.get("contentLength", metadata.get("content-length")))
    try:
        size = int(size) if size is not None else None
    except (TypeError, ValueError):
        size = None
    content_type = metadata.get("mimetype") or metadata.get("contentType") or metadata.get("content-type")
    created_at_value = item.get("created_at")
    created_at = None
    if isinstance(created_at_value, str):
        try:
            created_at = datetime.fromisoformat(created_at_value.replace("Z", "+00:00"))
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
        except ValueError:
            created_at = None
    return size, content_type.lower() if isinstance(content_type, str) else None, created_at
