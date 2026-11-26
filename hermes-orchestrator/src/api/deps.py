"""Shared FastAPI dependencies."""
from typing import AsyncIterator
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_session


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency for database session."""
    async with get_session() as session:
        yield session
