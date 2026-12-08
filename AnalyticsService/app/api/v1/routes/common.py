import math
from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import Request

from app.core.errors import AppError
from app.schemas.analytics import DateRange


def resolve_period(from_date: date | None, to_date: date | None) -> DateRange:
    if from_date is None and to_date is None:
        end = datetime.now(timezone.utc).date()
        start = end - timedelta(days=29)
        return DateRange(from_date=start, to_date=end)
    if from_date is None or to_date is None:
        raise AppError(
            "VALIDATION_ERROR",
            "from_date and to_date must be supplied together.",
            422,
            {"fields": [{"field": "from_date,to_date", "message": "Both dates are required."}]},
        )
    if from_date > to_date:
        raise AppError(
            "VALIDATION_ERROR",
            "from_date must be on or before to_date.",
            422,
            {"fields": [{"field": "from_date", "message": "Must not be after to_date."}]},
        )
    return DateRange(from_date=from_date, to_date=to_date)


def single_response(request: Request, data: Any) -> dict[str, Any]:
    return {"data": data, "request_id": request.state.request_id}


def list_response(
    request: Request,
    items: list[Any],
    *,
    page: int,
    page_size: int,
    total: int,
    period: DateRange | None = None,
) -> dict[str, Any]:
    response = {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": math.ceil(total / page_size) if total else 0,
        "request_id": request.state.request_id,
    }
    if period is not None:
        response["period"] = period
    return response


def get_analytics_service(request: Request):
    return request.app.state.analytics_service
