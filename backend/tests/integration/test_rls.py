"""Row-level security integration tests (PostgreSQL, multiagent_app role)."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from multiagent_os.db.models import AuditLog, Company
from multiagent_os.db.session import plain_session, tenant_session

pytestmark = pytest.mark.integration


async def test_rls_blocks_cross_tenant_read(
    tenant_pair: tuple[uuid.UUID, uuid.UUID],
) -> None:
    ws_a, _ws_b = tenant_pair
    async with tenant_session(ws_a) as session:
        result = await session.scalars(select(Company))
        names = {row.name for row in result}
    assert names == {"Company A"}


async def test_rls_blocks_cross_tenant_write(
    tenant_pair: tuple[uuid.UUID, uuid.UUID],
) -> None:
    ws_a, ws_b = tenant_pair
    async with tenant_session(ws_a) as session:
        session.add(Company(workspace_id=ws_b, name="Illegal hop"))
        with pytest.raises(DBAPIError):
            await session.flush()


async def test_no_context_returns_nothing(
    tenant_pair: tuple[uuid.UUID, uuid.UUID],
) -> None:
    del tenant_pair
    async with plain_session() as session:
        count = await session.scalar(select(func.count()).select_from(Company))
    assert count == 0


async def test_audit_log_is_append_only(tenant_pair: tuple[uuid.UUID, uuid.UUID]) -> None:
    ws_a, _ = tenant_pair
    log_id: uuid.UUID
    async with tenant_session(ws_a) as session:
        row = AuditLog(workspace_id=ws_a, action="created", metadata_json={"k": "v"})
        session.add(row)
        await session.flush()
        log_id = row.id

    async with tenant_session(ws_a) as session:
        with pytest.raises(DBAPIError):
            await session.execute(
                text("UPDATE audit_logs SET action = 'tampered' WHERE id = :id"),
                {"id": log_id},
            )
