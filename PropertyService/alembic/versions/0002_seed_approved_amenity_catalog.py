"""Seed the approved amenity catalog with stable IDs.

Revision ID: 0002_property_amenity_catalog
Revises: 0001_property_baseline
"""

from uuid import NAMESPACE_URL, UUID, uuid5

from alembic import op
from sqlalchemy import text

revision = "0002_property_amenity_catalog"
down_revision = "0001_property_baseline"
branch_labels = None
depends_on = None

AMENITIES = (
    ("Wi-Fi", "Connectivity", "Wireless internet access is available."),
    ("Air conditioning", "Room", "Air conditioning is available in the room."),
    ("Attached bathroom", "Room", "The room has an attached bathroom."),
    ("Furnished", "Room", "The room includes furnishings."),
    ("Shared kitchen", "Kitchen", "Residents can use a shared kitchen."),
    ("Meals included", "Food", "Meals are included in the accommodation."),
    ("Washing machine", "Laundry", "A washing machine is available to residents."),
    ("Housekeeping", "Service", "Housekeeping service is available."),
    ("24/7 water supply", "Utilities", "Water is available throughout the day."),
    ("Power backup", "Utilities", "Backup power is available during outages."),
    ("CCTV", "Safety", "Common areas are monitored by CCTV."),
    ("Security guard", "Safety", "On-site security staff are available."),
    ("Parking", "Transport", "Resident parking is available."),
    ("Elevator", "Accessibility", "The building has an elevator."),
    ("Refrigerator", "Kitchen", "A refrigerator is available to residents."),
)


def _amenity_id(name: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"urn:liv:amenity:{name.casefold()}")


def upgrade() -> None:
    connection = op.get_bind()
    insert = text(
        """
        INSERT INTO property.amenities (id, name, category, description, is_active)
        VALUES (:id, :name, :category, :description, true)
        ON CONFLICT (name) DO NOTHING
        """
    )
    for name, category, description in AMENITIES:
        connection.execute(
            insert,
            {
                "id": _amenity_id(name),
                "name": name,
                "category": category,
                "description": description,
            },
        )


def downgrade() -> None:
    connection = op.get_bind()
    delete_if_unused = text(
        """
        DELETE FROM property.amenities a
        WHERE a.id = :id
          AND NOT EXISTS (
              SELECT 1 FROM property.property_amenities pa WHERE pa.amenity_id = a.id
          )
          AND NOT EXISTS (
              SELECT 1 FROM property.room_amenities ra WHERE ra.amenity_id = a.id
          )
          AND NOT EXISTS (
              SELECT 1 FROM intelligence.preference_amenities ia WHERE ia.amenity_id = a.id
          )
        """
    )
    for name, _, _ in AMENITIES:
        connection.execute(delete_if_unused, {"id": _amenity_id(name)})
