from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import case, func, or_

from app.core.config import Settings
from app.models.property import Property, Room


def freshness_status(
    verified_at: datetime | None,
    settings: Settings,
    now: datetime | None = None,
) -> str:
    if verified_at is None:
        return "STALE"
    now = now or datetime.now(timezone.utc)
    if verified_at.tzinfo is None:
        verified_at = verified_at.replace(tzinfo=timezone.utc)
    age = now - verified_at
    if age <= timedelta(days=settings.freshness_fresh_days):
        return "FRESH"
    if age <= timedelta(days=settings.freshness_needs_update_days):
        return "NEEDS_UPDATE"
    return "STALE"


def freshness_for_room(property_row: Property, room: Room, settings: Settings) -> dict[str, Any]:
    detail_timestamp = None
    if property_row.details_verified_at is not None and room.details_verified_at is not None:
        detail_timestamp = min(property_row.details_verified_at, room.details_verified_at)
    detail_status = freshness_status(detail_timestamp, settings)
    rent_status = freshness_status(room.rent_verified_at, settings)
    availability_status = freshness_status(room.availability_verified_at, settings)
    statuses = [detail_status, rent_status, availability_status]
    overall = (
        "STALE"
        if "STALE" in statuses
        else "NEEDS_UPDATE"
        if "NEEDS_UPDATE" in statuses
        else "FRESH"
    )
    timestamps = [
        property_row.details_verified_at,
        room.details_verified_at,
        room.rent_verified_at,
        room.availability_verified_at,
    ]
    return {
        "overall": overall,
        "details": detail_status,
        "rent": rent_status,
        "availability": availability_status,
        "last_verified_at": max((value for value in timestamps if value is not None), default=None),
    }


def freshness_expressions(settings: Settings) -> tuple[Any, Any, Any, Any, Any]:
    now = func.now()
    details_verified = case(
        (
            or_(
                Property.details_verified_at.is_(None),
                Room.details_verified_at.is_(None),
            ),
            None,
        ),
        else_=func.least(Property.details_verified_at, Room.details_verified_at),
    )
    details = _status_expression(details_verified, settings, now)
    rent = _status_expression(Room.rent_verified_at, settings, now)
    availability = _status_expression(Room.availability_verified_at, settings, now)
    overall = case(
        (or_(details == "STALE", rent == "STALE", availability == "STALE"), "STALE"),
        (
            or_(
                details == "NEEDS_UPDATE",
                rent == "NEEDS_UPDATE",
                availability == "NEEDS_UPDATE",
            ),
            "NEEDS_UPDATE",
        ),
        else_="FRESH",
    )
    last_verified_at = func.greatest(
        Property.details_verified_at,
        Room.details_verified_at,
        Room.rent_verified_at,
        Room.availability_verified_at,
    )
    return details, rent, availability, overall, last_verified_at


def _status_expression(timestamp: Any, settings: Settings, now: Any) -> Any:
    return case(
        (
            or_(
                timestamp.is_(None),
                timestamp < now - timedelta(days=settings.freshness_needs_update_days),
            ),
            "STALE",
        ),
        (timestamp < now - timedelta(days=settings.freshness_fresh_days), "NEEDS_UPDATE"),
        else_="FRESH",
    )
