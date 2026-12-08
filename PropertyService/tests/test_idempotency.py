from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy.dialects.postgresql import dialect
from sqlalchemy.sql.dml import Insert
from sqlalchemy.sql.selectable import Select

from app.core.errors import AppError
from app.services.idempotency import execute_idempotently


class FakeSession:
    def __init__(self):
        self.record = None

    @asynccontextmanager
    async def begin(self):
        yield

    async def scalar(self, statement):
        if isinstance(statement, Insert):
            if self.record is not None:
                return None
            values = statement.compile(dialect=dialect()).params
            self.record = SimpleNamespace(
                id=values["id"],
                scope=values["scope"],
                idempotency_key=values["idempotency_key"],
                request_hash=values["request_hash"],
                response_status=None,
                response_body=None,
                expires_at=values["expires_at"],
            )
            return self.record
        if isinstance(statement, Select):
            return self.record
        raise AssertionError(f"Unexpected statement: {statement}")


@pytest.mark.asyncio
async def test_idempotent_create_replays_response_and_rejects_body_mismatch():
    session = FakeSession()
    calls = 0

    async def create():
        nonlocal calls
        calls += 1
        return {"id": "property-1", "status": "DRAFT"}

    first = await execute_idempotently(
        session, "property:create", "request-1", {"name": "LIV"}, create
    )
    replay = await execute_idempotently(
        session, "property:create", "request-1", {"name": "LIV"}, create
    )

    assert first == replay
    assert calls == 1

    with pytest.raises(AppError) as error:
        await execute_idempotently(
            session, "property:create", "request-1", {"name": "Other"}, create
        )

    assert error.value.code == "IDEMPOTENCY_KEY_REUSED"
    assert calls == 1


@pytest.mark.asyncio
async def test_expired_idempotency_key_can_be_reused():
    session = FakeSession()

    async def create():
        return {"id": "first"}

    await execute_idempotently(session, "property:create", "request-1", {"name": "First"}, create)
    session.record.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)

    async def create_second():
        return {"id": "second"}

    result = await execute_idempotently(
        session, "property:create", "request-1", {"name": "Second"}, create_second
    )

    assert result == {"id": "second"}
