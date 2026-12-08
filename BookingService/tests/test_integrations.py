import hashlib
import hmac
import json
import logging
import uuid

import httpx
import pytest

from app.core.errors import AppError
from app.integrations.property_client import PropertyClient
from app.integrations.razorpay_client import RazorpayClient

from tests.test_config_and_schemas import build_settings


@pytest.mark.asyncio
async def test_property_client_preserves_downstream_client_errors() -> None:
    async def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            409,
            json={"error": {"code": "ROOM_CAPACITY_UNAVAILABLE"}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        service = PropertyClient(build_settings(), client)
        with pytest.raises(AppError) as error:
            await service.booking_snapshot(
                uuid.UUID("eebbb7b5-f77a-4bf8-927c-59d7c0e12075"),
                "request-1",
            )

    assert error.value.status_code == 409
    assert error.value.code == "ROOM_CAPACITY_UNAVAILABLE"


@pytest.mark.asyncio
async def test_property_client_maps_downstream_server_errors_to_retryable() -> None:
    async def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, json={"error": {"code": "INTERNAL_ERROR"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        service = PropertyClient(build_settings(), client)
        with pytest.raises(AppError) as error:
            await service.booking_snapshot(
                uuid.UUID("eebbb7b5-f77a-4bf8-927c-59d7c0e12075"),
                "request-1",
            )

    assert error.value.status_code == 503


def test_razorpay_checkout_signature_matches_provider_hmac() -> None:
    settings = build_settings(
        payment_mode="test",
        razorpay_key_id="rzp_test_id",
        razorpay_key_secret="secret",
        razorpay_webhook_secret="webhook-secret",
    )
    client = RazorpayClient(settings, httpx.AsyncClient())
    signature = hmac.new(
        b"secret",
        b"order_123|pay_123",
        hashlib.sha256,
    ).hexdigest()

    assert client.verify_checkout_signature("order_123", "pay_123", signature)
    assert not client.verify_checkout_signature("order_123", "pay_123", "wrong")


def test_razorpay_webhook_signature_uses_raw_body() -> None:
    settings = build_settings(
        payment_mode="test",
        razorpay_key_id="rzp_test_id",
        razorpay_key_secret="secret",
        razorpay_webhook_secret="webhook-secret",
    )
    client = RazorpayClient(settings, httpx.AsyncClient())
    raw_body = json.dumps({"event": "payment.captured"}).encode()
    signature = hmac.new(b"webhook-secret", raw_body, hashlib.sha256).hexdigest()

    assert client.verify_webhook_signature(raw_body, signature)
    assert not client.verify_webhook_signature(raw_body + b" ", signature)


@pytest.mark.asyncio
async def test_find_order_by_receipt_returns_existing_order() -> None:
    async def respond(request: httpx.Request) -> httpx.Response:
        assert request.url.params["receipt"] == "booking-123"
        return httpx.Response(
            200,
            json={"items": [{"id": "order_123", "receipt": "booking-123"}]},
        )

    settings = build_settings(
        payment_mode="test",
        razorpay_key_id="rzp_test_id",
        razorpay_key_secret="secret",
        razorpay_webhook_secret="webhook-secret",
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http_client:
        provider = RazorpayClient(settings, http_client)
        order = await provider.find_order_by_receipt("booking-123")

    assert order == {"id": "order_123", "receipt": "booking-123"}


@pytest.mark.asyncio
async def test_refund_request_uses_normal_speed_and_stable_provider_idempotency() -> None:
    booking_id = uuid.UUID("eebbb7b5-f77a-4bf8-927c-59d7c0e12075")
    seen_headers: list[str] = []

    async def respond(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/v1/payments/pay_123/refund"
        assert json.loads(request.content) == {
            "amount": 1000,
            "speed": "normal",
            "notes": {
                "booking_id": str(booking_id),
                "purpose": "booking_cancellation",
            },
        }
        seen_headers.append(request.headers["X-Refund-Idempotency"])
        return httpx.Response(
            200,
            json={"id": "rfnd_123", "payment_id": "pay_123", "amount": 1000, "status": "pending"},
        )

    settings = build_settings(
        payment_mode="test",
        razorpay_key_id="rzp_test_id",
        razorpay_key_secret="secret",
        razorpay_webhook_secret="webhook-secret",
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http_client:
        provider = RazorpayClient(settings, http_client)
        await provider.create_refund("pay_123", 1000, booking_id, request_id="request-1")
        await provider.create_refund("pay_123", 1000, booking_id, request_id="request-2")
        await provider.create_refund(
            "pay_123",
            1000,
            booking_id,
            request_id="request-3",
            refund_sequence=1,
        )

    assert seen_headers[0] == seen_headers[1]
    assert seen_headers[0].startswith("booking-refund-")
    assert seen_headers[2] != seen_headers[0]


@pytest.mark.asyncio
async def test_provider_rejection_preserves_safe_error_metadata_and_logs_request_id(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def respond(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            headers={"X-Razorpay-Request-Id": "req_provider_123"},
            json={
                "error": {
                    "code": "BAD_REQUEST_ERROR",
                    "description": "invalid request sent",
                    "source": "business",
                    "step": "refund",
                    "field": "amount",
                    "reason": "invalid_amount",
                }
            },
        )

    settings = build_settings(
        payment_mode="test",
        razorpay_key_id="rzp_test_id",
        razorpay_key_secret="secret",
        razorpay_webhook_secret="webhook-secret",
    )
    caplog.set_level(logging.ERROR, logger="app.integrations.razorpay_client")
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http_client:
        provider = RazorpayClient(settings, http_client)
        with pytest.raises(AppError) as error:
            await provider.create_refund(
                "pay_123",
                1000,
                uuid.UUID("eebbb7b5-f77a-4bf8-927c-59d7c0e12075"),
                request_id="request-app-123",
            )

    assert error.value.details["provider_status"] == 400
    assert error.value.details["provider_request_id"] == "req_provider_123"
    assert error.value.details["provider_error"] == {
        "code": "BAD_REQUEST_ERROR",
        "description": "invalid request sent",
        "source": "business",
        "step": "refund",
        "field": "amount",
        "reason": "invalid_amount",
    }
    assert caplog.records[0].request_id == "request-app-123"
    assert "req_provider_123" in caplog.text
    assert "BAD_REQUEST_ERROR" in caplog.text
