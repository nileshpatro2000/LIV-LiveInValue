from datetime import date, timedelta

import pytest

from app.api.v1.routes.common import resolve_period
from app.core.errors import AppError


def test_default_period_is_last_30_inclusive_utc_days():
    period = resolve_period(None, None)

    assert period.to_date - period.from_date == timedelta(days=29)


@pytest.mark.parametrize(
    ("start", "end"),
    [(date(2026, 1, 1), None), (None, date(2026, 1, 2))],
)
def test_date_range_requires_both_bounds(start, end):
    with pytest.raises(AppError) as error:
        resolve_period(start, end)

    assert error.value.code == "VALIDATION_ERROR"
    assert error.value.status_code == 422


def test_date_range_rejects_reversed_bounds():
    with pytest.raises(AppError) as error:
        resolve_period(date(2026, 2, 1), date(2026, 1, 1))

    assert error.value.code == "VALIDATION_ERROR"
