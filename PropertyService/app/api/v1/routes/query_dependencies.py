from datetime import date
from typing import Annotated
import uuid

from fastapi import Query
from pydantic import ValidationError

from app.core.errors import AppError
from app.models.property import PropertyType, RoomType
from app.schemas.property import SearchFilters


def search_filters(
    city: str | None = Query(default=None, max_length=100),
    localities: Annotated[list[str], Query(max_length=120)] = [],
    min_rent_paise: int | None = Query(default=None, ge=0),
    max_rent_paise: int | None = Query(default=None, ge=0),
    property_types: list[PropertyType] = Query(default=[]),
    room_types: list[RoomType] = Query(default=[]),
    amenity_ids: list[uuid.UUID] = Query(default=[]),
    available_from: date | None = None,
    freshness: list[str] = Query(default=[]),
    sort: str = Query(default="freshness"),
) -> SearchFilters:
    try:
        return SearchFilters(
            city=city,
            localities=localities,
            min_rent_paise=min_rent_paise,
            max_rent_paise=max_rent_paise,
            property_types=property_types,
            room_types=room_types,
            amenity_ids=amenity_ids,
            available_from=available_from,
            freshness=freshness,
            sort=sort,
        )
    except ValidationError as exc:
        fields = [
            {
                "field": ".".join(str(item) for item in error["loc"]),
                "message": error["msg"],
            }
            for error in exc.errors()
        ]
        raise AppError("VALIDATION_ERROR", "Search filters are invalid.", 422, {"fields": fields}) from exc
