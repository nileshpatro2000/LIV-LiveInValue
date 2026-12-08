from app.schemas.analytics import DateRange
from app.services.analytics_service import (
    _booking_metrics,
    _complaint_metrics,
    _review_summary,
    _status_snapshot,
)


def test_complaint_denominator_includes_acknowledged_and_resolution_is_weighted():
    rows = [
        {
            "status": "ACKNOWLEDGED",
            "complaint_count": 2,
            "resolution_observation_count": 0,
            "average_resolution_hours": None,
        },
        {
            "status": "RESOLVED",
            "complaint_count": 1,
            "resolution_observation_count": 2,
            "average_resolution_hours": 3,
        },
        {
            "status": "USER_CONFIRMED",
            "complaint_count": 1,
            "resolution_observation_count": 1,
            "average_resolution_hours": 6,
        },
    ]

    metrics = _complaint_metrics(rows)

    assert metrics.total == 4
    assert metrics.resolved == 1
    assert metrics.user_confirmed == 1
    assert metrics.resolution_rate == 0.5
    assert metrics.average_resolution_hours == 4


def test_all_time_complaint_total_includes_every_status():
    snapshot = _status_snapshot(
        [
            {"status": "OPEN", "complaint_count": 1},
            {"status": "ACKNOWLEDGED", "complaint_count": 2},
            {"status": "USER_CONFIRMED", "complaint_count": 1},
        ]
    )

    assert snapshot.total == 4
    assert snapshot.resolution_rate == 0.25


def test_booking_conversion_uses_payment_confirmed_cohort_count():
    metrics = _booking_metrics(
        [
            {
                "request_count": 5,
                "approved_count": 4,
                "payment_confirmed_count": 2,
            }
        ]
    )

    assert metrics.requests == 5
    assert metrics.approved == 4
    assert metrics.confirmed == 2
    assert metrics.conversion_rate == 0.4


def test_empty_metric_inputs_return_zero_rates():
    assert _complaint_metrics([]).resolution_rate == 0
    assert _booking_metrics([]).conversion_rate == 0
    assert DateRange(from_date="2026-01-01", to_date="2026-01-02").to_date.isoformat() == "2026-01-02"


def test_review_average_is_weighted_by_visible_review_count():
    summary = _review_summary(
        [
            {"average_rating": 5, "review_count": 1},
            {"average_rating": 3, "review_count": 3},
        ]
    )

    assert summary.average_rating == 3.5
    assert summary.review_count == 4
