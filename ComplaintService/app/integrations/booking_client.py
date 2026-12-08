import uuid

import httpx

from app.core.config import Settings
from app.core.errors import AppError


class BookingClient:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client

    async def get_eligibility(
        self,
        booking_id: uuid.UUID,
        tenant_id: uuid.UUID,
        request_id: str,
    ) -> dict:
        try:
            response = await self.client.get(
                f"{self.settings.booking_service_url}/internal/bookings/{booking_id}/eligibility",
                params={"tenant_id": str(tenant_id)},
                headers={
                    "X-Internal-Service-Key": self.settings.internal_service_key,
                    "X-Request-ID": request_id,
                },
            )
        except httpx.HTTPError as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Booking verification is temporarily unavailable.", 503) from exc
        if response.status_code == 404:
            raise AppError("NOT_FOUND", "Booking was not found.", 404)
        if response.status_code == 403:
            raise AppError("FORBIDDEN", "Booking does not belong to this tenant.", 403)
        if response.status_code >= 500:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Booking verification is temporarily unavailable.", 503)
        try:
            response.raise_for_status()
            payload = response.json()
            result = payload["data"]
            required = {"booking_id", "tenant_id", "owner_id", "property_id", "status"}
            if not isinstance(result, dict) or not required.issubset(result):
                raise ValueError("Missing eligibility fields")
            for field in ("booking_id", "tenant_id", "owner_id", "property_id"):
                uuid.UUID(str(result[field]))
            if not isinstance(result.get("eligible"), bool):
                raise ValueError("Missing eligibility decision")
            return result
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Booking verification returned an invalid response.", 503) from exc
