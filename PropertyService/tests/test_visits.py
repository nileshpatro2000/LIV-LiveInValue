from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock
import uuid

import pytest
from sqlalchemy.dialects.postgresql import dialect

from app.core.errors import AppError
from app.services.property_service import PropertyService


@asynccontextmanager
async def transaction():
    yield


def create_service() -> PropertyService:
    return PropertyService(MagicMock(), MagicMock(), MagicMock())


@pytest.mark.asyncio
async def test_portal_visit_is_recorded_without_property_lookup():
    session = MagicMock()
    session.begin = MagicMock(side_effect=transaction)
    session.execute = AsyncMock()
    session.scalar = AsyncMock()
    event_id = uuid.uuid4()

    result = await create_service().record_visit(session, event_id, None)

    assert result == {"recorded": True}
    session.scalar.assert_not_awaited()
    statement = session.execute.await_args.args[0]
    compiled = str(statement.compile(dialect=dialect()))
    assert "ON CONFLICT DO NOTHING" in compiled
    assert statement.compile(dialect=dialect()).params["event_id"] == event_id


@pytest.mark.asyncio
async def test_property_visit_requires_a_published_non_deleted_listing():
    session = MagicMock()
    session.begin = MagicMock(side_effect=transaction)
    session.scalar = AsyncMock(return_value=None)
    session.execute = AsyncMock()

    with pytest.raises(AppError) as raised:
        await create_service().record_visit(
            session,
            uuid.uuid4(),
            uuid.uuid4(),
        )

    assert raised.value.status_code == 404
    session.execute.assert_not_awaited()
