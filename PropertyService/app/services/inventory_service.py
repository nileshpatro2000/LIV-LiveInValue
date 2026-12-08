import json
import logging
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.property import (
    InventoryReservation,
    Property,
    ReservationStatus,
    Room,
)
from app.schemas.property import ReservationCreate, ReservationRead

logger = logging.getLogger(__name__)


class InventoryService:
    def __init__(self, hold_minutes: int = 30) -> None:
        self.hold_minutes = hold_minutes

    async def expire_holds(self, session: AsyncSession, batch_size: int) -> int:
        now = datetime.now(timezone.utc)
        async with session.begin():
            room_ids = (
                select(InventoryReservation.room_id)
                .where(
                    InventoryReservation.status == ReservationStatus.HELD,
                    InventoryReservation.expires_at <= now,
                )
                .distinct()
                .limit(batch_size)
            )
            rooms = (
                await session.scalars(
                    select(Room)
                    .where(Room.id.in_(room_ids))
                    .order_by(Room.id)
                    .with_for_update(skip_locked=True)
                )
            ).all()
            return await self._expire_locked_rooms(session, list(rooms), now)

    async def booking_snapshot(self, session: AsyncSession, room_id: uuid.UUID) -> dict:
        async with session.begin():
            room = await session.scalar(select(Room).where(Room.id == room_id).with_for_update())
            if room is None or room.deleted_at is not None:
                raise AppError("NOT_FOUND", "Room was not found.", 404)
            await self._expire_locked_rooms(session, [room], datetime.now(timezone.utc))
            property_row = await session.get(Property, room.property_id)
            if property_row is None or property_row.deleted_at is not None:
                raise AppError("NOT_FOUND", "Room was not found.", 404)
            if room.listing_status.value != "PUBLISHED" or property_row.listing_status.value != "PUBLISHED":
                raise AppError("STATE_CONFLICT", "The room is not available for booking.", 409)
            return {
                "room_id": room.id,
                "property_id": property_row.id,
                "owner_id": property_row.owner_id,
                "room_number": room.room_number,
                "room_type": room.room_type,
                "monthly_rent_paise": room.monthly_rent_paise,
                "security_deposit_paise": room.security_deposit_paise,
                "booking_deposit_paise": room.booking_deposit_paise,
                "total_beds": room.total_beds,
                "occupied_beds": room.occupied_beds,
                "reserved_beds": room.reserved_beds,
                "available_beds": room.total_beds - room.occupied_beds - room.reserved_beds,
                "available_from": room.available_from,
                "listing_status": room.listing_status,
                "property_listing_status": property_row.listing_status,
            }

    async def create_hold(
        self,
        session: AsyncSession,
        room_id: uuid.UUID,
        payload: ReservationCreate,
    ) -> ReservationRead:
        now = datetime.now(timezone.utc)
        if payload.expires_at <= now:
            raise AppError("VALIDATION_ERROR", "expires_at must be in the future.", 422)
        if (payload.expires_at - now).total_seconds() > self.hold_minutes * 60:
            raise AppError(
                "VALIDATION_ERROR",
                "expires_at exceeds the configured inventory hold period.",
                422,
                {"max_hold_minutes": self.hold_minutes},
            )

        async with session.begin():
            room = await session.scalar(select(Room).where(Room.id == room_id).with_for_update())
            if room is None or room.deleted_at is not None:
                raise AppError("NOT_FOUND", "Room was not found.", 404)
            await self._expire_locked_rooms(session, [room], datetime.now(timezone.utc))
            existing = await session.scalar(
                select(InventoryReservation)
                .where(InventoryReservation.booking_id == payload.booking_id)
                .with_for_update()
            )
            if existing is not None:
                if (
                    existing.room_id != room.id
                    or existing.tenant_id != payload.tenant_id
                    or existing.beds != payload.beds
                ):
                    raise AppError(
                        "IDEMPOTENCY_KEY_REUSED",
                        "This booking ID was already used with different reservation details.",
                        409,
                    )
                if existing.status in {
                    ReservationStatus.HELD,
                    ReservationStatus.CONFIRMED,
                    ReservationStatus.CONVERTED_TO_OCCUPANCY,
                }:
                    return self._reservation_read(existing)
                raise AppError("STATE_CONFLICT", "The booking reservation is no longer active.", 409)

            property_row = await session.get(Property, room.property_id)
            if (
                property_row is None
                or property_row.deleted_at is not None
                or property_row.listing_status.value != "PUBLISHED"
                or room.listing_status.value != "PUBLISHED"
            ):
                raise AppError("STATE_CONFLICT", "The room is not available for booking.", 409)
            if payload.expires_at <= datetime.now(timezone.utc):
                raise AppError("VALIDATION_ERROR", "expires_at must be in the future.", 422)

            available_beds = room.total_beds - room.occupied_beds - room.reserved_beds
            if payload.beds > available_beds:
                raise AppError(
                    "ROOM_CAPACITY_UNAVAILABLE",
                    "The requested number of beds is not available.",
                    409,
                    {"available_beds": available_beds},
                )
            reservation = InventoryReservation(
                room_id=room.id,
                booking_id=payload.booking_id,
                tenant_id=payload.tenant_id,
                beds=payload.beds,
                status=ReservationStatus.HELD,
                expires_at=payload.expires_at,
            )
            room.reserved_beds += payload.beds
            room.updated_at = datetime.now(timezone.utc)
            session.add(reservation)
            await session.flush()
            return self._reservation_read(reservation)

    async def confirm(self, session: AsyncSession, booking_id: uuid.UUID) -> ReservationRead:
        expired = False
        async with session.begin():
            room, reservation = await self._locked_reservation(session, booking_id)
            if reservation.status == ReservationStatus.CONFIRMED:
                return self._reservation_read(reservation)
            if reservation.status != ReservationStatus.HELD:
                raise AppError("STATE_CONFLICT", "Only an active payment hold can be confirmed.", 409)
            if reservation.expires_at is not None and reservation.expires_at <= datetime.now(timezone.utc):
                await self._release_held(room, reservation, ReservationStatus.EXPIRED)
                await session.flush()
                expired = True
            else:
                reservation.status = ReservationStatus.CONFIRMED
                reservation.expires_at = None
                reservation.updated_at = datetime.now(timezone.utc)
                await session.flush()
                result = self._reservation_read(reservation)
        if expired:
            raise AppError("STATE_CONFLICT", "The payment hold has expired.", 409)
        return result

    async def release(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        reason: str,
        request_id: uuid.UUID,
    ) -> ReservationRead:
        async with session.begin():
            room, reservation = await self._locked_reservation(session, booking_id)
            if reservation.status in {ReservationStatus.RELEASED, ReservationStatus.EXPIRED}:
                return self._reservation_read(reservation)
            if reservation.status == ReservationStatus.CONVERTED_TO_OCCUPANCY:
                raise AppError("STATE_CONFLICT", "Occupied beds must be released through checkout.", 409)
            if reservation.status not in {ReservationStatus.HELD, ReservationStatus.CONFIRMED}:
                raise AppError("STATE_CONFLICT", "The reservation cannot be released in its current state.", 409)
            target_status = (
                ReservationStatus.EXPIRED
                if reservation.status == ReservationStatus.HELD
                and reservation.expires_at is not None
                and reservation.expires_at <= datetime.now(timezone.utc)
                else ReservationStatus.RELEASED
            )
            await self._release_held(room, reservation, target_status)
            await self._audit_inventory_change(
                session,
                reservation,
                "reservation_release",
                reason,
                request_id,
            )
            await session.flush()
            return self._reservation_read(reservation)

    async def convert_to_occupancy(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        move_in_date: date,
    ) -> ReservationRead:
        async with session.begin():
            room, reservation = await self._locked_reservation(session, booking_id)
            if reservation.status == ReservationStatus.CONVERTED_TO_OCCUPANCY:
                return self._reservation_read(reservation)
            if reservation.status != ReservationStatus.CONFIRMED:
                raise AppError("STATE_CONFLICT", "Only a confirmed reservation can move into occupancy.", 409)
            if room.available_from is not None and move_in_date < room.available_from:
                raise AppError("STATE_CONFLICT", "The move-in date precedes the room's availability date.", 409)
            if room.reserved_beds < reservation.beds:
                raise AppError("STATE_CONFLICT", "The reservation inventory is inconsistent.", 409)
            room.reserved_beds -= reservation.beds
            room.occupied_beds += reservation.beds
            room.updated_at = datetime.now(timezone.utc)
            reservation.status = ReservationStatus.CONVERTED_TO_OCCUPANCY
            reservation.converted_at = datetime.now(timezone.utc)
            reservation.updated_at = reservation.converted_at
            await session.flush()
            return self._reservation_read(reservation)

    async def release_occupancy(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
        reason: str,
        request_id: uuid.UUID,
    ) -> ReservationRead:
        async with session.begin():
            room, reservation = await self._locked_reservation(session, booking_id)
            if reservation.status == ReservationStatus.RELEASED:
                return self._reservation_read(reservation)
            if reservation.status != ReservationStatus.CONVERTED_TO_OCCUPANCY:
                raise AppError("STATE_CONFLICT", "Only occupied inventory can be released at checkout.", 409)
            if room.occupied_beds < reservation.beds:
                raise AppError("STATE_CONFLICT", "The occupied inventory is inconsistent.", 409)
            room.occupied_beds -= reservation.beds
            room.updated_at = datetime.now(timezone.utc)
            reservation.status = ReservationStatus.RELEASED
            reservation.released_at = datetime.now(timezone.utc)
            reservation.updated_at = reservation.released_at
            await self._audit_inventory_change(
                session,
                reservation,
                "occupancy_release",
                reason,
                request_id,
            )
            await session.flush()
            return self._reservation_read(reservation)

    async def _audit_inventory_change(
        self,
        session: AsyncSession,
        reservation: InventoryReservation,
        action: str,
        reason: str,
        request_id: uuid.UUID,
    ) -> None:
        await session.execute(
            text(
                "INSERT INTO platform.audit_logs "
                "(actor_user_id, actor_role, service_name, action, resource_type, resource_id, "
                "request_id, outcome, metadata_redacted) "
                "VALUES (NULL, NULL, 'property-service', :action, 'room_inventory_reservation', "
                ":resource_id, :request_id, 'success', CAST(:metadata AS jsonb))"
            ),
            {
                "action": action,
                "resource_id": reservation.id,
                "request_id": request_id,
                "metadata": json.dumps({"reason": reason, "booking_id": str(reservation.booking_id)}),
            },
        )

    async def _locked_reservation(
        self,
        session: AsyncSession,
        booking_id: uuid.UUID,
    ) -> tuple[Room, InventoryReservation]:
        existing = await session.scalar(
            select(InventoryReservation).where(InventoryReservation.booking_id == booking_id)
        )
        if existing is None:
            raise AppError("NOT_FOUND", "Reservation was not found.", 404)
        room = await session.scalar(
            select(Room).where(Room.id == existing.room_id).with_for_update()
        )
        if room is None:
            raise AppError("STATE_CONFLICT", "The reservation room no longer exists.", 409)
        reservation = await session.scalar(
            select(InventoryReservation)
            .where(InventoryReservation.booking_id == booking_id)
            .with_for_update()
        )
        if reservation is None:
            raise AppError("NOT_FOUND", "Reservation was not found.", 404)
        return room, reservation

    async def _expire_locked_rooms(
        self,
        session: AsyncSession,
        rooms: list[Room],
        now: datetime,
    ) -> int:
        expired_count = 0
        for room in rooms:
            reservations = (
                await session.scalars(
                    select(InventoryReservation)
                    .where(
                        InventoryReservation.room_id == room.id,
                        InventoryReservation.status == ReservationStatus.HELD,
                        InventoryReservation.expires_at <= now,
                    )
                    .order_by(InventoryReservation.id)
                    .with_for_update()
                )
            ).all()
            for reservation in reservations:
                await self._release_held(room, reservation, ReservationStatus.EXPIRED)
                expired_count += 1
        return expired_count

    async def _release_held(
        self,
        room: Room,
        reservation: InventoryReservation,
        status: ReservationStatus,
    ) -> None:
        if room.reserved_beds < reservation.beds:
            logger.error(
                "Inventory reservation exceeds room reserved count",
                extra={"action": "inventory_consistency_check", "outcome": "failure"},
            )
            raise AppError("STATE_CONFLICT", "The reservation inventory is inconsistent.", 409)
        room.reserved_beds -= reservation.beds
        room.updated_at = datetime.now(timezone.utc)
        reservation.status = status
        reservation.released_at = datetime.now(timezone.utc)
        reservation.updated_at = reservation.released_at

    @staticmethod
    def _reservation_read(reservation: InventoryReservation) -> ReservationRead:
        return ReservationRead.model_validate(reservation, from_attributes=True)
