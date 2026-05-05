"""FastAPI dependencies: tenant header, DB session."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Header
from sqlalchemy.ext.asyncio import AsyncSession

from ai_recruiter.config import get_settings
from ai_recruiter.storage import session_scope


async def get_org_id(x_org_id: str | None = Header(default=None)) -> str:
    return x_org_id or get_settings().default_org_id


async def get_session() -> AsyncIterator[AsyncSession]:
    async with session_scope() as session:
        yield session
