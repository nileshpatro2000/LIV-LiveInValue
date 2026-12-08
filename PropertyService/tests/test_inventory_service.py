import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.core.errors import AppError
from app.models.property import ListingStatus, ReservationStatus, Room
from app.schemas.property import ReservationCreate
from app.services.inventory_service import InventoryService


class FakeResult:
    def all(self):
        return []


class FakeSession:
    def __init__(self, room, property_row, reservation=None):
        self.room = room
        self.property_row = property_row
        self.reservation = reservation
        self.added = []
        self.commits = 0
        self.rollbacks = 0

    @asynccontextmanager
    async def begin(self):
        try:
            yield
        except Exception:
            self.rollbacks += 1
            raise
        else:
            self.commits += 1

    async def scalar(self, statement):
        entity = statement.column_descriptions[0]["entity"]
        if entity is Room:
            return self.room
        return self.reservation

    async def scalars(self, statement):
        return FakeResult()

    async def get(self, model, key):
        return self.property_row

    def add(self, value):
        self.added.append(value)

    async def flush(self):
        return None


def _entities():
    room_id = uuid.uuid4()
    room = SimpleNamespace(
        id=room_id,
        property_id=uuid.uuid4(),
        room_number="A-1",
        room_type="SINGLE",
        monthly_rent_paise=100000,
        security_deposit_paise=0,
        booking_deposit_paise=10000,
        total_beds=3,
        occupied_beds=1,
        reserved_beds=1,
        available_from=None,
        listing_status=ListingStatus.PUBLISHED,
        deleted_at=None,
        updated_at=None,
    )
    property_row = SimpleNamespace(
        id=room.property_id,
        owner_id=uuid.uuid4(),
        listing_status=ListingStatus.PUBLISHED,
        deleted_at=None,
    )
    return room, property_row


@pytest.mark.asyncio
async def test_hold_reserves_inventory_atomically_and_is_idempotent():
    room, property_row = _entities()
    session = FakeSession(room, property_row)
    tenant_id = uuid.uuid4()
    booking_id = uuid.uuid4()
    payload = ReservationCreate(
        booking_id=booking_id,
        tenant_id=tenant_id,
        beds=1,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
    )

    reservation = await InventoryService(30).create_hold(session, room.id, payload)

    assert reservation.booking_id == booking_id
    assert reservation.status == ReservationStatus.HELD
    assert room.reserved_beds == 2
    assert session.commits == 1
    assert len(session.added) == 1


@pytest.mark.asyncio
async def test_hold_rejects_capacity_overflow_without_mutating_inventory():
    room, property_row = _entities()
    session = FakeSession(room, property_row)
    payload = ReservationCreate(
        booking_id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        beds=2,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
    )

    with pytest.raises(AppError) as raised:
        await InventoryService(30).create_hold(session, room.id, payload)

    assert raised.value.code == "ROOM_CAPACITY_UNAVAILABLE"
    assert room.reserved_beds == 1
    assert session.added == []
    assert session.rollbacks == 1


@pytest.mark.asyncio
async def test_confirm_expiry_is_committed_before_conflict_is_returned():
    room, property_row = _entities()
    room.reserved_beds = 1
    reservation = SimpleNamespace(
        room_id=room.id,
        booking_id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        beds=1,
        status=ReservationStatus.HELD,
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
        converted_at=None,
        released_at=None,
        updated_at=None,
        id=uuid.uuid4(),
    )
    session = FakeSession(room, property_row, reservation)

    with pytest.raises(AppError) as raised:
        await InventoryService(30).confirm(session, reservation.booking_id)

    assert raised.value.code == "STATE_CONFLICT"
    assert reservation.status == ReservationStatus.EXPIRED
    assert room.reserved_beds == 0
    assert session.commits == 1
    assert session.rollbacks == 0
