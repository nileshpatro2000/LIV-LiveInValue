import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking, BookingStatus, Payment


class BookingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, booking_id: uuid.UUID, *, lock: bool = False) -> Booking | None:
        statement = select(Booking).where(Booking.id == booking_id)
        if lock:
            statement = statement.with_for_update()
        return await self.session.scalar(statement)

    async def payment_for_booking(
        self,
        booking_id: uuid.UUID,
        *,
        lock: bool = False,
    ) -> Payment | None:
        statement = select(Payment).where(Payment.booking_id == booking_id)
        if lock:
            statement = statement.with_for_update()
        return await self.session.scalar(statement)

    async def list_for_principal(
        self,
        *,
        user_id: uuid.UUID | None,
        role: str,
        status: BookingStatus | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Booking], int]:
        statement = select(Booking)
        count_statement = select(func.count()).select_from(Booking)
        filters = []
        if role == "TENANT":
            filters.append(Booking.tenant_id == user_id)
        elif role == "OWNER":
            filters.append(Booking.owner_id == user_id)
        if status is not None:
            filters.append(Booking.status == status)
        if filters:
            statement = statement.where(*filters)
            count_statement = count_statement.where(*filters)
        total = int(await self.session.scalar(count_statement) or 0)
        rows = await self.session.scalars(
            statement.order_by(Booking.created_at.desc(), Booking.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(rows.all()), total
