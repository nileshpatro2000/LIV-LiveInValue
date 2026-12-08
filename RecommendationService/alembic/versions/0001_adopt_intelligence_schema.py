"""Validate provisioned Intelligence tables and seed the baseline config if empty."""

import json

import sqlalchemy as sa
from alembic import op

revision = "0001_adopt_intelligence_schema"
down_revision = None
branch_labels = None
depends_on = None

BASELINE_WEIGHTS = {
    "budget": 30,
    "location": 25,
    "room_type": 15,
    "amenities": 15,
    "availability": 10,
    "rating": 3,
    "freshness": 2,
}

REQUIRED_COLUMNS = {
    "user_preferences": {
        "id", "user_id", "city", "minimum_budget_paise", "maximum_budget_paise",
        "available_from", "strict_budget", "created_at", "updated_at",
    },
    "preference_locations": {"id", "preference_id", "locality", "priority_order", "created_at"},
    "preference_room_types": {"preference_id", "room_type", "created_at"},
    "preference_amenities": {"preference_id", "amenity_id", "is_required", "created_at"},
    "matching_configurations": {"id", "version", "weights", "is_active", "created_at", "created_by"},
    "matching_runs": {
        "id", "tenant_id", "configuration_id", "filters_snapshot", "status", "created_at", "completed_at",
    },
    "matching_results": {
        "id", "run_id", "property_id", "room_id", "total_score", "component_scores",
        "explanations", "rank", "created_at",
    },
    "complaint_classification_results": {
        "id", "complaint_id", "input_text_hash", "predicted_category", "category_confidence",
        "predicted_sentiment", "sentiment_score", "predicted_priority", "model_version",
        "features_summary", "created_at",
    },
}

REQUIRED_ENUMS = {
    ("property", "room_type"),
    ("intelligence", "matching_run_status"),
    ("complaint", "complaint_category"),
    ("complaint", "sentiment_label"),
    ("complaint", "complaint_priority"),
}


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    tables = set(inspector.get_table_names(schema="intelligence"))
    missing_tables = sorted(set(REQUIRED_COLUMNS) - tables)
    if missing_tables:
        raise RuntimeError(f"Provisioned Intelligence schema is missing tables: {missing_tables}")
    for table_name, expected_columns in REQUIRED_COLUMNS.items():
        actual_columns = {item["name"] for item in inspector.get_columns(table_name, schema="intelligence")}
        missing_columns = sorted(expected_columns - actual_columns)
        if missing_columns:
            raise RuntimeError(
                f"intelligence.{table_name} is missing required columns: {missing_columns}"
            )

    for schema_name, type_name in REQUIRED_ENUMS:
        exists = connection.execute(
            sa.text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM pg_type AS t
                    JOIN pg_namespace AS n ON n.oid = t.typnamespace
                    WHERE n.nspname = :schema_name AND t.typname = :type_name
                )
                """
            ),
            {"schema_name": schema_name, "type_name": type_name},
        ).scalar_one()
        if not exists:
            raise RuntimeError(f"Required enum {schema_name}.{type_name} is not provisioned")

    active = connection.execute(
        sa.text(
            "SELECT version, weights FROM intelligence.matching_configurations WHERE is_active = true"
        )
    ).mappings().all()
    if len(active) > 1:
        raise RuntimeError("Multiple active matching configurations exist")
    if active:
        _validate_weights(active[0]["weights"], active[0]["version"])
        return

    configuration_count = connection.execute(
        sa.text("SELECT count(*) FROM intelligence.matching_configurations")
    ).scalar_one()
    if configuration_count:
        raise RuntimeError(
            "Matching configurations exist but none is active; resolve this state before migration"
        )
    connection.execute(
        sa.text(
            """
            INSERT INTO intelligence.matching_configurations (version, weights, is_active)
            VALUES (:version, CAST(:weights AS jsonb), true)
            """
        ),
        {"version": "baseline-v1", "weights": json.dumps(BASELINE_WEIGHTS)},
    )


def downgrade() -> None:
    raise RuntimeError(
        "This migration adopts shared Intelligence tables and seeds a referenced baseline configuration; "
        "downgrade is intentionally unsupported."
    )


def _validate_weights(weights, version: str) -> None:
    if not isinstance(weights, dict):
        raise RuntimeError(f"Active matching configuration {version!r} has invalid weights")
    if set(weights) != set(BASELINE_WEIGHTS):
        raise RuntimeError(f"Active matching configuration {version!r} has unexpected weight keys")
    if any(type(value) is not int or value < 0 for value in weights.values()):
        raise RuntimeError(f"Active matching configuration {version!r} has invalid weight values")
    if sum(weights.values()) != 100:
        raise RuntimeError(f"Active matching configuration {version!r} weights do not sum to 100")
