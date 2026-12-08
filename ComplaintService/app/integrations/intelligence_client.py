import hashlib
import re
import uuid

import httpx

from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.complaint import ClassificationResult

EMAIL_PATTERN = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
PHONE_PATTERN = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")


def redact_classifier_text(value: str) -> str:
    value = EMAIL_PATTERN.sub("[redacted-email]", value)
    return PHONE_PATTERN.sub("[redacted-phone]", value)


class IntelligenceClient:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client

    async def classify(
        self,
        complaint_id: uuid.UUID,
        title: str,
        description: str,
        request_id: str,
    ) -> ClassificationResult:
        sanitized_title = redact_classifier_text(title)
        sanitized_description = redact_classifier_text(description)
        request_hash = hashlib.sha256(
            f"{sanitized_title}\n{sanitized_description}".encode("utf-8")
        ).hexdigest()[:16]
        try:
            response = await self.client.post(
                f"{self.settings.intelligence_service_url}/api/v1/internal/complaint-classifications",
                headers={
                    "X-Internal-Service-Key": self.settings.internal_service_key,
                    "X-Request-ID": request_id,
                    "Idempotency-Key": f"complaint-classification-{complaint_id}-{request_hash}",
                },
                json={
                    "complaint_id": str(complaint_id),
                    "title": sanitized_title,
                    "description": sanitized_description,
                },
            )
            response.raise_for_status()
            payload = response.json()
            result = payload.get("data", payload)
            return ClassificationResult.model_validate(result)
        except httpx.TimeoutException as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Complaint classification timed out.", 503) from exc
        except httpx.HTTPStatusError as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Complaint classification is temporarily unavailable.", 503) from exc
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Complaint classification returned an invalid response.", 503) from exc
