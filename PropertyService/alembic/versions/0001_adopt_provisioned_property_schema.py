"""Adopt the Supabase property schema provisioned by the platform baseline.

Revision ID: 0001_property_baseline
Revises:
"""
from alembic import op
from sqlalchemy import text

revision = "0001_property_baseline"
down_revision = None
branch_labels = ("property_service",)
depends_on = None


REQUIRED_TABLES = (
    "properties",
    "property_images",
    "rooms",
    "room_images",
    "amenities",
    "property_amenities",
    "room_amenities",
    "room_inventory_reservations",
    "saved_properties",
)


def upgrade() -> None:
    connection = op.get_bind()
    missing = [
        name
        for name in REQUIRED_TABLES
        if connection.scalar(
            text("SELECT to_regclass(:qualified_name)"),
            {"qualified_name": f"property.{name}"},
        )
        is None
    ]
    if missing:
        raise RuntimeError(
            "The Supabase property schema is not provisioned. Missing tables: "
            + ", ".join(missing)
        )


def downgrade() -> None:
    raise RuntimeError("The provisioned platform schema is shared and cannot be downgraded by this service.")
