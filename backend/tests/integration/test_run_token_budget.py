"""Run token budget: accumulate, stop cleanly, and do not double-count on resume."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from langchain_core.messages import HumanMessage
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from tests.factories import create_workspace_user

from multiagent_os.agents.policies import RunBudgetLimits, RunBudgetTracker
from multiagent_os.agents.policy_errors import BudgetExceededError
from multiagent_os.agents.runner import execute_research_run
from multiagent_os.db.checkpoint import reset_checkpointer_for_tests
from multiagent_os.db.models import AgentRun, RunEvent, UsageEvent
from multiagent_os.db.session import tenant_session
from multiagent_os.llm.context import LlmCallContext
from multiagent_os.llm.router import get_chat_model
from multiagent_os.llm.run_budget import bind_run_budget
from multiagent_os.llm.usage import load_run_usage_totals

pytestmark = pytest.mark.integration


class _ExtractShape(BaseModel):
    candidates: list[object]


async def _seed_run(admin_engine: AsyncEngine) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    tenant = await create_workspace_user(admin_engine, label="budget")
    run_id = uuid.uuid4()
    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(
            AgentRun(
                id=run_id,
                workspace_id=tenant.workspace_id,
                graph_name="research_pipeline",
                status="running",
                user_id=tenant.user_id,
                input_json={
                    "job_description_text": (
                        "Northwind Example is hiring a backend engineer for APIs and pipelines."
                    ),
                    "company_name": "Northwind Example",
                },
            )
        )
    return tenant.workspace_id, tenant.user_id, run_id


@pytest.mark.asyncio
async def test_structured_calls_accumulate_tokens_for_run_and_workspace(
    admin_engine: AsyncEngine,
) -> None:
    workspace_id, user_id, run_id = await _seed_run(admin_engine)
    tracker = RunBudgetTracker(RunBudgetLimits(max_tokens=250_000, max_llm_calls=48))
    async with tenant_session(workspace_id) as session:
        ctx = LlmCallContext(
            workspace_id=workspace_id,
            session=session,
            user_id=user_id,
            run_id=run_id,
            node="extract",
        )
        model = await get_chat_model(ctx, "extract")
        structured = model.with_structured_output(_ExtractShape)
        with bind_run_budget(workspace_id=workspace_id, run_id=run_id, tracker=tracker):
            await structured.ainvoke([HumanMessage(content="please extract fields")])
            first_tokens = tracker.tokens
            await structured.ainvoke([HumanMessage(content="please extract fields again")])
        calls, tokens, _cost = await load_run_usage_totals(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
        )
        rows = await session.scalar(
            select(func.count())
            .select_from(UsageEvent)
            .where(
                UsageEvent.workspace_id == workspace_id,
                UsageEvent.run_id == run_id,
            )
        )
    assert first_tokens > 0
    assert tracker.llm_calls == 2
    assert tracker.tokens > first_tokens
    assert calls == 2
    assert tokens == tracker.tokens
    assert rows == 2


@pytest.mark.asyncio
async def test_token_budget_exceeded_stops_after_usage_is_stored(
    admin_engine: AsyncEngine,
) -> None:
    workspace_id, user_id, run_id = await _seed_run(admin_engine)
    tracker = RunBudgetTracker(RunBudgetLimits(max_tokens=1, max_llm_calls=48))
    async with tenant_session(workspace_id) as session:
        ctx = LlmCallContext(
            workspace_id=workspace_id,
            session=session,
            user_id=user_id,
            run_id=run_id,
            node="extract",
        )
        model = await get_chat_model(ctx, "extract")
        with (
            bind_run_budget(workspace_id=workspace_id, run_id=run_id, tracker=tracker),
            pytest.raises(BudgetExceededError),
        ):
            await model.ainvoke([HumanMessage(content="please extract fields")])
        calls, tokens, _cost = await load_run_usage_totals(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
        )
    assert calls == 1
    assert tokens > 1


@pytest.mark.asyncio
async def test_resume_restores_usage_without_double_counting(
    admin_engine: AsyncEngine,
) -> None:
    workspace_id, user_id, run_id = await _seed_run(admin_engine)
    tracker = RunBudgetTracker(RunBudgetLimits())
    async with tenant_session(workspace_id) as session:
        ctx = LlmCallContext(
            workspace_id=workspace_id,
            session=session,
            user_id=user_id,
            run_id=run_id,
            node="extract",
        )
        model = await get_chat_model(ctx, "extract")
        with bind_run_budget(workspace_id=workspace_id, run_id=run_id, tracker=tracker):
            await model.ainvoke([HumanMessage(content="please extract fields")])
        calls, tokens, cost = await load_run_usage_totals(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
        )

    resumed = RunBudgetTracker(RunBudgetLimits())
    resumed.restore_usage(llm_calls=calls, tokens=tokens, usd=float(cost))
    resumed.restore_usage(llm_calls=calls, tokens=tokens, usd=float(cost))
    assert resumed.llm_calls == 1
    assert resumed.tokens == tokens
    assert calls == 1

    async with tenant_session(workspace_id) as session:
        again_calls, again_tokens, _again_cost = await load_run_usage_totals(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
        )
    assert again_calls == 1
    assert again_tokens == tokens


@pytest.mark.asyncio
async def test_run_stops_with_budget_event_when_prior_usage_exceeds_limit(
    admin_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AGENT_MAX_TOKENS", "5")
    from multiagent_os.core.config import get_settings

    get_settings.cache_clear()
    reset_checkpointer_for_tests()
    workspace_id, user_id, run_id = await _seed_run(admin_engine)
    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(
            UsageEvent(
                workspace_id=workspace_id,
                user_id=user_id,
                run_id=run_id,
                node="extract",
                model="mock-extract-v1",
                input_tokens=4,
                output_tokens=4,
                latency_ms=1,
                cost_usd=Decimal("0"),
                key_source="mock",
            )
        )

    async with tenant_session(workspace_id) as session:
        _final, status, error = await execute_research_run(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
            worker_name="budget-test",
        )
        events = (
            await session.scalars(
                select(RunEvent.event_type).where(
                    RunEvent.workspace_id == workspace_id,
                    RunEvent.agent_run_id == run_id,
                )
            )
        ).all()
        calls, tokens, _cost = await load_run_usage_totals(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
        )

    get_settings.cache_clear()
    assert status == "budget_exceeded"
    assert error
    assert "budget_exceeded" in events
    assert calls == 1
    assert tokens == 8
