import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, SmallInteger, String, Table, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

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
    Column("property_id", UUID(as_uuid=True), nullable=False),
    schema="property",
)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint("scope", "idempotency_key"),
        {"schema": "platform"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    scope: Mapped[str] = mapped_column(String(100), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_status: Mapped[int | None] = mapped_column(SmallInteger)
    response_body: Mapped[dict | None] = mapped_column(JSONB)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
