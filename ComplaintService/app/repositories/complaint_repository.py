import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.complaint import (
    Complaint,
    ComplaintAttachment,
    ComplaintCategory,
    ComplaintPriority,
    ComplaintStatus,
    Review,
    ReviewModerationStatus,
)


class ComplaintRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_complaint(self, complaint_id: uuid.UUID, *, lock: bool = False) -> Complaint | None:
        query = (
            select(Complaint)
            .where(Complaint.id == complaint_id)
            .options(selectinload(Complaint.history), selectinload(Complaint.attachments))
        )
        if lock:
            query = query.with_for_update()
        return await self.session.scalar(query)

    async def list_complaints(
        self,
        *,
        role: str,
        user_id: uuid.UUID,
        status: ComplaintStatus | None,
        priority: ComplaintPriority | None,
        category: ComplaintCategory | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Complaint], int]:
        query = select(Complaint)
        if role == "TENANT":
            query = query.where(Complaint.tenant_id == user_id)
        elif role == "OWNER":
            query = query.where(Complaint.owner_id == user_id)
        if status is not None:
            query = query.where(Complaint.status == status)
        if priority is not None:
            query = query.where(Complaint.priority == priority)
        if category is not None:
            query = query.where(Complaint.category == category)

        total = await self.session.scalar(select(func.count()).select_from(query.subquery()))
        rows = await self.session.scalars(
            query.order_by(Complaint.created_at.desc(), Complaint.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(rows.all()), int(total or 0)

    async def add_complaint(self, complaint: Complaint) -> None:
        self.session.add(complaint)
        await self.session.flush()

    async def get_review(self, review_id: uuid.UUID, *, lock: bool = False) -> Review | None:
        query = select(Review).where(Review.id == review_id)
        if lock:
            query = query.with_for_update()
        return await self.session.scalar(query)

    async def get_review_by_booking(self, booking_id: uuid.UUID) -> Review | None:
        return await self.session.scalar(select(Review).where(Review.booking_id == booking_id))

    async def list_property_reviews(
        self,
        property_id: uuid.UUID,
        page: int,
        page_size: int,
    ) -> tuple[list[Review], int]:
        query = select(Review).where(
            Review.property_id == property_id,
            Review.moderation_status == ReviewModerationStatus.VISIBLE,
        )
        total = await self.session.scalar(select(func.count()).select_from(query.subquery()))
        rows = await self.session.scalars(
            query.order_by(Review.created_at.desc(), Review.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(rows.all()), int(total or 0)

    async def add_attachment(self, attachment: ComplaintAttachment) -> None:
        self.session.add(attachment)
        await self.session.flush()

    async def get_attachment_by_path(self, storage_path: str) -> ComplaintAttachment | None:
        return await self.session.scalar(
            select(ComplaintAttachment).where(ComplaintAttachment.storage_path == storage_path)
        )

    async def known_attachment_paths(self, paths: list[str]) -> set[str]:
        if not paths:
            return set()
        rows = await self.session.scalars(
            select(ComplaintAttachment.storage_path).where(ComplaintAttachment.storage_path.in_(paths))
        )
        return set(rows.all())
