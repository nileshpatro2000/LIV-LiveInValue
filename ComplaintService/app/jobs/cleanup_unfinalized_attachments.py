import asyncio

import httpx

from app.core.config import get_settings
from app.db.session import create_session_factory
from app.integrations.booking_client import BookingClient
from app.integrations.intelligence_client import IntelligenceClient
from app.integrations.storage_client import ComplaintStorage
from app.services.complaint_service import ComplaintService


async def main() -> None:
    settings = get_settings()
    engine, session_factory = create_session_factory(settings)
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(settings.http_timeout_seconds),
        follow_redirects=False,
    ) as client:
        service = ComplaintService(
            settings,
            BookingClient(settings, client),
            IntelligenceClient(settings, client),
            ComplaintStorage(settings, client),
        )
        try:
            async with session_factory() as session:
                removed = await service.cleanup_unfinalized_attachments(
                    session,
                    settings.attachment_cleanup_batch_size,
                )
            print(f"Removed {removed} expired unfinalized complaint attachment(s).")
        finally:
            await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
