from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import read_only_session


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async for session in read_only_session(request.app.state.session_factory):
        yield session
