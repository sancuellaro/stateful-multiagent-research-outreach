"""Agent policy: retries, budgets, flags, kill switch."""

from __future__ import annotations

import uuid

import pytest
from fastmcp.exceptions import AuthorizationError, ToolError

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.flags import GLOBAL_AGENT_FLAG, StaticFlags, agent_flag_key
from multiagent_os.agents.policies import (
    AGENT_TRANSIENT_RETRY,
    KillSwitch,
    RunBudgetLimits,
    RunBudgetTracker,
    RunPolicyState,
    guarded_node,
    is_transient_error,
    jittered_backoff,
    make_policy_state,
    record_model_answer,
    transient_retry_on,
)
from multiagent_os.agents.policy_errors import (
    BudgetExceededError,
    RunAbortedError,
    RunPausedError,
    RunValidationError,
)


def test_retry_classifies_transient_vs_auth_validation() -> None:
    assert is_transient_error(TimeoutError())
    assert is_transient_error(ConnectionError("reset"))
    assert transient_retry_on(ToolError("rate_limited: slow down"))
    assert not is_transient_error(AuthorizationError("unauthenticated: nope"))
    assert not is_transient_error(ToolError("validation: bad input"))
    assert not is_transient_error(ValueError("nope"))
    assert not is_transient_error(RunValidationError("x", "y"))


def test_budget_limits_raise_budget_exceeded() -> None:
    tracker = RunBudgetTracker(RunBudgetLimits(max_llm_calls=1, max_tool_calls=1))
    tracker.record_llm()
    with pytest.raises(BudgetExceededError):
        tracker.record_llm()
    tracker2 = RunBudgetTracker(RunBudgetLimits(max_tool_calls=0))
    with pytest.raises(BudgetExceededError):
        tracker2.record_tool()


def test_kill_switch_aborts() -> None:
    policy = make_policy_state(kill_switch=KillSwitch(aborted=True))
    with pytest.raises(RunAbortedError):
        policy.kill_switch.check()


@pytest.mark.asyncio
async def test_guarded_node_pauses_when_agent_flag_disabled() -> None:
    flags = StaticFlags({GLOBAL_AGENT_FLAG: True, agent_flag_key("outreach"): False})

    async def _ok(_state: dict[str, object], _runtime: object) -> dict:
        return {"ok": True}

    node = guarded_node("outreach", "draft", _ok)
    ctx = ResearchRunContext(
        workspace_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        policy_state=make_policy_state(flags=flags),
    )

    class _Runtime:
        context = ctx

    with pytest.raises(RunPausedError):
        await node({}, _Runtime())


def test_retry_policy_uses_custom_predicate() -> None:
    assert AGENT_TRANSIENT_RETRY.retry_on is transient_retry_on
    assert AGENT_TRANSIENT_RETRY.jitter is True
    assert jittered_backoff(0) <= 32.0


def test_record_model_answer_tracks_fallback() -> None:
    policy = RunPolicyState()
    record_model_answer(policy, "reason", "gpt-mock", used_fallback=True)
    assert policy.model_answers["reason:fallback"] == "gpt-mock"
