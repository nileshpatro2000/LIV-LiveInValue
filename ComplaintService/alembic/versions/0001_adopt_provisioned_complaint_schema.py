"""Verify the provisioned complaint schema without recreating shared tables."""

from alembic import op
from sqlalchemy import text

revision = "0001_complaint_baseline"
down_revision = None
branch_labels = ("complaint_service",)
depends_on = None

REQUIRED_TABLES = (
    "complaints",
    "complaint_status_history",
    "complaint_attachments",
    "reviews",
)
REQUIRED_COLUMNS = {
    "complaints": {
        "id", "tenant_id", "owner_id", "property_id", "room_id", "booking_id", "title", "description",
        "category", "predicted_category", "priority", "predicted_priority", "sentiment",
        "predicted_sentiment", "classification_confidence", "classification_model_version",
        "classification_status", "classification_attempts", "classification_updated_at",
        "classification_error_code", "status", "resolution_note", "created_at", "updated_at",
        "acknowledged_at", "resolved_at", "user_confirmed_at",
    },
    "complaint_status_history": {
        "id", "complaint_id", "from_status", "to_status", "actor_user_id", "actor_role", "note", "created_at",
    },
    "complaint_attachments": {
        "id", "complaint_id", "uploaded_by", "storage_path", "file_name", "content_type",
        "file_size_bytes", "created_at",
    },
    "reviews": {
        "id", "booking_id", "tenant_id", "property_id", "overall_rating", "cleanliness_rating",
        "food_rating", "wifi_rating", "maintenance_rating", "location_rating", "comment",
        "moderation_status", "created_at", "updated_at",
    },
}


def upgrade() -> None:
    connection = op.get_bind()
    missing = [
        name
        for name in REQUIRED_TABLES
        if connection.scalar(
            text("SELECT to_regclass(:qualified_name)"),
            {"qualified_name": f"complaint.{name}"},
        )
        is None
    ]
    if missing:
        raise RuntimeError(
            "The Supabase complaint schema is not provisioned. Missing tables: "
            + ", ".join(missing)
        )
    missing_columns: list[str] = []
    for table_name, expected_columns in REQUIRED_COLUMNS.items():
        existing_columns = set(
            connection.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema = 'complaint' AND table_name = :table_name"
                ),
                {"table_name": table_name},
            ).scalars()
        )
        absent = expected_columns - existing_columns
        if absent:
            missing_columns.extend(f"{table_name}.{column}" for column in sorted(absent))
    if missing_columns:
        raise RuntimeError(
            "The Supabase complaint schema is missing required columns: "
            + ", ".join(missing_columns)
        )


def downgrade() -> None:
    raise RuntimeError(
        "The provisioned platform schema is shared and cannot be downgraded by this service."
    )
