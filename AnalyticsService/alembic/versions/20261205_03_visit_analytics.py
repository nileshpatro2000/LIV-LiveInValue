"""Add safe visit aggregates and apply the requested freshness bands.

Revision ID: 20261205_03
Revises: 20261205_02
"""

from alembic import op

revision = "20261205_03"
down_revision = "20261205_02"
branch_labels = None
depends_on = None

RUNTIME_ROLE = "liv_analytics_service"
VIEW_NAMES = (
    "v_owner_property_health",
    "v_visit_overview",
    "v_property_visit_summary",
    "v_analytics_property_directory",
)


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_property_visit_summary AS
        SELECT property_id, count(*)::bigint AS visit_count
        FROM property.visit_events
        WHERE property_id IS NOT NULL
        GROUP BY property_id
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_visit_overview AS
        SELECT count(*) FILTER (WHERE property_id IS NULL)::bigint
                   AS portal_visit_count
        FROM property.visit_events
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_owner_property_health AS
        SELECT p.id AS property_id, p.owner_id,
               coalesce(r.average_rating, 0)::numeric(4,2) AS average_rating,
               coalesce(r.review_count, 0)::bigint AS review_count,
               coalesce(c.complaint_count, 0)::bigint AS complaint_count,
               coalesce(c.resolved_complaint_count, 0)::bigint
                   AS resolved_complaint_count,
               coalesce(rm.fresh_room_count, 0)::bigint AS fresh_room_count,
               coalesce(rm.needs_update_room_count, 0)::bigint
                   AS needs_update_room_count,
               coalesce(rm.stale_room_count, 0)::bigint AS stale_room_count,
               coalesce(rm.room_count, 0)::bigint AS room_count,
               coalesce(pv.visit_count, 0)::bigint AS visit_count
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
                             >= now() - interval '30 days'
                   )::bigint AS fresh_room_count,
                   count(*) FILTER (
                       WHERE details_verified_at IS NOT NULL
                         AND rent_verified_at IS NOT NULL
                         AND availability_verified_at IS NOT NULL
                         AND least(details_verified_at, rent_verified_at, availability_verified_at)
                             < now() - interval '30 days'
                         AND least(details_verified_at, rent_verified_at, availability_verified_at)
                             >= now() - interval '45 days'
                   )::bigint AS needs_update_room_count,
                   count(*) FILTER (
                       WHERE details_verified_at IS NULL
                          OR rent_verified_at IS NULL
                          OR availability_verified_at IS NULL
                          OR least(details_verified_at, rent_verified_at, availability_verified_at)
                             < now() - interval '45 days'
                   )::bigint AS stale_room_count
            FROM property.rooms
            WHERE deleted_at IS NULL
            GROUP BY property_id
        ) rm ON rm.property_id = p.id
        LEFT JOIN analytics.v_property_visit_summary pv ON pv.property_id = p.id
        """
    )
    op.execute(
        """
        CREATE OR REPLACE VIEW analytics.v_analytics_property_directory AS
        SELECT p.id AS property_id, p.owner_id, p.name, p.city, p.listing_status,
               h.average_rating, h.review_count, h.complaint_count,
               h.room_count, h.fresh_room_count, h.needs_update_room_count,
               h.stale_room_count, h.visit_count
        FROM property.properties p
        JOIN analytics.v_owner_property_health h ON h.property_id = p.id
        WHERE p.deleted_at IS NULL
        """
    )

    op.execute("ALTER VIEW analytics.v_owner_property_health OWNER TO postgres")
    op.execute("ALTER VIEW analytics.v_visit_overview OWNER TO postgres")
    op.execute("ALTER VIEW analytics.v_property_visit_summary OWNER TO postgres")
    op.execute(
        "ALTER VIEW analytics.v_analytics_property_directory OWNER TO postgres"
    )
    for view_name in VIEW_NAMES:
        op.execute(
            f"REVOKE ALL PRIVILEGES ON TABLE analytics.{view_name} "
            f"FROM PUBLIC, {RUNTIME_ROLE}"
        )
        op.execute(
            f"GRANT SELECT ON TABLE analytics.{view_name} TO {RUNTIME_ROLE}"
        )


def downgrade() -> None:
    raise RuntimeError(
        "Visit analytics and corrected freshness thresholds are forward-only."
    )
