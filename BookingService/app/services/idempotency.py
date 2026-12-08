import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.transaction import atomic
from app.models.external_refs import IdempotencyKey

RETENTION = timedelta(hours=24)


def canonical_hash(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


async def execute_idempotently(
    session: AsyncSession,
    *,
    scope: str,
    key: str,
    payload: Any,
    operation: Callable[[], Awaitable[dict[str, Any]]],
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    digest = canonical_hash(payload)
    async with atomic(session):
        record = await session.scalar(
            insert(IdempotencyKey)
            .values(
                id=uuid.uuid4(),
                scope=scope,
                idempotency_key=key,
                request_hash=digest,
                expires_at=now + RETENTION,
            )
            .on_conflict_do_nothing(
                index_elements=[IdempotencyKey.scope, IdempotencyKey.idempotency_key]
            )
            .returning(IdempotencyKey)
        )
        if record is None:
            record = await session.scalar(
                select(IdempotencyKey)
                .where(IdempotencyKey.scope == scope, IdempotencyKey.idempotency_key == key)
                .with_for_update()
            )
            if record is None:
                raise AppError("DEPENDENCY_UNAVAILABLE", "Idempotency state is unavailable.", 503)
            if record.expires_at <= now:
                record.request_hash = digest
                record.response_status = None
                record.response_body = None
                record.expires_at = now + RETENTION
            else:
                if record.request_hash != digest:
                    raise AppError(
                        "IDEMPOTENCY_KEY_REUSED",
                        "This idempotency key was already used with a different request body.",
                        409,
                    )
                if record.response_body is None:
                    raise AppError(
                        "DEPENDENCY_UNAVAILABLE",
                        "The previous idempotent request has no stored response.",
                        503,
                    )
                return record.response_body

        result = await operation()
        stored = json.loads(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False))
        record.response_status = 201
        record.response_body = stored
        return stored
