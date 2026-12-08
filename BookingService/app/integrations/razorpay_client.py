import hashlib
import hmac
import logging
import uuid
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import AppError

RAZORPAY_API = "https://api.razorpay.com/v1"
logger = logging.getLogger(__name__)


def _provider_error_details(response: httpx.Response) -> dict[str, str | None]:
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        error = {}
    fields = ("code", "description", "source", "step", "field", "reason")
    return {
        key: str(error[key])[:500] if error.get(key) is not None else None
        for key in fields
    }


class RazorpayClient:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client

    def verify_checkout_signature(self, order_id: str, payment_id: str, signature: str) -> bool:
        if self.settings.payment_mode == "mock":
            expected = f"mock:{order_id}:{payment_id}"
            return hmac.compare_digest(expected, signature)
        digest = hmac.new(
            self.settings.razorpay_key_secret.encode(),
            f"{order_id}|{payment_id}".encode(),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(digest, signature)

    def verify_webhook_signature(self, raw_body: bytes, signature: str) -> bool:
        if self.settings.payment_mode == "mock":
            return False
        digest = hmac.new(
            self.settings.razorpay_webhook_secret.encode(),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(digest, signature)

    async def create_order(self, booking_id: uuid.UUID, amount_paise: int) -> dict[str, Any]:
        if self.settings.payment_mode == "mock":
            return {
                "id": f"order_mock_{booking_id.hex}",
                "amount": amount_paise,
                "currency": "INR",
                "status": "created",
            }
        return await self._request(
            "POST",
            "/orders",
            json={
                "amount": amount_paise,
                "currency": "INR",
                "receipt": booking_id.hex[:40],
                "notes": {"booking_id": str(booking_id)},
            },
        )

    async def find_order_by_receipt(self, receipt: str) -> dict[str, Any] | None:
        if self.settings.payment_mode == "mock":
            return None
        payload = await self._request("GET", f"/orders?receipt={receipt}")
        items = payload.get("items")
        if not isinstance(items, list):
            raise AppError("DEPENDENCY_UNAVAILABLE", "Payment provider returned invalid order data.", 503)
        matches = [item for item in items if isinstance(item, dict) and item.get("receipt") == receipt]
        if len(matches) > 1:
            raise AppError("STATE_CONFLICT", "Multiple provider orders exist for this booking.", 409)
        return matches[0] if matches else None

    async def fetch_payment(self, payment_id: str) -> dict[str, Any]:
        if self.settings.payment_mode == "mock":
            return {
                "id": payment_id,
                "status": "captured",
                "captured": True,
            }
        return await self._request("GET", f"/payments/{payment_id}")

    async def list_order_payments(self, order_id: str) -> list[dict[str, Any]]:
        if self.settings.payment_mode == "mock":
            return []
        payload = await self._request("GET", f"/orders/{order_id}/payments")
        items = payload.get("items")
        if not isinstance(items, list):
            raise AppError("DEPENDENCY_UNAVAILABLE", "Payment provider returned invalid payment data.", 503)
        return [item for item in items if isinstance(item, dict)]

    async def list_refunds(self, payment_id: str) -> list[dict[str, Any]]:
        if self.settings.payment_mode == "mock":
            return []
        payload = await self._request("GET", f"/payments/{payment_id}/refunds")
        items = payload.get("items")
        if not isinstance(items, list):
            raise AppError("DEPENDENCY_UNAVAILABLE", "Payment provider returned invalid refund data.", 503)
        return [item for item in items if isinstance(item, dict)]

    async def create_refund(
        self,
        payment_id: str,
        amount_paise: int,
        booking_id: uuid.UUID,
        *,
        request_id: str | None = None,
        refund_sequence: int = 0,
    ) -> dict[str, Any]:
        if self.settings.payment_mode == "mock":
            return {
                "id": f"rfnd_mock_{booking_id.hex}",
                "payment_id": payment_id,
                "amount": amount_paise,
                "status": "processed",
            }
        idempotency_digest = hashlib.sha256(
            f"{booking_id}:{payment_id}:{amount_paise}:{refund_sequence}".encode()
        ).hexdigest()[:32]
        refund = await self._request(
            "POST",
            f"/payments/{payment_id}/refund",
            json={
                "amount": amount_paise,
                "speed": "normal",
                "notes": {"booking_id": str(booking_id), "purpose": "booking_cancellation"},
            },
            headers={"X-Refund-Idempotency": f"booking-refund-{idempotency_digest}"},
            request_id=request_id,
        )
        logger.info(
            "Razorpay refund accepted payment_id=%s refund_id=%s status=%s amount_paise=%s",
            payment_id,
            refund.get("id"),
            refund.get("status"),
            refund.get("amount"),
            extra={
                "request_id": request_id,
                "action": "razorpay.refund",
                "outcome": "accepted",
            },
        )
        return refund

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        request_id: str | None = None,
    ) -> dict[str, Any]:
        try:
            response = await self.client.request(
                method,
                f"{RAZORPAY_API}{path}",
                auth=(self.settings.razorpay_key_id, self.settings.razorpay_key_secret),
                json=json,
                headers=headers,
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            provider_error = _provider_error_details(exc.response)
            provider_request_id = (
                exc.response.headers.get("x-razorpay-request-id")
                or exc.response.headers.get("x-request-id")
            )
            logger.error(
                "Razorpay provider rejected method=%s path=%s status=%s provider_request_id=%s provider_error=%s",
                method,
                path,
                status,
                provider_request_id or "unavailable",
                provider_error,
                extra={
                    "request_id": request_id,
                    "action": "razorpay.request",
                    "outcome": "rejected",
                    "error_code": provider_error["code"] or "PROVIDER_REJECTED",
                },
            )
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Payment provider is temporarily unavailable.",
                503,
                {
                    "provider_status": status,
                    "provider_request_id": provider_request_id,
                    "provider_error": provider_error,
                },
            ) from exc
        except httpx.HTTPError as exc:
            logger.error(
                "Razorpay transport failed method=%s path=%s exception_type=%s",
                method,
                path,
                type(exc).__name__,
                extra={
                    "request_id": request_id,
                    "action": "razorpay.request",
                    "outcome": "transport_error",
                    "error_code": "DEPENDENCY_UNAVAILABLE",
                },
            )
            raise AppError("DEPENDENCY_UNAVAILABLE", "Payment provider is temporarily unavailable.", 503) from exc
        except ValueError as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Payment provider returned invalid data.", 503) from exc
        if not isinstance(payload, dict):
            raise AppError("DEPENDENCY_UNAVAILABLE", "Payment provider returned invalid data.", 503)
        return payload
