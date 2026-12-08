"""Version the baseline analytics views and restrict runtime ownership.

Revision ID: 20261205_02
Revises: 20261114_01
"""

from alembic import context, op
from sqlalchemy import text

revision = "20261205_02"
down_revision = "20261114_01"
branch_labels = None
depends_on = None

RUNTIME_ROLE = "liv_analytics_service"
VIEW_NAMES = (
    "v_property_review_summary",
    "v_property_complaint_summary",
    "v_owner_property_health",
    "v_platform_overview",
    "v_booking_conversion",
    "v_complaint_resolution_time",
    "v_complaint_daily_summary",
    "v_property_booking_conversion",
    "v_analytics_property_directory",
)


def upgrade() -> None:
    connection = op.get_bind()
    if not context.is_offline_mode():
        can_manage_analytics = connection.scalar(
            text(
                """
                SELECT has_database_privilege(
                           current_user, current_database(), 'CREATE'
                       )
                   AND pg_has_role(current_user, 'postgres', 'MEMBER')
                   AND pg_has_role(current_user, n.nspowner, 'MEMBER')
                FROM pg_namespace n
                WHERE n.nspname = 'analytics'
                """
            )
        )
        if not can_manage_analytics:
            raise RuntimeError(
                "Run this Analytics ownership migration with the authorized "
                "MIGRATION_DATABASE_URL, not the read-only runtime DATABASE_URL. "
                "The role must be able to create in the database, manage the "
                "Analytics schema owner, and transfer ownership to postgres."
            )

    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_property_review_summary AS
        SELECT property_id, count(*)::bigint AS review_count,
               avg(overall_rating)::numeric(4,2) AS average_rating
        FROM complaint.reviews
        WHERE moderation_status = 'VISIBLE'
        GROUP BY property_id
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_property_complaint_summary AS
        SELECT property_id, status, category, priority, count(*)::bigint AS complaint_count
        FROM complaint.complaints
        GROUP BY property_id, status, category, priority
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_owner_property_health AS
        SELECT p.id AS property_id, p.owner_id,
               coalesce(r.average_rating, 0)::numeric(4,2) AS average_rating,
               coalesce(r.review_count, 0)::bigint AS review_count,
               coalesce(c.complaint_count, 0)::bigint AS complaint_count,
               coalesce(c.resolved_complaint_count, 0)::bigint AS resolved_complaint_count,
               coalesce(rm.fresh_room_count, 0)::bigint AS fresh_room_count,
               coalesce(rm.needs_update_room_count, 0)::bigint AS needs_update_room_count,
               coalesce(rm.stale_room_count, 0)::bigint AS stale_room_count,
               coalesce(rm.room_count, 0)::bigint AS room_count
        FROM property.properties p
        LEFT JOIN analytics.v_property_review_summary r ON r.property_id = p.id
        LEFT JOIN (
            SELECT property_id, count(*)::bigint AS complaint_count,
                   count(*) FILTER (WHERE status IN ('RESOLVED','USER_CONFIRMED'))::bigint
                       AS resolved_complaint_count
            FROM complaint.complaints
            GROUP BY property_id
        ) c ON c.property_id = p.id
        LEFT JOIN (
            SELECT property_id, count(*)::bigint AS room_count,
                   count(*) FILTER (
                       WHERE details_verified_at IS NOT NULL
                         AND rent_verified_at IS NOT NULL
                         AND availability_verified_at IS NOT NULL
                         AND least(details_verified_at, rent_verified_at, availability_verified_at)
                             >= now() - interval '7 days'
                   )::bigint AS fresh_room_count,
                   count(*) FILTER (
                       WHERE details_verified_at IS NOT NULL
                         AND rent_verified_at IS NOT NULL
                         AND availability_verified_at IS NOT NULL
                         AND least(details_verified_at, rent_verified_at, availability_verified_at)
                             < now() - interval '7 days'
                         AND least(details_verified_at, rent_verified_at, availability_verified_at)
                             >= now() - interval '14 days'
                   )::bigint AS needs_update_room_count,
                   count(*) FILTER (
                       WHERE details_verified_at IS NULL
                          OR rent_verified_at IS NULL
                          OR availability_verified_at IS NULL
                          OR least(details_verified_at, rent_verified_at, availability_verified_at)
                             < now() - interval '14 days'
                   )::bigint AS stale_room_count
            FROM property.rooms
            WHERE deleted_at IS NULL
            GROUP BY property_id
        ) rm ON rm.property_id = p.id
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_platform_overview AS
        SELECT (SELECT count(*) FROM profile.user_profiles)::bigint AS user_count,
               (SELECT count(*) FROM profile.user_profiles WHERE role = 'TENANT')::bigint AS tenant_count,
               (SELECT count(*) FROM profile.user_profiles WHERE role = 'OWNER')::bigint AS owner_count,
               (SELECT count(*) FROM profile.user_profiles WHERE role = 'ADMIN')::bigint AS admin_count,
               (SELECT count(*) FROM property.properties
                WHERE listing_status = 'PUBLISHED' AND deleted_at IS NULL)::bigint
                   AS published_property_count,
               (SELECT count(*) FROM booking.bookings)::bigint AS booking_count,
               (SELECT count(*) FROM complaint.complaints)::bigint AS complaint_count
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_booking_conversion AS
        SELECT b.requested_at::date AS cohort_date,
               count(*)::bigint AS request_count,
               count(*) FILTER (WHERE EXISTS (
                   SELECT 1 FROM booking.booking_status_history h
                   WHERE h.booking_id = b.id
                     AND h.to_status = 'APPROVED_PENDING_PAYMENT'
               ))::bigint AS approved_count,
               count(*) FILTER (WHERE EXISTS (
                   SELECT 1 FROM booking.booking_status_history h
                   WHERE h.booking_id = b.id AND h.to_status = 'CONFIRMED'
               ))::bigint AS payment_confirmed_count
        FROM booking.bookings b
        GROUP BY b.requested_at::date
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_complaint_resolution_time AS
        SELECT property_id, count(*)::bigint AS resolved_count,
               avg(extract(epoch FROM (resolved_at - created_at)) / 3600.0)::numeric(10,2)
                   AS average_resolution_hours
        FROM complaint.complaints
        WHERE resolved_at IS NOT NULL
        GROUP BY property_id
        """
    )

    op.execute("ALTER SCHEMA analytics OWNER TO postgres")
    for view_name in VIEW_NAMES:
        op.execute(f"ALTER VIEW analytics.{view_name} OWNER TO postgres")
        op.execute(
            f"REVOKE ALL PRIVILEGES ON TABLE analytics.{view_name} "
            f"FROM PUBLIC, {RUNTIME_ROLE}"
        )
        op.execute(f"GRANT SELECT ON TABLE analytics.{view_name} TO {RUNTIME_ROLE}")
    op.execute(f"REVOKE CREATE ON SCHEMA analytics FROM {RUNTIME_ROLE}")
    op.execute(f"GRANT USAGE ON SCHEMA analytics TO {RUNTIME_ROLE}")


def downgrade() -> None:
    raise RuntimeError(
        "This security migration is forward-only; reverting would restore "
        "runtime ownership of Analytics views."
    )
