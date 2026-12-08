"""Verify the provisioned booking schema without recreating shared tables."""

from alembic import op
from sqlalchemy import text

revision = "0001_booking_baseline"
down_revision = None
branch_labels = ("booking_service",)
depends_on = None

REQUIRED_TABLES = (
    "bookings",
    "booking_status_history",
    "payments",
    "payment_events",
)


def upgrade() -> None:
    connection = op.get_bind()
    missing = [
        name
        for name in REQUIRED_TABLES
        if connection.scalar(
            text("SELECT to_regclass(:qualified_name)"),
            {"qualified_name": f"booking.{name}"},
        )
        is None
    ]
    if missing:
        raise RuntimeError(
            "The Supabase booking schema is not provisioned. Missing tables: "
            + ", ".join(missing)
        )


def downgrade() -> None:
    raise RuntimeError(
        "The provisioned platform schema is shared and cannot be downgraded by this service."
    )
