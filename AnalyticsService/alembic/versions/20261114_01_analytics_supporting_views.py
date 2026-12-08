"""Add date-aware analytics summaries and property directory.

Revision ID: 20261114_01
Revises:
"""

from alembic import op

revision = "20261114_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_complaint_daily_summary AS
        SELECT c.property_id,
               (c.created_at AT TIME ZONE 'UTC')::date AS complaint_date,
               c.status, c.category, c.priority,
               count(*)::bigint AS complaint_count,
               count(*) FILTER (WHERE c.resolved_at IS NOT NULL)::bigint
                   AS resolution_observation_count,
               avg(extract(epoch FROM (c.resolved_at - c.created_at)) / 3600.0)
                   FILTER (WHERE c.resolved_at IS NOT NULL)
                   AS average_resolution_hours
        FROM complaint.complaints c
        GROUP BY c.property_id, (c.created_at AT TIME ZONE 'UTC')::date,
                 c.status, c.category, c.priority
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_property_booking_conversion AS
        SELECT b.owner_id, b.property_id,
               (b.requested_at AT TIME ZONE 'UTC')::date AS cohort_date,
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
        GROUP BY b.owner_id, b.property_id,
                 (b.requested_at AT TIME ZONE 'UTC')::date
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_analytics_property_directory AS
        SELECT p.id AS property_id, p.owner_id, p.name, p.city, p.listing_status,
               h.average_rating, h.review_count, h.complaint_count,
               h.room_count, h.fresh_room_count, h.needs_update_room_count,
               h.stale_room_count
        FROM property.properties p
        JOIN analytics.v_owner_property_health h ON h.property_id = p.id
        WHERE p.deleted_at IS NULL
        """
    )
    op.execute(
        """
        GRANT SELECT ON analytics.v_complaint_daily_summary,
                        analytics.v_property_booking_conversion,
                        analytics.v_analytics_property_directory
        TO liv_analytics_service
        """
    )


def downgrade() -> None:
    op.execute("DROP VIEW analytics.v_analytics_property_directory")
    op.execute("DROP VIEW analytics.v_property_booking_conversion")
    op.execute("DROP VIEW analytics.v_complaint_daily_summary")
