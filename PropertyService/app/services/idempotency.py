import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.platform import IdempotencyKey

IDEMPOTENCY_RETENTION = timedelta(hours=24)


def request_hash(payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def execute_idempotently(
    session: AsyncSession,
    scope: str,
    key: str,
    payload: Any,
    operation: Callable[[], Awaitable[dict]],
) -> dict:
    now = datetime.now(timezone.utc)
    digest = request_hash(payload)

    async with session.begin():
        statement = (
            insert(IdempotencyKey)
            .values(
                id=uuid.uuid4(),
                scope=scope,
                idempotency_key=key,
                request_hash=digest,
                expires_at=now + IDEMPOTENCY_RETENTION,
            )
            .on_conflict_do_nothing(
                index_elements=[IdempotencyKey.scope, IdempotencyKey.idempotency_key]
            )
            .returning(IdempotencyKey)
        )
        record = await session.scalar(statement)

        if record is None:
            record = await session.scalar(
                select(IdempotencyKey)
                .where(IdempotencyKey.scope == scope, IdempotencyKey.idempotency_key == key)
                .with_for_update()
            )
            if record is None:
                raise AppError(
                    "DEPENDENCY_UNAVAILABLE",
                    "Idempotency state could not be read.",
                    503,
                )
            if record.expires_at <= now:
                record.request_hash = digest
                record.response_status = None
                record.response_body = None
                record.expires_at = now + IDEMPOTENCY_RETENTION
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
        stored_result = json.loads(
            json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
        )
        record.response_status = 201
        record.response_body = stored_result
        return stored_result


async def cleanup_expired_idempotency_keys(
    session: AsyncSession,
    batch_size: int,
) -> int:
    async with session.begin():
        expired_ids = (
            select(IdempotencyKey.id)
            .where(
                IdempotencyKey.scope.like("property:%"),
                IdempotencyKey.expires_at <= datetime.now(timezone.utc),
            )
            .order_by(IdempotencyKey.expires_at)
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
        result = await session.execute(
            delete(IdempotencyKey).where(IdempotencyKey.id.in_(expired_ids))
        )
        return result.rowcount or 0
