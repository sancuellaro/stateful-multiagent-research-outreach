"""Fixtures for Postgres integration tests (real DB, app role — not superuser)."""

from __future__ import annotations

import asyncio
import os
import sys
import uuid

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from tests.factories import IsolationFixtures, build_isolation_fixtures

from multiagent_os.core.config import get_settings
from multiagent_os.db.models import Company, Workspace
from multiagent_os.db.session import reset_engine_cache, tenant_session

_REPO_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(_REPO_ROOT / ".env", override=True)

if os.environ.get("POSTGRES_HOST") == "db":
    import socket

    try:
        socket.getaddrinfo("db", int(os.environ.get("POSTGRES_PORT", "5432")))
    except OSError:
        os.environ["POSTGRES_HOST"] = "127.0.0.1"

_app_user = os.environ["POSTGRES_APP_USER"]
_app_pass = os.environ["DB_APP_PASSWORD"]
_host = os.environ["POSTGRES_HOST"]
_port = os.environ["POSTGRES_PORT"]
_db = os.environ["POSTGRES_DB"]
os.environ["DATABASE_URL"] = f"postgresql+psycopg://{_app_user}:{_app_pass}@{_host}:{_port}/{_db}"


@pytest.fixture(autouse=True)
def _integration_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    get_settings.cache_clear()
    reset_engine_cache()


def _admin_async_url() -> str:
    host = os.environ.get("POSTGRES_HOST", "127.0.0.1")
    port = os.environ["POSTGRES_PORT"]
    db = os.environ["POSTGRES_DB"]
    user = os.environ.get("MULTIAGENT_ADMIN_DB_USER", "multiagent_admin")
    password = os.environ.get("MULTIAGENT_ADMIN_DB_PASSWORD", os.environ["DB_APP_PASSWORD"])
    return f"postgresql+psycopg://{user}:{password}@{host}:{port}/{db}"


@pytest.fixture(scope="session")
def admin_engine() -> AsyncEngine:
    return create_async_engine(_admin_async_url(), pool_pre_ping=True)


@pytest.fixture
async def tenant_pair(admin_engine: AsyncEngine) -> tuple[uuid.UUID, uuid.UUID]:
    ws_a = uuid.uuid4()
    ws_b = uuid.uuid4()

    async with AsyncSession(admin_engine) as session, session.begin():
        session.add_all(
            [
                Workspace(id=ws_a, name="Tenant A", slug=f"tenant-a-{ws_a.hex[:8]}"),
                Workspace(id=ws_b, name="Tenant B", slug=f"tenant-b-{ws_b.hex[:8]}"),
            ]
        )

    async with tenant_session(ws_a) as session:
        session.add(Company(workspace_id=ws_a, name="Company A"))

    async with tenant_session(ws_b) as session:
        session.add(Company(workspace_id=ws_b, name="Company B"))

    return ws_a, ws_b


@pytest.fixture(scope="session")
def isolation_fixtures(admin_engine: AsyncEngine) -> IsolationFixtures:
    """Two workspaces (A/B), one user each, plus an admin — isolated by unique IDs."""

    async def _build() -> IsolationFixtures:
        return await build_isolation_fixtures(admin_engine)

    return asyncio.run(_build())
