from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.property import FurnishingStatus, ListingStatus, RoomType
from app.services.freshness import freshness_status
from app.services.property_service import PropertyService


def test_freshness_threshold_boundaries(settings):
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    assert freshness_status(now - timedelta(days=30), settings, now) == "FRESH"
    assert freshness_status(now - timedelta(days=31), settings, now) == "NEEDS_UPDATE"
    assert freshness_status(now - timedelta(days=45), settings, now) == "NEEDS_UPDATE"
    assert freshness_status(now - timedelta(days=46), settings, now) == "STALE"
    assert freshness_status(None, settings, now) == "STALE"


@pytest.mark.asyncio
async def test_owner_room_response_includes_configured_freshness(settings):
    now = datetime.now(timezone.utc)
    property_row = SimpleNamespace(details_verified_at=now)
    room = SimpleNamespace(
        id=uuid.uuid4(),
        property_id=uuid.uuid4(),
        room_number="101",
        title=None,
        description=None,
        room_type=RoomType.DOUBLE_SHARING,
        floor_number=None,
        furnishing_status=FurnishingStatus.FURNISHED,
        has_attached_bathroom=False,
        has_balcony=False,
        monthly_rent_paise=8_500_000,
        security_deposit_paise=0,
        booking_deposit_paise=0,
        total_beds=2,
        occupied_beds=0,
        reserved_beds=0,
        available_from=None,
        listing_status=ListingStatus.DRAFT,
        details_verified_at=now,
        rent_verified_at=now,
        availability_verified_at=None,
        created_at=now,
        updated_at=now,
    )
    image_result = MagicMock()
    image_result.all.return_value = []
    session = MagicMock()
    session.scalars = AsyncMock(return_value=image_result)
    service = PropertyService(settings, MagicMock(), MagicMock())
    service._room_amenities = AsyncMock(return_value={room.id: []})
    service._signed_urls = AsyncMock(return_value={})

    response = await service._room_read(session, room, property_row)

    assert response["freshness"]["overall"] == "STALE"
    assert response["freshness"]["details"] == "FRESH"
    assert response["freshness"]["rent"] == "FRESH"
    assert response["freshness"]["availability"] == "STALE"
    assert response["freshness"]["last_verified_at"] is not None
