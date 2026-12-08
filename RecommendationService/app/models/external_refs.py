from sqlalchemy import Column, Table
from sqlalchemy.dialects.postgresql import UUID

from app.db.base import Base

user_profiles = Table(
    "user_profiles",
    Base.metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    schema="profile",
)

properties = Table(
    "properties",
    Base.metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    schema="property",
)

rooms = Table(
    "rooms",
    Base.metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    schema="property",
)

amenities = Table(
    "amenities",
    Base.metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    schema="property",
)
