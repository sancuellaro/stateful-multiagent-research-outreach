"""Retries, budgets, timeouts, flags and kill switch for LangGraph agents."""

from __future__ import annotations

import asyncio
import inspect
import random
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, TypeVar

from fastmcp.exceptions import AuthorizationError, ToolError
from langchain_core.runnables import RunnableConfig
from langgraph.graph import StateGraph
from langgraph.types import RetryPolicy

from multiagent_os.agents.flags import GLOBAL_AGENT_FLAG, FlagReader, StaticFlags, agent_flag_key
from multiagent_os.agents.policy_errors import (
    BudgetExceededError,
    RunAbortedError,
    RunPausedError,
    RunValidationError,
)
from multiagent_os.core.config import Settings, get_settings
from multiagent_os.core.exceptions import CrossTenantAccessError

StateT = TypeVar("StateT")
ContextT = TypeVar("ContextT")

RUN_RECURSION_LIMIT = 64
DEFAULT_NODE_TIMEOUT_SEC = 120.0

FINAL_RUN_STATUSES = frozenset(
    {
        "completed",
        "waiting_approval",
        "failed",
        "aborted",
        "budget_exceeded",
        "paused",
    },
)


def is_transient_error(exc: BaseException) -> bool:
    """True for 429, 5xx, timeouts and connection blips — not auth/validation."""
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
        return True
    if isinstance(exc, (ConnectionError, OSError)):
        return isinstance(exc, ConnectionError) or getattr(exc, "errno", None) in {
            110,
            111,
            104,
        }
    try:
        import httpx

        if isinstance(exc, httpx.HTTPStatusError):
            code = exc.response.status_code
            return code == 429 or 500 <= code < 600
    except ImportError:
        pass
    try:
        import requests

        if isinstance(exc, requests.HTTPError) and exc.response is not None:
            code = exc.response.status_code
            return code == 429 or 500 <= code < 600
    except ImportError:
        pass
    if isinstance(exc, AuthorizationError):
        return False
    if isinstance(exc, ToolError):
        text = str(exc).lower()
        if text.startswith("unauthenticated") or text.startswith("tool_not_allowed"):
            return False
        if text.startswith("validation"):
            return False
        return text.startswith("rate_limited") or text.startswith("internal")
    if isinstance(exc, (ValueError, TypeError, CrossTenantAccessError, RunValidationError)):
        return False
    return False


def transient_retry_on(exc: Exception) -> bool:
    return is_transient_error(exc)


AGENT_TRANSIENT_RETRY = RetryPolicy(
    initial_interval=0.5,
    backoff_factor=2.0,
    max_interval=32.0,
    max_attempts=4,
    jitter=True,
    retry_on=transient_retry_on,
)


@dataclass
class RunBudgetLimits:
    max_llm_calls: int = 48
    max_tool_calls: int = 64
    max_tokens: int = 250_000
    max_usd: float = 8.0
    max_wall_seconds: float = 900.0


@dataclass
class RunBudgetTracker:
    limits: RunBudgetLimits
    llm_calls: int = 0
    tool_calls: int = 0
    tokens: int = 0
    usd: float = 0.0
    started_monotonic: float = field(default_factory=time.monotonic)

    def record_llm(self, *, tokens: int = 0, usd: float = 0.0) -> None:
        self.llm_calls += 1
        self.tokens += max(tokens, 0)
        self.usd += max(usd, 0.0)
        self._enforce()

    def restore_usage(self, *, llm_calls: int, tokens: int, usd: float) -> None:
        """Load totals already stored for this run. Does not count them again."""
        self.llm_calls = max(llm_calls, 0)
        self.tokens = max(tokens, 0)
        self.usd = max(usd, 0.0)

    def enforce(self) -> None:
        self._enforce()

    def record_tool(self) -> None:
        self.tool_calls += 1
        self._enforce()

    def _enforce(self) -> None:
        lim = self.limits
        if self.llm_calls > lim.max_llm_calls:
            raise BudgetExceededError(
                "llm_calls",
                f"LLM call budget exceeded ({self.llm_calls}>{lim.max_llm_calls})",
            )
        if self.tool_calls > lim.max_tool_calls:
            raise BudgetExceededError(
                "tool_calls",
                f"Tool call budget exceeded ({self.tool_calls}>{lim.max_tool_calls})",
            )
        if self.tokens > lim.max_tokens:
            raise BudgetExceededError(
                "tokens",
                f"Token budget exceeded ({self.tokens}>{lim.max_tokens})",
            )
        if self.usd > lim.max_usd + 1e-9:
            raise BudgetExceededError("usd", f"USD budget exceeded ({self.usd}>{lim.max_usd})")
        elapsed = time.monotonic() - self.started_monotonic
        if elapsed > lim.max_wall_seconds:
            raise BudgetExceededError(
                "wall_time",
                f"Wall-time budget exceeded ({elapsed:.0f}s>{lim.max_wall_seconds}s)",
            )


@dataclass
class KillSwitch:
    aborted: bool = False
    run_status: str | None = None

    def check(self) -> None:
        if self.aborted or self.run_status == "aborted":
            raise RunAbortedError("kill_switch", "Run aborted by operator")


@dataclass
class RunPolicyState:
    flags: FlagReader = field(default_factory=StaticFlags)
    budgets: RunBudgetTracker = field(default_factory=lambda: RunBudgetTracker(RunBudgetLimits()))
    kill_switch: KillSwitch = field(default_factory=KillSwitch)
    model_answers: dict[str, str] = field(default_factory=dict)


def limits_from_settings(settings: Settings | None = None) -> RunBudgetLimits:
    cfg = settings or get_settings()
    return RunBudgetLimits(
        max_llm_calls=cfg.agent_max_llm_calls,
        max_tool_calls=cfg.agent_max_tool_calls,
        max_tokens=cfg.agent_max_tokens,
        max_usd=cfg.agent_max_usd,
        max_wall_seconds=float(cfg.agent_max_wall_seconds),
    )


def make_policy_state(
    *,
    flags: FlagReader | None = None,
    limits: RunBudgetLimits | None = None,
    kill_switch: KillSwitch | None = None,
) -> RunPolicyState:
    lim = limits or limits_from_settings()
    return RunPolicyState(
        flags=flags or StaticFlags(),
        budgets=RunBudgetTracker(lim),
        kill_switch=kill_switch or KillSwitch(),
    )


def idempotency_key(*parts: object) -> str:
    return ":".join(str(p) for p in parts)


def merge_idempotent(
    state: Mapping[str, Any],
    *,
    key: str,
    patch: Mapping[str, Any],
) -> dict[str, Any]:
    seen = set(state.get("idempotency_keys") or [])
    if key in seen:
        return {}
    out = dict(patch)
    out["idempotency_keys"] = [key]
    return out


def _check_agent_flags(flags: FlagReader, agent_name: str) -> None:
    if not flags.is_enabled(GLOBAL_AGENT_FLAG):
        raise RunPausedError("agents.global_disabled", "agents.global is disabled")
    agent_key = agent_flag_key(agent_name)
    if not flags.is_enabled(agent_key):
        raise RunPausedError(f"{agent_key}_disabled", f"{agent_key} is disabled")


def record_tool_call(
    runtime: Any,
    *,
    tool: str | None = None,
    arguments: dict[str, Any] | None = None,
    status: str = "ok",
    attempt: int = 1,
    agent: str | None = None,
    node: str | None = None,
) -> None:
    ctx = runtime.context
    policy: RunPolicyState | None = getattr(ctx, "policy_state", None)
    if policy is not None:
        policy.budgets.record_tool()
    if tool:
        from multiagent_os.observability.trajectory import record_tool_trajectory

        record_tool_trajectory(
            agent=agent or "unknown",
            node=node or "unknown",
            tool=tool,
            arguments=arguments,
            status=status,
            attempt=attempt,
        )


def _call_node(
    fn: Callable[..., Awaitable[dict[str, Any]] | dict[str, Any]],
    state: Any,
    runtime: Any,
    config: RunnableConfig | None,
) -> Awaitable[dict[str, Any]] | dict[str, Any]:
    if "config" in inspect.signature(fn).parameters:
        return fn(state, runtime, config)
    return fn(state, runtime)


def guarded_node(
    agent_name: str,
    node_name: str,
    fn: Callable[..., Awaitable[dict[str, Any]] | dict[str, Any]],
) -> Callable[..., Awaitable[dict[str, Any]]]:
    """Wrap a LangGraph node with flags, kill switch and budgets."""

    async def _wrapped(
        state: Any,
        runtime: Any,
        config: RunnableConfig | None = None,
    ) -> dict[str, Any]:
        ctx = runtime.context
        policy: RunPolicyState | None = getattr(ctx, "policy_state", None)
        if policy is not None:
            loader = getattr(ctx, "run_status_loader", None)
            if loader is not None and callable(loader):
                status = await loader() if inspect.iscoroutinefunction(loader) else loader()
                if isinstance(status, str):
                    policy.kill_switch.run_status = status
                    policy.kill_switch.aborted = status == "aborted"
            policy.kill_switch.check()
            _check_agent_flags(policy.flags, agent_name)
            policy.budgets._enforce()
        from multiagent_os.observability.trajectory import node_execution_observation

        with node_execution_observation(agent_name, node_name):
            result = _call_node(fn, state, runtime, config)
            if inspect.isawaitable(result):
                result = await result
        return dict(result)

    _wrapped.__name__ = getattr(fn, "__name__", node_name)
    # LangGraph matches the config parameter by the live type, not a postponed string.
    _wrapped.__annotations__["config"] = RunnableConfig | None
    return _wrapped


def add_policy_node(
    builder: StateGraph[Any, Any, Any, Any],
    *,
    agent_name: str,
    node_name: str,
    fn: Callable[..., Awaitable[Any]],
    timeout: float | None = None,
) -> None:
    builder.add_node(
        node_name,
        guarded_node(agent_name, node_name, fn),
        retry_policy=AGENT_TRANSIENT_RETRY,
        timeout=timeout or DEFAULT_NODE_TIMEOUT_SEC,
    )


def invoke_config(
    *,
    thread_id: str,
    recursion_limit: int | None = None,
    callbacks: list[Any] | None = None,
) -> RunnableConfig:
    cfg: RunnableConfig = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": recursion_limit or RUN_RECURSION_LIMIT,
    }
    if callbacks:
        cfg["callbacks"] = callbacks
    return cfg


def record_model_answer(
    policy: RunPolicyState,
    task: str,
    model_id: str,
    *,
    used_fallback: bool = False,
) -> None:
    label = f"{task}:fallback" if used_fallback else task
    policy.model_answers[label] = model_id


def jittered_backoff(attempt: int, *, base: float = 0.5, cap: float = 32.0) -> float:
    """Expose backoff timing for tests (matches RetryPolicy shape)."""
    interval = min(cap, base * (2**attempt))
    return interval * (0.5 + random.random() / 2.0)
