"""LLM managed-credit quota integration tests."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from fastapi import HTTPException
from langchain_core.messages import HumanMessage
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from multiagent_os.db.models import Workspace
from multiagent_os.db.session import tenant_session
from multiagent_os.llm.context import LlmCallContext
from multiagent_os.llm.router import get_chat_model

pytestmark = pytest.mark.integration


@pytest.mark.asyncio
async def test_quota_exceeded_blocks_platform_call(
    admin_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    from multiagent_os.core.config import get_settings

    get_settings.cache_clear()

    workspace_id = uuid.uuid4()

    async def _seed() -> None:
        async with AsyncSession(admin_engine) as session, session.begin():
            session.add(
                Workspace(
                    id=workspace_id,
                    name="quota-test",
                    slug=f"quota-{uuid.uuid4().hex[:8]}",
                    managed_credits_enabled=True,
                    managed_credits_balance_usd=Decimal("0"),
                    managed_credits_reserved_usd=Decimal("0"),
                )
            )

    await _seed()

    async with tenant_session(workspace_id) as session:
        ctx = LlmCallContext(
            workspace_id=workspace_id,
            session=session,
            user_id=uuid.uuid4(),
            node="test",
        )
        with pytest.raises(HTTPException) as exc:
            await get_chat_model(ctx, task="extract")
        assert exc.value.status_code == 402


@pytest.mark.asyncio
async def test_mock_chat_records_usage(
    admin_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    from multiagent_os.core.config import get_settings

    get_settings.cache_clear()

    workspace_id = uuid.uuid4()

    async def _seed() -> None:
        async with AsyncSession(admin_engine) as session, session.begin():
            session.add(
                Workspace(
                    id=workspace_id,
                    name="usage-test",
                    slug=f"usage-{uuid.uuid4().hex[:8]}",
                )
            )

    await _seed()

    async with tenant_session(workspace_id) as session:
        ctx = LlmCallContext(
            workspace_id=workspace_id,
            session=session,
            node="extract-node",
        )
        model = await get_chat_model(ctx, task="extract")
        await model.ainvoke([HumanMessage(content="extract job")])

        from sqlalchemy import func, select

        from multiagent_os.db.models import UsageEvent

        count = await session.scalar(
            select(func.count())
            .select_from(UsageEvent)
            .where(UsageEvent.workspace_id == workspace_id)
        )
        assert count == 1
