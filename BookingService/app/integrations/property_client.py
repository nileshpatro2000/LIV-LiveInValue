import uuid
from datetime import date, datetime
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import AppError


class PropertyClient:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client
        self.base_url = settings.property_service_url.rstrip("/")

    async def booking_snapshot(self, room_id: uuid.UUID, request_id: str) -> dict[str, Any]:
        payload = await self._request("GET", f"/internal/rooms/{room_id}/booking-snapshot", request_id=request_id)
        return self._data(payload)

    async def create_hold(
        self,
        room_id: uuid.UUID,
        *,
        booking_id: uuid.UUID,
        tenant_id: uuid.UUID,
        beds: int,
        expires_at: datetime,
        request_id: str,
    ) -> dict[str, Any]:
        payload = await self._request(
            "POST",
            f"/internal/rooms/{room_id}/reservations",
            request_id=request_id,
            idempotency_key=f"booking-hold-{booking_id}",
            json={
                "booking_id": str(booking_id),
                "tenant_id": str(tenant_id),
                "beds": beds,
                "expires_at": expires_at.isoformat(),
            },
        )
        return self._data(payload)

    async def confirm_hold(self, booking_id: uuid.UUID, request_id: str) -> dict[str, Any]:
        payload = await self._request(
            "POST",
            f"/internal/reservations/{booking_id}/confirm",
            request_id=request_id,
            idempotency_key=f"booking-confirm-{booking_id}",
            json={},
        )
        return self._data(payload)

    async def release_hold(
        self,
        booking_id: uuid.UUID,
        reason: str,
        request_id: str,
    ) -> dict[str, Any]:
        payload = await self._request(
            "POST",
            f"/internal/reservations/{booking_id}/release",
            request_id=request_id,
            idempotency_key=f"booking-release-{booking_id}",
            json={"reason": reason},
        )
        return self._data(payload)

    async def convert_occupancy(
        self,
        booking_id: uuid.UUID,
        move_in_date: date,
        request_id: str,
    ) -> dict[str, Any]:
        payload = await self._request(
            "POST",
            f"/internal/reservations/{booking_id}/convert-to-occupancy",
            request_id=request_id,
            idempotency_key=f"booking-move-in-{booking_id}",
            json={"move_in_date": move_in_date.isoformat()},
        )
        return self._data(payload)

    async def release_occupancy(
        self,
        booking_id: uuid.UUID,
        reason: str,
        request_id: str,
    ) -> dict[str, Any]:
        payload = await self._request(
            "POST",
            f"/internal/reservations/{booking_id}/release-occupancy",
            request_id=request_id,
            idempotency_key=f"booking-checkout-{booking_id}",
            json={"reason": reason},
        )
        return self._data(payload)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        request_id: str,
        idempotency_key: str | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        headers = {
            "X-Internal-Service-Key": self.settings.internal_service_key,
            "X-Request-ID": request_id,
        }
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        try:
            response = await self.client.request(
                method,
                f"{self.base_url}{path}",
                headers=headers,
                json=json,
            )
        except httpx.HTTPError as exc:
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Property Service is temporarily unavailable.",
                503,
            ) from exc
        try:
            payload = response.json()
        except ValueError as exc:
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Property Service returned an invalid response.",
                503,
            ) from exc
        if not isinstance(payload, dict):
            raise AppError("DEPENDENCY_UNAVAILABLE", "Property Service returned an invalid response.", 503)
        if response.status_code >= 400:
            error = payload.get("error", {})
            raise AppError(
                str(error.get("code", "DEPENDENCY_UNAVAILABLE")),
                "Property inventory operation failed.",
                response.status_code if response.status_code < 500 else 503,
                {"dependency_code": error.get("code")},
            )
        return payload

    @staticmethod
    def _data(payload: dict[str, Any]) -> dict[str, Any]:
        data = payload.get("data")
        if not isinstance(data, dict):
            raise AppError("DEPENDENCY_UNAVAILABLE", "Property Service returned an invalid response.", 503)
        return data
