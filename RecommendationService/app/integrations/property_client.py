import logging
import uuid
from typing import Any

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.matching import PropertyCandidate

logger = logging.getLogger(__name__)


class PropertyClient:
    def __init__(self, settings: Settings, http_client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.http_client = http_client

    async def list_active_amenity_ids(self, request_id: str) -> set[uuid.UUID]:
        body = await self._get("/api/v1/amenities", request_id, {})
        if not isinstance(body, dict) or not isinstance(body.get("items"), list):
            raise self._unavailable("Property Service returned an invalid amenities response.")
        try:
            return {uuid.UUID(str(item["id"])) for item in body["items"]}
        except (KeyError, TypeError, ValueError) as exc:
            raise self._unavailable("Property Service returned invalid amenity data.") from exc

    async def search_candidates(
        self,
        filters: dict[str, Any],
        limit: int,
        request_id: str,
    ) -> list[PropertyCandidate]:
        body = await self._get("/internal/search-candidates", request_id, filters, {"limit": limit})
        if not isinstance(body, dict) or not isinstance(body.get("items"), list):
            raise self._unavailable("Property Service returned an invalid candidate response.")
        try:
            return [PropertyCandidate.model_validate(item) for item in body["items"]]
        except ValidationError as exc:
            raise self._unavailable("Property Service returned invalid candidate data.") from exc

    async def _get(
        self,
        path: str,
        request_id: str,
        query: dict[str, Any],
        extra_params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        params: list[tuple[str, str]] = []
        for key, value in query.items():
            if value is None:
                continue
            values = value if isinstance(value, list) else [value]
            for item in values:
                params.append((key, item.value if hasattr(item, "value") else str(item)))
        for key, value in (extra_params or {}).items():
            params.append((key, str(value)))
        try:
            response = await self.http_client.get(
                f"{self.settings.property_service_url}{path}",
                params=params,
                headers={
                    "X-Internal-Service-Key": self.settings.internal_service_key,
                    "X-Request-ID": request_id,
                },
                timeout=self.settings.property_timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Property Service request failed", extra={"request_id": request_id})
            raise self._unavailable("Property Service is temporarily unavailable.") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("data", payload), dict):
            raise self._unavailable("Property Service returned an invalid response.")
        return payload.get("data", payload)

    @staticmethod
    def _unavailable(message: str) -> AppError:
        return AppError("DEPENDENCY_UNAVAILABLE", message, 503)
