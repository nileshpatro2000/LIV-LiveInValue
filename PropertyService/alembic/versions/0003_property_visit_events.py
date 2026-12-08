"""Persist anonymous portal and property page views.

Revision ID: 0003_property_visit_events
Revises: 0002_property_amenity_catalog
"""

from alembic import op

revision = "0003_property_visit_events"
down_revision = "0002_property_amenity_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE property.visit_events (
            event_id uuid PRIMARY KEY,
            property_id uuid REFERENCES property.properties(id) ON DELETE CASCADE,
            created_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        CREATE INDEX ix_visit_events_property_created
            ON property.visit_events (property_id, created_at)
        """
    )
    op.execute(
        """
        CREATE INDEX ix_visit_events_created_at
            ON property.visit_events (created_at)
        """
    )
    op.execute("ALTER TABLE property.visit_events ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE property.visit_events FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY property_visit_events_insert
            ON property.visit_events
            FOR INSERT TO liv_property_service
            WITH CHECK (true)
        """
    )
    op.execute(
        "GRANT INSERT ON property.visit_events TO liv_property_service"
    )


def downgrade() -> None:
    raise RuntimeError(
        "Visit history is retained; this migration is forward-only."
    )
