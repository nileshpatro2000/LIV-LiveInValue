from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.repositories.analytics_repository import AnalyticsRepository
from app.schemas.analytics import (
    AdminOverview,
    BookingMetrics,
    ComplaintMetrics,
    ComplaintStatusSnapshot,
    DateRange,
    FreshnessSummary,
    OwnerOverview,
    Pagination,
    PropertyHealth,
    ReviewSummary,
)


def _value(value: Any) -> Any:
    return value.value if hasattr(value, "value") else value


def _integer(value: Any) -> int:
    return int(value or 0)


def _float(value: Any) -> float:
    return float(value or 0)


def _review_summary(rows: list[dict[str, Any]]) -> ReviewSummary:
    review_count = sum(_integer(row.get("review_count")) for row in rows)
    if not review_count:
        return ReviewSummary(average_rating=0, review_count=0)
    weighted_rating = sum(
        _float(row.get("average_rating")) * _integer(row.get("review_count"))
        for row in rows
    )
    return ReviewSummary(
        average_rating=round(weighted_rating / review_count, 2),
        review_count=review_count,
    )


def _freshness(rows: list[dict[str, Any]]) -> FreshnessSummary:
    return FreshnessSummary(
        fresh_rooms=sum(_integer(row.get("fresh_room_count")) for row in rows),
        needs_update_rooms=sum(_integer(row.get("needs_update_room_count")) for row in rows),
        stale_rooms=sum(_integer(row.get("stale_room_count")) for row in rows),
        room_count=sum(_integer(row.get("room_count")) for row in rows),
    )


def _complaint_metrics(rows: list[dict[str, Any]]) -> ComplaintMetrics:
    counts = {
        "OPEN": 0,
        "IN_PROGRESS": 0,
        "RESOLVED": 0,
        "USER_CONFIRMED": 0,
    }
    weighted_hours = 0.0
    resolution_count = 0
    total = 0
    for row in rows:
        count = _integer(row.get("complaint_count"))
        total += count
        status = str(_value(row.get("status", "")))
        if status in counts:
            counts[status] += count
        resolved_count = _integer(row.get("resolution_observation_count"))
        if resolved_count:
            weighted_hours += _float(row.get("average_resolution_hours")) * resolved_count
            resolution_count += resolved_count
    resolved_total = counts["RESOLVED"] + counts["USER_CONFIRMED"]
    return ComplaintMetrics(
        total=total,
        open=counts["OPEN"],
        in_progress=counts["IN_PROGRESS"],
        resolved=counts["RESOLVED"],
        user_confirmed=counts["USER_CONFIRMED"],
        resolution_rate=round(resolved_total / total, 4) if total else 0,
        average_resolution_hours=(
            round(weighted_hours / resolution_count, 2) if resolution_count else None
        ),
    )


def _booking_metrics(rows: list[dict[str, Any]]) -> BookingMetrics:
    requests = sum(
        _integer(row.get("request_count", row.get("requests"))) for row in rows
    )
    approved = sum(
        _integer(row.get("approved_count", row.get("approved"))) for row in rows
    )
    confirmed = sum(
        _integer(
            row.get(
                "payment_confirmed_count",
                row.get("confirmed"),
            )
        )
        for row in rows
    )
    return BookingMetrics(
        requests=requests,
        approved=approved,
        confirmed=confirmed,
        conversion_rate=round(confirmed / requests, 4) if requests else 0,
    )


def _status_snapshot(rows: list[dict[str, Any]]) -> ComplaintStatusSnapshot:
    counts = {
        "OPEN": 0,
        "IN_PROGRESS": 0,
        "RESOLVED": 0,
        "USER_CONFIRMED": 0,
    }
    total = 0
    for row in rows:
        status = str(_value(row.get("status", "")))
        count = _integer(row.get("complaint_count"))
        total += count
        if status in counts:
            counts[status] += count
    resolved = counts["RESOLVED"] + counts["USER_CONFIRMED"]
    return ComplaintStatusSnapshot(
        total=total,
        open=counts["OPEN"],
        in_progress=counts["IN_PROGRESS"],
        resolved=counts["RESOLVED"],
        user_confirmed=counts["USER_CONFIRMED"],
        resolution_rate=round(resolved / total, 4) if total else 0,
    )


class AnalyticsService:
    def __init__(self, repository: AnalyticsRepository | None = None) -> None:
        self.repository = repository or AnalyticsRepository()

    async def owner_overview(
        self,
        session: AsyncSession,
        owner_id: UUID,
        period: DateRange,
    ) -> OwnerOverview:
        properties = await self.repository.owner_properties(session, owner_id)
        reviews = await self.repository.owner_reviews(session, owner_id)
        complaints = await self.repository.complaint_period_rows(
            session,
            period.from_date,
            period.to_date,
            owner_id=owner_id,
        )
        bookings = await self.repository.owner_booking_rows(
            session,
            owner_id,
            period.from_date,
            period.to_date,
        )
        return OwnerOverview(
            period=period,
            property_count=len(properties),
            visit_count=sum(_integer(row.get("visit_count")) for row in properties),
            review_summary=_review_summary(reviews),
            freshness=_freshness(properties),
            complaints=_complaint_metrics(complaints),
            bookings=_booking_metrics(bookings),
        )

    async def owner_property_health(
        self,
        session: AsyncSession,
        owner_id: UUID,
        property_id: UUID,
        period: DateRange,
    ) -> PropertyHealth:
        properties = await self.repository.owner_properties(
            session,
            owner_id,
            property_id,
        )
        if not properties:
            raise AppError("NOT_FOUND", "Property was not found.", 404)
        property_data = properties[0]
        complaints = await self.repository.complaint_period_rows(
            session,
            period.from_date,
            period.to_date,
            owner_id=owner_id,
            property_id=property_id,
        )
        bookings = await self.repository.owner_booking_rows(
            session,
            owner_id,
            period.from_date,
            period.to_date,
            property_id=property_id,
        )
        return PropertyHealth(
            property_id=property_id,
            period=period,
            visit_count=_integer(property_data.get("visit_count")),
            review_summary=ReviewSummary(
                average_rating=round(_float(property_data.get("average_rating")), 2),
                review_count=_integer(property_data.get("review_count")),
            ),
            complaints=_complaint_metrics(complaints),
            freshness=_freshness([property_data]),
            booking_summary=_booking_metrics(bookings),
        )

    async def owner_complaints(
        self,
        session: AsyncSession,
        *,
        owner_id: UUID,
        property_id: UUID | None,
        status: str | None,
        category: str | None,
        period: DateRange,
        pagination: Pagination,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = await self.repository.owner_complaint_page(
            session,
            owner_id=owner_id,
            property_id=property_id,
            status=status,
            category=category,
            from_date=period.from_date,
            to_date=period.to_date,
            page=pagination.page,
            page_size=pagination.page_size,
        )
        return (
            [
                {
                    "property_id": row["property_id"],
                    "status": _value(row["status"]),
                    "category": _value(row["category"]),
                    "priority": _value(row["priority"]),
                    "complaint_count": _integer(row["complaint_count"]),
                }
                for row in rows
            ],
            total,
        )

    async def admin_overview(
        self,
        session: AsyncSession,
        period: DateRange,
    ) -> AdminOverview:
        snapshot = await self.repository.platform_snapshot(session)
        reviews = await self.repository.all_time_reviews(session)
        all_time_statuses = await self.repository.all_time_complaint_statuses(session)
        all_time_resolution_hours = await self.repository.all_time_resolution_hours(session)
        complaints = await self.repository.complaint_period_rows(
            session,
            period.from_date,
            period.to_date,
        )
        bookings = await self.repository.admin_booking_totals(
            session,
            period.from_date,
            period.to_date,
        )
        return AdminOverview(
            period=period,
            snapshot=snapshot,
            reviews=ReviewSummary(
                average_rating=round(_float(reviews.get("average_rating")), 2),
                review_count=_integer(reviews.get("review_count")),
            ),
            all_time_complaints=_status_snapshot(all_time_statuses),
            complaints=_complaint_metrics(complaints),
            bookings=_booking_metrics([bookings]),
            all_time_average_resolution_hours=(
                round(all_time_resolution_hours, 2)
                if all_time_resolution_hours is not None
                else None
            ),
        )

    async def admin_properties(
        self,
        session: AsyncSession,
        *,
        city: str | None,
        owner_id: UUID | None,
        pagination: Pagination,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = await self.repository.admin_property_page(
            session,
            city=city,
            owner_id=owner_id,
            page=pagination.page,
            page_size=pagination.page_size,
        )
        items = []
        for row in rows:
            items.append(
                {
                    "property_id": row["property_id"],
                    "owner_id": row["owner_id"],
                    "name": row["name"],
                    "city": row["city"],
                    "listing_status": _value(row["listing_status"]),
                    "review_summary": {
                        "average_rating": round(_float(row.get("average_rating")), 2),
                        "review_count": _integer(row.get("review_count")),
                    },
                    "complaint_count": _integer(row.get("complaint_count")),
                    "room_count": _integer(row.get("room_count")),
                    "visit_count": _integer(row.get("visit_count")),
                    "freshness": {
                        "fresh_rooms": _integer(row.get("fresh_room_count")),
                        "needs_update_rooms": _integer(row.get("needs_update_room_count")),
                        "stale_rooms": _integer(row.get("stale_room_count")),
                        "room_count": _integer(row.get("room_count")),
                    },
                }
            )
        return items, total

    async def admin_complaints(
        self,
        session: AsyncSession,
        *,
        group_by: str,
        period: DateRange,
        pagination: Pagination,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = await self.repository.admin_complaint_groups(
            session,
            group_by=group_by,
            from_date=period.from_date,
            to_date=period.to_date,
            page=pagination.page,
            page_size=pagination.page_size,
        )
        return (
            [
                {
                    "value": _value(row["value"]),
                    "complaint_count": _integer(row["complaint_count"]),
                }
                for row in rows
            ],
            total,
        )

    async def admin_bookings(
        self,
        session: AsyncSession,
        *,
        period: DateRange,
        pagination: Pagination,
    ) -> tuple[list[dict[str, Any]], int]:
        rows, total = await self.repository.admin_booking_page(
            session,
            from_date=period.from_date,
            to_date=period.to_date,
            page=pagination.page,
            page_size=pagination.page_size,
        )
        return (
            [
                {
                    "cohort_date": row["cohort_date"],
                    "requests": _integer(row["request_count"]),
                    "approved": _integer(row["approved_count"]),
                    "confirmed": _integer(row["payment_confirmed_count"]),
                    "conversion_rate": (
                        round(
                            _integer(row["payment_confirmed_count"])
                            / _integer(row["request_count"]),
                            4,
                        )
                        if _integer(row["request_count"])
                        else 0
                    ),
                }
                for row in rows
            ],
            total,
        )
