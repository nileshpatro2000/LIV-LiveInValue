import asyncio
import hashlib
import re
from decimal import Decimal
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.ml.model_registry import ModelRegistry
from app.models.intelligence import ComplaintClassificationResult
from app.schemas.classification import ComplaintClassificationRequest


def _normalized_input(title: str, description: str) -> tuple[str, str]:
    title = re.sub(r"\s+", " ", title.strip())
    description = re.sub(r"\s+", " ", description.strip())
    return title, description


class ClassificationService:
    def __init__(self, settings: Settings, model_registry: ModelRegistry) -> None:
        self.settings = settings
        self.model_registry = model_registry

    async def classify(
        self,
        session: AsyncSession,
        payload: ComplaintClassificationRequest,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        title, description = _normalized_input(payload.title, payload.description)
        text_hash = hashlib.sha256(f"{title.casefold()}\n{description.casefold()}".encode("utf-8")).hexdigest()
        key_hash = (
            hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
            if idempotency_key is not None
            else None
        )
        if key_hash is not None:
            await session.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:key_hash))"),
                {"key_hash": key_hash},
            )
            result = await session.execute(
                select(ComplaintClassificationResult)
                .where(
                    ComplaintClassificationResult.features_summary[
                        "idempotency_key_hashes"
                    ].contains([key_hash])
                )
                .with_for_update()
            )
            keyed_result = result.scalar_one_or_none()
            if keyed_result is not None:
                if (
                    keyed_result.complaint_id != payload.complaint_id
                    or keyed_result.input_text_hash != text_hash
                ):
                    await session.rollback()
                    raise AppError(
                        "IDEMPOTENCY_KEY_REUSED",
                        "The idempotency key was already used with a different request.",
                        409,
                    )
                await session.commit()
                return self._response(keyed_result)

        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:complaint_id), hashtext(:input_hash))"),
            {"complaint_id": str(payload.complaint_id), "input_hash": text_hash},
        )
        result = await session.execute(
            select(ComplaintClassificationResult)
            .where(
                ComplaintClassificationResult.complaint_id == payload.complaint_id,
                ComplaintClassificationResult.input_text_hash == text_hash,
            )
            .order_by(ComplaintClassificationResult.created_at.desc())
            .limit(1)
        )
        existing = result.scalar_one_or_none()
        if existing is not None:
            if key_hash is not None:
                summary = dict(existing.features_summary)
                hashes = set(summary.get("idempotency_key_hashes", []))
                hashes.add(key_hash)
                summary["idempotency_key_hashes"] = sorted(hashes)
                existing.features_summary = summary
            await session.commit()
            return self._response(existing)
        try:
            prediction = await asyncio.wait_for(
                asyncio.to_thread(self.model_registry.classify, title, description),
                timeout=self.settings.classification_timeout_seconds,
            )
        except TimeoutError as exc:
            await session.rollback()
            raise AppError("DEPENDENCY_UNAVAILABLE", "Complaint classification timed out.", 503) from exc
        row = ComplaintClassificationResult(
            complaint_id=payload.complaint_id,
            input_text_hash=text_hash,
            predicted_category=prediction.category,
            category_confidence=Decimal(str(prediction.category_confidence)),
            predicted_sentiment=prediction.sentiment,
            sentiment_score=Decimal(str(prediction.sentiment_score)),
            predicted_priority=prediction.priority,
            model_version=prediction.model_version,
            features_summary={
                **prediction.features_summary,
                "idempotency_key_hashes": [key_hash] if key_hash is not None else [],
            },
        )
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return self._response(row)

    @staticmethod
    def _response(row: ComplaintClassificationResult) -> dict[str, Any]:
        return {
            "complaint_id": str(row.complaint_id),
            "predicted_category": row.predicted_category.value,
            "category_confidence": float(row.category_confidence),
            "predicted_sentiment": row.predicted_sentiment.value,
            "sentiment_score": float(row.sentiment_score),
            "predicted_priority": row.predicted_priority.value,
            "model_version": row.model_version,
        }
