import posixpath
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import Settings
from app.core.errors import AppError


class ComplaintStorage:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client
        self.base_url = f"{settings.supabase_url}/storage/v1"
        self.headers = {
            "apikey": settings.supabase_secret_key,
            "Authorization": f"Bearer {settings.supabase_secret_key}",
        }

    async def create_signed_upload_url(self, path: str) -> str:
        try:
            response = await self.client.post(
                self._object_url("upload/sign", path),
                headers=self.headers,
                json={"upsert": False},
            )
            response.raise_for_status()
            payload = response.json()
            value = payload.get("url") or payload.get("signedURL") or payload.get("signedUrl")
            if not isinstance(value, str) or not value:
                raise ValueError("Signed upload URL missing")
            return self._absolute_url(value)
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Attachment upload is temporarily unavailable.", 503) from exc

    async def get_object(self, path: str) -> dict[str, Any] | None:
        parent, name = posixpath.split(path)
        try:
            response = await self.client.post(
                f"{self.base_url}/object/list/{quote(self.settings.complaint_attachments_bucket, safe='')}",
                headers=self.headers,
                json={"prefix": parent, "limit": 1000, "offset": 0, "search": name},
            )
            response.raise_for_status()
            objects = response.json()
            if not isinstance(objects, list):
                raise ValueError("Storage object list was invalid")
            for item in objects:
                if isinstance(item, dict) and item.get("name") == name:
                    return item
            return None
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Attachment verification is temporarily unavailable.", 503) from exc

    async def create_signed_read_url(self, path: str) -> str:
        try:
            response = await self.client.post(
                self._object_url("sign", path),
                headers=self.headers,
                json={"expiresIn": self.settings.signed_url_expires_seconds},
            )
            response.raise_for_status()
            payload = response.json()
            value = payload.get("signedURL") or payload.get("signedUrl") or payload.get("url")
            if not isinstance(value, str) or not value:
                raise ValueError("Signed read URL missing")
            return self._absolute_url(value)
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Attachment access is temporarily unavailable.", 503) from exc

    async def move_object(self, source_path: str, destination_path: str) -> None:
        try:
            response = await self.client.post(
                f"{self.base_url}/object/move",
                headers=self.headers,
                json={
                    "bucketId": self.settings.complaint_attachments_bucket,
                    "sourceKey": source_path,
                    "destinationKey": destination_path,
                },
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Attachment finalization is temporarily unavailable.", 503) from exc

    async def list_objects(self, prefix: str, limit: int, offset: int) -> list[dict[str, Any]]:
        try:
            response = await self.client.post(
                f"{self.base_url}/object/list/{quote(self.settings.complaint_attachments_bucket, safe='')}",
                headers=self.headers,
                json={"prefix": prefix, "limit": limit, "offset": offset},
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, list):
                raise ValueError("Storage object list was invalid")
            return [item for item in payload if isinstance(item, dict)]
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Attachment cleanup is temporarily unavailable.", 503) from exc

    async def list_pending_objects(self, maximum: int) -> list[tuple[str, datetime]]:
        pending: list[tuple[str, int]] = [("pending/complaints", 0)]
        found: list[tuple[str, datetime]] = []
        visited = 0
        while pending and len(found) < maximum and visited < maximum * 10:
            prefix, depth = pending.pop()
            visited += 1
            offset = 0
            while len(found) < maximum:
                page = await self.list_objects(prefix, min(1000, maximum), offset)
                if not page:
                    break
                offset += len(page)
                for item in page:
                    name = item.get("name")
                    if not isinstance(name, str) or name in {"", ".", ".."} or "/" in name or "\\" in name:
                        continue
                    path = f"{prefix.rstrip('/')}/{name}"
                    metadata = item.get("metadata")
                    if item.get("id") is None and not metadata and depth < 4:
                        pending.append((path, depth + 1))
                        continue
                    created_at = _parse_datetime(item.get("created_at"))
                    if created_at is not None:
                        found.append((path, created_at))
                    if len(found) >= maximum:
                        break
                if len(page) < min(1000, maximum):
                    break
        return found

    async def remove_objects(self, paths: list[str]) -> None:
        if not paths:
            return
        try:
            response = await self.client.request(
                "DELETE",
                f"{self.base_url}/object/{quote(self.settings.complaint_attachments_bucket, safe='')}",
                headers=self.headers,
                json={"prefixes": paths},
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Attachment cleanup is temporarily unavailable.", 503) from exc

    def _object_url(self, operation: str, path: str) -> str:
        bucket = quote(self.settings.complaint_attachments_bucket, safe="")
        return f"{self.base_url}/object/{operation}/{bucket}/{quote(path, safe='/')}"

    def _absolute_url(self, value: str) -> str:
        if value.startswith(("https://", "http://")):
            return value
        if value.startswith("/storage/v1/"):
            return f"{self.settings.supabase_url}{value}"
        if value.startswith("/"):
            return f"{self.base_url}{value}"
        return f"{self.base_url}/{value.lstrip('/')}"


def object_metadata(item: dict[str, Any]) -> tuple[int | None, str | None]:
    metadata = item.get("metadata") or {}
    size = metadata.get("size", metadata.get("contentLength", metadata.get("content-length")))
    try:
        size = int(size) if size is not None else None
    except (TypeError, ValueError):
        size = None
    content_type = metadata.get("mimetype") or metadata.get("contentType") or metadata.get("content-type")
    return size, content_type.lower() if isinstance(content_type, str) else None


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result.astimezone(timezone.utc)
