from decimal import Decimal
from types import SimpleNamespace
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.dialects import postgresql

from app.models.property import GenderPreference, ListingStatus, Property, PropertyType, Room, RoomType
from app.schemas.property import SearchFilters
from app.services.property_service import PropertyService


@pytest.mark.asyncio
async def test_discover_properties_returns_property_level_rent_ranges(settings):
    property_id = uuid.uuid4()
    session = MagicMock()
    session.scalar = AsyncMock(return_value=1)
    result = MagicMock()
    result.all.return_value = [
        (
            property_id,
            "Maple House",
            PropertyType.PG,
            GenderPreference.ANY,
            "Koregaon Park",
            "Pune",
            8_500_000,
            12_000_000,
            2,
            3,
            Decimal("4.50"),
            12,
        )
    ]
    session.execute = AsyncMock(return_value=result)

    inventory = MagicMock()
    inventory.expire_holds = AsyncMock()
    service = PropertyService(settings, MagicMock(), inventory)
    service._cover_images = AsyncMock(
        return_value={property_id: SimpleNamespace(storage_path="property/cover.jpg")}
    )
    service._signed_urls = AsyncMock(
        return_value={"property/cover.jpg": "https://images.example.test/cover.jpg"}
    )

    response = await service.discover_properties(
        session,
        SearchFilters(city="Pune", localities=["Koregaon Park"], sort="rent_asc"),
        page=1,
        page_size=12,
    )

    assert response["total"] == 1
    assert response["items"] == [
        {
            "property_id": str(property_id),
            "property_name": "Maple House",
            "property_type": "PG",
            "gender_preference": "ANY",
            "locality": "Koregaon Park",
            "city": "Pune",
            "cover_image_url": "https://images.example.test/cover.jpg",
            "min_rent_paise": 8_500_000,
            "max_rent_paise": 12_000_000,
            "available_room_count": 2,
            "available_beds": 3,
            "average_rating": 4.5,
            "review_count": 12,
        }
    ]
    inventory.expire_holds.assert_awaited_once()
    statement = session.execute.await_args.args[0]
    query = str(statement.compile(dialect=postgresql.dialect())).lower()
    assert "group by" in query
    assert "min(" in query
    assert "max(" in query
    assert "sum(" in query


@pytest.mark.asyncio
async def test_public_property_room_list_can_filter_to_rooms_with_vacant_beds(settings):
    property_row = SimpleNamespace(
        id=uuid.uuid4(),
        owner_id=uuid.uuid4(),
        listing_status=ListingStatus.PUBLISHED,
    )
    session = MagicMock()
    session.scalar = AsyncMock(side_effect=[property_row, 0])
    room_rows = MagicMock()
    room_rows.all.return_value = []
    session.scalars = AsyncMock(return_value=room_rows)
    inventory = MagicMock()
    inventory.expire_holds = AsyncMock()
    service = PropertyService(settings, MagicMock(), inventory)

    response = await service.list_property_rooms(
        session,
        property_row.id,
        principal=None,
        page=1,
        page_size=100,
        available_only=True,
    )

    assert response["total"] == 0
    inventory.expire_holds.assert_awaited_once()
    statement = session.scalars.await_args.args[0]
    query = str(statement.compile(dialect=postgresql.dialect())).lower()
    assert (
        "(property.rooms.total_beds - property.rooms.occupied_beds) - "
        "property.rooms.reserved_beds >"
    ) in query


@pytest.mark.asyncio
async def test_internal_search_skips_image_signing_when_not_requested(settings):
    property_id = uuid.uuid4()
    room_id = uuid.uuid4()
    room = SimpleNamespace(
        id=room_id,
        room_number="101",
        room_type=RoomType.DOUBLE_SHARING,
        monthly_rent_paise=8_500_000,
        security_deposit_paise=8_500_000,
        booking_deposit_paise=1_000_000,
        total_beds=2,
        occupied_beds=0,
        reserved_beds=0,
        available_from=None,
        details_verified_at=None,
        rent_verified_at=None,
        availability_verified_at=None,
    )
    property_row = SimpleNamespace(
        id=property_id,
        name="Maple House",
        property_type=PropertyType.PG,
        gender_preference=GenderPreference.ANY,
        locality="Koregaon Park",
        city="Pune",
        latitude=None,
        longitude=None,
        details_verified_at=None,
    )
    service = PropertyService(settings, MagicMock(), MagicMock())
    service._property_amenities = AsyncMock(return_value={})
    service._room_amenities = AsyncMock(return_value={})
    service._cover_images = AsyncMock()
    service._first_room_images = AsyncMock()
    service._signed_urls = AsyncMock()

    items = await service._search_items(
        MagicMock(),
        [(room, property_row, Decimal("4.50"), 12)],
        include_images=False,
    )

    assert len(items) == 1
    assert items[0]["cover_image_url"] is None
    service._cover_images.assert_not_awaited()
    service._first_room_images.assert_not_awaited()
    service._signed_urls.assert_not_awaited()
