import uuid

import pytest

from app.core.errors import AppError
from app.schemas.analytics import DateRange
from app.services.analytics_service import AnalyticsService

OWNER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
PROPERTY_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")


class MissingPropertyRepository:
    def __init__(self):
        self.owner_id = None
        self.property_id = None

    async def owner_properties(self, session, owner_id, property_id):
        self.owner_id = owner_id
        self.property_id = property_id
        return []


@pytest.mark.asyncio
async def test_owner_health_returns_not_found_for_unowned_property():
    repository = MissingPropertyRepository()
    service = AnalyticsService(repository)

    with pytest.raises(AppError) as error:
        await service.owner_property_health(
            object(),
            OWNER_ID,
            PROPERTY_ID,
            DateRange(from_date="2026-01-01", to_date="2026-01-31"),
        )

    assert error.value.code == "NOT_FOUND"
    assert repository.owner_id == OWNER_ID
    assert repository.property_id == PROPERTY_ID
