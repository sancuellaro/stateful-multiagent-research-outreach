"""Async SQLAlchemy session factory and tenant-scoped transactions."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from multiagent_os.core.config import get_settings
from multiagent_os.db.rls import TENANT_CONTEXT_SETTING


def reset_engine_cache() -> None:
    get_async_engine.cache_clear()
    get_sessionmaker.cache_clear()


@lru_cache(maxsize=1)
def get_async_engine() -> AsyncEngine:
    settings = get_settings()
    return create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
    )


@lru_cache(maxsize=1)
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_async_engine(), expire_on_commit=False)


@asynccontextmanager
async def tenant_session(workspace_id: uuid.UUID) -> AsyncIterator[AsyncSession]:
    """Open a transaction with ``app.workspace_id`` set for RLS policies."""
    session_factory = get_sessionmaker()
    async with session_factory() as session, session.begin():
        await session.execute(
            text("SELECT set_config(:key, :value, true)"),
            {"key": TENANT_CONTEXT_SETTING, "value": str(workspace_id)},
        )
        yield session


@asynccontextmanager
async def plain_session() -> AsyncIterator[AsyncSession]:
    """Session without tenant context (RLS hides tenant rows)."""
    session_factory = get_sessionmaker()
    async with session_factory() as session, session.begin():
        yield session


async def get_request_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one transaction per request (commit on success)."""
    session_factory = get_sessionmaker()
    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
