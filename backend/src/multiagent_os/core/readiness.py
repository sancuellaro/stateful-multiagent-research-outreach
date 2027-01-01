"""Dependency checks for GET /readyz."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.core.config import Settings, get_settings


@dataclass(frozen=True)
class ReadinessReport:
    ready: bool
    database: bool
    alembic_at_head: bool
    vector_extension: bool
    worker_heartbeat: bool

    def as_dict(self) -> dict[str, bool]:
        return {
            "database": self.database,
            "alembic_at_head": self.alembic_at_head,
            "vector_extension": self.vector_extension,
            "worker_heartbeat": self.worker_heartbeat,
        }


def _alembic_ini_path() -> str:
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "alembic.ini"
        if candidate.is_file():
            return str(candidate)
    return "alembic.ini"


async def _check_database(session: AsyncSession) -> bool:
    try:
        await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def _check_vector(session: AsyncSession) -> bool:
    try:
        row = await session.execute(
            text("SELECT 1 FROM pg_extension WHERE extname = 'vector' LIMIT 1")
        )
        return bool(row.scalar() == 1)
    except Exception:
        return False


async def _check_alembic_head(session: AsyncSession) -> bool:
    try:
        script = ScriptDirectory.from_config(Config(_alembic_ini_path()))
        head = script.get_current_head()
        if head is None:
            return False
        current = await session.scalar(text("SELECT version_num FROM alembic_version LIMIT 1"))
        return bool(current == head)
    except Exception:
        return False


async def _check_worker_heartbeat(session: AsyncSession, *, max_age: timedelta) -> bool:
    try:
        last_seen = await session.scalar(
            text(
                """
                SELECT last_seen_at
                FROM worker_heartbeats
                WHERE worker_name = :name
                LIMIT 1
                """
            ),
            {"name": "default"},
        )
        if last_seen is None:
            return False
        if last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=UTC)
        return bool(datetime.now(UTC) - last_seen <= max_age)
    except Exception:
        return False


async def gather_readiness(
    session: AsyncSession,
    settings: Settings | None = None,
) -> ReadinessReport:
    cfg = settings or get_settings()
    max_age = timedelta(seconds=cfg.worker_heartbeat_max_age_seconds)
    database = await _check_database(session)
    vector_extension = await _check_vector(session) if database else False
    alembic_at_head = await _check_alembic_head(session) if database else False
    worker_heartbeat = (
        await _check_worker_heartbeat(session, max_age=max_age) if database else False
    )
    ready = database and alembic_at_head and vector_extension and worker_heartbeat
    return ReadinessReport(
        ready=ready,
        database=database,
        alembic_at_head=alembic_at_head,
        vector_extension=vector_extension,
        worker_heartbeat=worker_heartbeat,
    )
