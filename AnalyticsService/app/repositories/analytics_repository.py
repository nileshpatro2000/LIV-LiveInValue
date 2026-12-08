from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError


async def _rows(
    session: AsyncSession,
    statement: str,
    params: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    result = await session.execute(text(statement), params or {})
    return [dict(row) for row in result.mappings().all()]


async def _first(
    session: AsyncSession,
    statement: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    result = await session.execute(text(statement), params or {})
    row = result.mappings().first()
    return dict(row) if row is not None else None


class AnalyticsRepository:
    async def owner_properties(
        self,
        session: AsyncSession,
        owner_id: UUID,
        property_id: UUID | None = None,
    ) -> list[dict[str, Any]]:
        return await _rows(
            session,
            """
            SELECT property_id, owner_id, average_rating, review_count,
                   complaint_count, resolved_complaint_count, fresh_room_count,
                   needs_update_room_count, stale_room_count, room_count,
                   visit_count
            FROM analytics.v_owner_property_health
            WHERE owner_id = :owner_id
              AND (CAST(:property_id AS uuid) IS NULL
                   OR property_id = CAST(:property_id AS uuid))
            ORDER BY property_id
            """,
            {"owner_id": owner_id, "property_id": property_id},
        )

    async def owner_reviews(
        self,
        session: AsyncSession,
        owner_id: UUID,
    ) -> list[dict[str, Any]]:
        return await _rows(
            session,
            """
            SELECT r.property_id, r.review_count, r.average_rating
            FROM analytics.v_property_review_summary r
            JOIN analytics.v_owner_property_health h USING (property_id)
            WHERE h.owner_id = :owner_id
            """,
            {"owner_id": owner_id},
        )

    async def complaint_period_rows(
        self,
        session: AsyncSession,
        from_date: date,
        to_date: date,
        *,
        owner_id: UUID | None = None,
        property_id: UUID | None = None,
    ) -> list[dict[str, Any]]:
        return await _rows(
            session,
            """
            SELECT c.status,
                   SUM(c.complaint_count)::bigint AS complaint_count,
                   SUM(c.resolution_observation_count)::bigint
                       AS resolution_observation_count,
                   CASE WHEN SUM(c.resolution_observation_count) = 0 THEN NULL
                        ELSE SUM(c.average_resolution_hours
                                 * c.resolution_observation_count)
                             / SUM(c.resolution_observation_count)
                   END AS average_resolution_hours
            FROM analytics.v_complaint_daily_summary c
            LEFT JOIN analytics.v_owner_property_health h USING (property_id)
            WHERE c.complaint_date BETWEEN :from_date AND :to_date
              AND (CAST(:owner_id AS uuid) IS NULL
                   OR h.owner_id = CAST(:owner_id AS uuid))
              AND (CAST(:property_id AS uuid) IS NULL
                   OR c.property_id = CAST(:property_id AS uuid))
            GROUP BY c.status
            ORDER BY c.status
            """,
            {
                "from_date": from_date,
                "to_date": to_date,
                "owner_id": owner_id,
                "property_id": property_id,
            },
        )

    async def owner_booking_rows(
        self,
        session: AsyncSession,
        owner_id: UUID,
        from_date: date,
        to_date: date,
        property_id: UUID | None = None,
    ) -> list[dict[str, Any]]:
        return await _rows(
            session,
            """
            SELECT cohort_date, request_count, approved_count, payment_confirmed_count
            FROM analytics.v_property_booking_conversion
            WHERE owner_id = :owner_id
              AND cohort_date BETWEEN :from_date AND :to_date
              AND (CAST(:property_id AS uuid) IS NULL
                   OR property_id = CAST(:property_id AS uuid))
            """,
            {
                "owner_id": owner_id,
                "from_date": from_date,
                "to_date": to_date,
                "property_id": property_id,
            },
        )

    async def platform_snapshot(self, session: AsyncSession) -> dict[str, Any]:
        row = await _first(
            session,
            """
            SELECT user_count, tenant_count, owner_count, admin_count,
                   published_property_count, booking_count, complaint_count,
                   (SELECT portal_visit_count FROM analytics.v_visit_overview)
                       AS portal_visit_count
            FROM analytics.v_platform_overview
            """,
        )
        if row is None:
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Platform analytics snapshot is unavailable.",
                503,
            )
        return row

    async def all_time_reviews(self, session: AsyncSession) -> dict[str, Any]:
        row = await _first(
            session,
            """
            SELECT COALESCE(SUM(review_count), 0)::bigint AS review_count,
                   CASE WHEN COALESCE(SUM(review_count), 0) = 0 THEN 0
                        ELSE SUM(average_rating * review_count) / SUM(review_count)
                   END AS average_rating
            FROM analytics.v_property_review_summary
            """,
        )
        if row is None:
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Review analytics summary is unavailable.",
                503,
            )
        return row

    async def all_time_complaint_statuses(
        self,
        session: AsyncSession,
    ) -> list[dict[str, Any]]:
        return await _rows(
            session,
            """
            SELECT status, SUM(complaint_count)::bigint AS complaint_count
            FROM analytics.v_property_complaint_summary
            GROUP BY status
            """,
        )

    async def all_time_resolution_hours(self, session: AsyncSession) -> float | None:
        row = await _first(
            session,
            """
            SELECT CASE WHEN SUM(resolved_count) = 0 THEN NULL
                        ELSE SUM(average_resolution_hours * resolved_count) / SUM(resolved_count)
                   END AS average_resolution_hours
            FROM analytics.v_complaint_resolution_time
            """,
        )
        value = row.get("average_resolution_hours") if row else None
        return float(value) if value is not None else None

    async def admin_property_page(
        self,
        session: AsyncSession,
        *,
        city: str | None,
        owner_id: UUID | None,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        filters = """
            FROM analytics.v_analytics_property_directory
            WHERE (CAST(:city AS text) IS NULL
                   OR lower(city) = lower(CAST(:city AS text)))
              AND (CAST(:owner_id AS uuid) IS NULL
                   OR owner_id = CAST(:owner_id AS uuid))
        """
        params = {
            "city": city,
            "owner_id": owner_id,
            "limit": page_size,
            "offset": (page - 1) * page_size,
        }
        count_params = {"city": city, "owner_id": owner_id}
        total_row = await _first(
            session,
            f"SELECT COUNT(*)::bigint AS total {filters}",
            count_params,
        )
        items = await _rows(
            session,
            f"""
            SELECT property_id, owner_id, name, city, listing_status, average_rating,
                   review_count, complaint_count, room_count, fresh_room_count,
                   needs_update_room_count, stale_room_count, visit_count
            {filters}
            ORDER BY name, property_id
            LIMIT :limit OFFSET :offset
            """,
            params,
        )
        return items, int(total_row["total"] if total_row else 0)

    async def admin_complaint_groups(
        self,
        session: AsyncSession,
        *,
        group_by: str,
        from_date: date,
        to_date: date,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        columns = {
            "category": "category",
            "priority": "priority",
            "status": "status",
        }
        column = columns[group_by]
        base = f"""
            SELECT {column} AS value, SUM(complaint_count)::bigint AS complaint_count
            FROM analytics.v_complaint_daily_summary
            WHERE complaint_date BETWEEN :from_date AND :to_date
            GROUP BY {column}
        """
        params = {
            "from_date": from_date,
            "to_date": to_date,
            "limit": page_size,
            "offset": (page - 1) * page_size,
        }
        count_params = {"from_date": from_date, "to_date": to_date}
        total_row = await _first(
            session,
            f"SELECT COUNT(*)::bigint AS total FROM ({base}) grouped",
            count_params,
        )
        rows = await _rows(
            session,
            f"""
            SELECT value, complaint_count FROM ({base}) grouped
            ORDER BY complaint_count DESC, value NULLS LAST
            LIMIT :limit OFFSET :offset
            """,
            params,
        )
        return rows, int(total_row["total"] if total_row else 0)

    async def admin_booking_page(
        self,
        session: AsyncSession,
        *,
        from_date: date,
        to_date: date,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        params = {
            "from_date": from_date,
            "to_date": to_date,
            "limit": page_size,
            "offset": (page - 1) * page_size,
        }
        total_row = await _first(
            session,
            """
            SELECT COUNT(*)::bigint AS total
            FROM analytics.v_booking_conversion
            WHERE cohort_date BETWEEN :from_date AND :to_date
            """,
            {"from_date": from_date, "to_date": to_date},
        )
        rows = await _rows(
            session,
            """
            SELECT cohort_date, request_count, approved_count, payment_confirmed_count
            FROM analytics.v_booking_conversion
            WHERE cohort_date BETWEEN :from_date AND :to_date
            ORDER BY cohort_date
            LIMIT :limit OFFSET :offset
            """,
            params,
        )
        return rows, int(total_row["total"] if total_row else 0)

    async def admin_booking_totals(
        self,
        session: AsyncSession,
        from_date: date,
        to_date: date,
    ) -> dict[str, Any]:
        row = await _first(
            session,
            """
            SELECT COALESCE(SUM(request_count), 0)::bigint AS request_count,
                   COALESCE(SUM(approved_count), 0)::bigint AS approved_count,
                   COALESCE(SUM(payment_confirmed_count), 0)::bigint
                       AS payment_confirmed_count
            FROM analytics.v_booking_conversion
            WHERE cohort_date BETWEEN :from_date AND :to_date
            """,
            {"from_date": from_date, "to_date": to_date},
        )
        if row is None:
            raise AppError(
                "DEPENDENCY_UNAVAILABLE",
                "Booking analytics summary is unavailable.",
                503,
            )
        return row

    async def owner_complaint_page(
        self,
        session: AsyncSession,
        *,
        owner_id: UUID,
        property_id: UUID | None,
        status: str | None,
        category: str | None,
        from_date: date,
        to_date: date,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        base = """
            SELECT c.property_id, c.status, c.category, c.priority,
                   SUM(c.complaint_count)::bigint AS complaint_count
            FROM analytics.v_complaint_daily_summary c
            JOIN analytics.v_owner_property_health h USING (property_id)
            WHERE h.owner_id = :owner_id
              AND c.complaint_date BETWEEN :from_date AND :to_date
              AND (CAST(:property_id AS uuid) IS NULL
                   OR c.property_id = CAST(:property_id AS uuid))
              AND (CAST(:status AS text) IS NULL
                   OR c.status::text = CAST(:status AS text))
              AND (CAST(:category AS text) IS NULL
                   OR c.category::text = CAST(:category AS text))
            GROUP BY c.property_id, c.status, c.category, c.priority
        """
        params = {
            "owner_id": owner_id,
            "property_id": property_id,
            "status": status,
            "category": category,
            "from_date": from_date,
            "to_date": to_date,
            "limit": page_size,
            "offset": (page - 1) * page_size,
        }
        count_params = {
            "owner_id": owner_id,
            "property_id": property_id,
            "status": status,
            "category": category,
            "from_date": from_date,
            "to_date": to_date,
        }
        total_row = await _first(
            session,
            f"SELECT COUNT(*)::bigint AS total FROM ({base}) grouped",
            count_params,
        )
        rows = await _rows(
            session,
            f"""
            SELECT property_id, status, category, priority, complaint_count
            FROM ({base}) grouped
            ORDER BY property_id, status, category NULLS LAST, priority
            LIMIT :limit OFFSET :offset
            """,
            params,
        )
        return rows, int(total_row["total"] if total_row else 0)
