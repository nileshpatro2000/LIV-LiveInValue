from datetime import date
import uuid

import pytest

from app.repositories.analytics_repository import AnalyticsRepository

OWNER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")


class EmptyMappingResult:
    def mappings(self):
        return self

    def all(self):
        return []

    def first(self):
        return {"total": 0}


class RecordingSession:
    def __init__(self):
        self.calls = []

    async def execute(self, statement, params):
        self.calls.append((str(statement), params))
        return EmptyMappingResult()


@pytest.mark.asyncio
async def test_owner_property_query_always_filters_by_authenticated_owner():
    session = RecordingSession()

    await AnalyticsRepository().owner_properties(session, OWNER_ID)

    statement, params = session.calls[0]
    assert "WHERE owner_id = :owner_id" in statement
    assert params["owner_id"] == OWNER_ID


@pytest.mark.asyncio
async def test_owner_complaint_page_scopes_every_query_to_authenticated_owner():
    session = RecordingSession()

    await AnalyticsRepository().owner_complaint_page(
        session,
        owner_id=OWNER_ID,
        property_id=None,
        status=None,
        category=None,
        from_date=date(2026, 1, 1),
        to_date=date(2026, 1, 31),
        page=1,
        page_size=20,
    )

    assert len(session.calls) == 2
    for statement, params in session.calls:
        assert "h.owner_id = :owner_id" in statement
        assert params["owner_id"] == OWNER_ID


@pytest.mark.asyncio
async def test_nullable_filters_are_explicitly_typed_for_postgres():
    session = RecordingSession()
    repository = AnalyticsRepository()
    period_start = date(2026, 1, 1)
    period_end = date(2026, 1, 31)

    await repository.owner_properties(session, OWNER_ID)
    await repository.complaint_period_rows(
        session,
        period_start,
        period_end,
        owner_id=None,
        property_id=None,
    )
    await repository.owner_booking_rows(
        session,
        OWNER_ID,
        period_start,
        period_end,
    )
    await repository.owner_complaint_page(
        session,
        owner_id=OWNER_ID,
        property_id=None,
        status=None,
        category=None,
        from_date=period_start,
        to_date=period_end,
        page=1,
        page_size=20,
    )
    await repository.admin_property_page(
        session,
        city=None,
        owner_id=None,
        page=1,
        page_size=20,
    )

    statements = "\n".join(statement for statement, _ in session.calls)
    assert "CAST(:property_id AS uuid) IS NULL" in statements
    assert "CAST(:owner_id AS uuid) IS NULL" in statements
    assert "CAST(:status AS text) IS NULL" in statements
    assert "CAST(:category AS text) IS NULL" in statements
    assert "CAST(:city AS text) IS NULL" in statements
