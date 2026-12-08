import asyncio
import logging
import uuid
from datetime import datetime, timezone

import httpx
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.db.transaction import atomic
from app.db.session import create_session_factory
from app.integrations.property_client import PropertyClient
from app.integrations.razorpay_client import RazorpayClient
from app.models.external_refs import IdempotencyKey
from app.services.booking_service import BookingService

logger = logging.getLogger(__name__)


async def run() -> int:
    settings = get_settings()
    engine, session_factory = create_session_factory(settings)
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(settings.http_timeout_seconds),
        follow_redirects=False,
    ) as client:
        service = BookingService(
            settings,
            PropertyClient(settings, client),
            RazorpayClient(settings, client),
        )
        try:
            async with session_factory() as session:
                processed = await service.reconcile_pending(
                    session,
                    settings.reconciliation_batch_size,
                    str(uuid.uuid4()),
                )
                async with atomic(session):
                    expired = (
                        select(IdempotencyKey.id)
                        .where(
                            IdempotencyKey.scope.like("booking:%"),
                            IdempotencyKey.expires_at <= datetime.now(timezone.utc),
                        )
                        .order_by(IdempotencyKey.expires_at)
                        .limit(settings.reconciliation_batch_size)
                    )
                    await session.execute(delete(IdempotencyKey).where(IdempotencyKey.id.in_(expired)))
            logger.info("Booking saga reconciliation completed", extra={"outcome": "success"})
            return processed
        finally:
            await engine.dispose()


def main() -> None:
    logging.basicConfig(level=get_settings().log_level)
    processed = asyncio.run(run())
    print(f"Processed {processed} booking reconciliation candidate(s).")


if __name__ == "__main__":
    main()
