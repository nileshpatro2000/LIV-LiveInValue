from sqlalchemy import Column, Table
from sqlalchemy.dialects.postgresql import UUID

from app.db.base import Base

user_profiles = Table(
    "user_profiles",
    Base.metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    schema="profile",
)

property_records = Table(
    "properties",
    Base.metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    schema="property",
)

room_records = Table(
    "rooms",
    Base.metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    schema="property",
)

booking_records = Table(
    "bookings",
    Base.metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    schema="booking",
)
