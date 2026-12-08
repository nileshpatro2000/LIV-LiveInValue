import asyncio
import json
import uuid

import httpx

from app.integrations.booking_client import BookingClient
from app.integrations.intelligence_client import IntelligenceClient, redact_classifier_text
from app.integrations.storage_client import ComplaintStorage, object_metadata


def test_booking_client_uses_registered_internal_route_and_service_key(settings):
    captured = []
    booking_id, tenant_id, owner_id, property_id = (uuid.uuid4() for _ in range(4))

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(
            200,
            json={
                "data": {
                    "booking_id": str(booking_id),
                    "tenant_id": str(tenant_id),
                    "owner_id": str(owner_id),
                    "property_id": str(property_id),
                    "status": "ACTIVE",
                    "eligible": True,
                }
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await BookingClient(settings, client).get_eligibility(
                booking_id, tenant_id, "request-1"
            )

    result = asyncio.run(run())
    assert result["status"] == "ACTIVE"
    assert captured[0].url.path == f"/internal/bookings/{booking_id}/eligibility"
    assert captured[0].url.params["tenant_id"] == str(tenant_id)
    assert captured[0].headers["x-internal-service-key"] == settings.internal_service_key


def test_classifier_redacts_email_and_phone_before_downstream_call(settings):
    assert redact_classifier_text("Call +91 98765 43210 or mail person@example.com") == (
        "Call [redacted-phone] or mail [redacted-email]"
    )
    captured = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        complaint_id = json.loads(request.content)["complaint_id"]
        return httpx.Response(
            200,
            json={
                "data": {
                    "complaint_id": complaint_id,
                    "predicted_category": "WATER",
                    "category_confidence": 0.9,
                    "predicted_sentiment": "NEGATIVE",
                    "sentiment_score": -0.8,
                    "predicted_priority": "HIGH",
                    "model_version": "test-v1",
                }
            },
        )

    async def run():
        complaint_id = uuid.uuid4()
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await IntelligenceClient(settings, client).classify(
                complaint_id,
                "Call +91 98765 43210",
                "Email person@example.com",
                "request-1",
            )
        return complaint_id, result

    complaint_id, result = asyncio.run(run())
    assert result.complaint_id == complaint_id
    body = captured[0].read().decode()
    assert "person@example.com" not in body
    assert "+91 98765" not in body
    assert "[redacted-email]" in body
    assert "[redacted-phone]" in body
    assert captured[0].headers["x-internal-service-key"] == settings.internal_service_key
    assert captured[0].headers["idempotency-key"].startswith("complaint-classification-")


def test_storage_signed_urls_and_object_metadata(settings):
    def handler(request: httpx.Request) -> httpx.Response:
        if "/upload/sign/" in request.url.path:
            return httpx.Response(200, json={"url": "/object/upload/sign/complaint-attachments/pending/file.pdf"})
        if "/object/sign/" in request.url.path:
            return httpx.Response(200, json={"signedURL": "/object/sign/complaint-attachments/final/file.pdf"})
        if request.url.path.endswith("/object/list/complaint-attachments"):
            search = json.loads(request.content).get("search")
            return httpx.Response(
                200,
                json=[
                    {
                        "name": search,
                        "id": "storage-object-id",
                        "metadata": {"size": 28, "mimetype": "application/pdf"},
                    }
                ],
            )
        if request.url.path.endswith("/object/move"):
            return httpx.Response(200, json={"message": "Successfully moved"})
        return httpx.Response(404)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            storage = ComplaintStorage(settings, client)
            upload_url = await storage.create_signed_upload_url("pending/file.pdf")
            read_url = await storage.create_signed_read_url("final/file.pdf")
            item = await storage.get_object("pending/file.pdf")
            await storage.move_object("pending/file.pdf", "complaints/id/file.pdf")
        return upload_url, read_url, item

    upload_url, read_url, item = asyncio.run(run())
    assert upload_url.startswith("https://example.supabase.co/storage/v1/object/upload/sign/")
    assert read_url.startswith("https://example.supabase.co/storage/v1/object/sign/")
    assert object_metadata(item) == (28, "application/pdf")
