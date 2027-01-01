"""Execute compiled LangGraph runs (worker-only, not HTTP)."""

from __future__ import annotations

import uuid
from typing import Any, Literal, cast

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.agents.approval.service import (
    clear_resume_payload_for_run,
    latest_resume_payload_for_run,
)
from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.flags import load_workspace_flags
from multiagent_os.agents.graph import build_research_graph
from multiagent_os.agents.policies import (
    KillSwitch,
    RunPolicyState,
    invoke_config,
    limits_from_settings,
    make_policy_state,
)
from multiagent_os.agents.policy_errors import RunPolicyError
from multiagent_os.agents.progress import sanitize_progress_payload
from multiagent_os.agents.run_service import (
    WAITING_APPROVAL_STATUS,
    append_run_event,
    get_run_for_workspace,
    heartbeat_run_lease,
    set_run_langfuse_trace_id,
    thread_id_for_run,
)
from multiagent_os.agents.state import ResearchRunState
from multiagent_os.agents.state_snapshot import sanitize_run_state
from multiagent_os.db.checkpoint import get_checkpointer
from multiagent_os.db.session import tenant_session
from multiagent_os.llm.run_budget import bind_run_budget
from multiagent_os.llm.usage import load_run_usage_totals
from multiagent_os.observability.client import flush_langfuse
from multiagent_os.observability.run_tracing import begin_run_trace_session
from multiagent_os.observability.trajectory import record_interrupt_trajectory

_ResearchGraph = CompiledStateGraph[
    ResearchRunState, ResearchRunContext, ResearchRunState, ResearchRunState
]
_GRAPH_CACHE: dict[int, _ResearchGraph] = {}


def _compiled_graph() -> _ResearchGraph:
    key = id(get_checkpointer())
    if key not in _GRAPH_CACHE:
        _GRAPH_CACHE.clear()
        _GRAPH_CACHE[key] = build_research_graph(checkpointer=get_checkpointer())
    return _GRAPH_CACHE[key]


def build_graph_for_tests(checkpointer: BaseCheckpointSaver[str] | None) -> _ResearchGraph:
    return build_research_graph(checkpointer=checkpointer)


async def checkpoint_graph_input(
    graph: _ResearchGraph,
    config: RunnableConfig,
    *,
    resume_payload: dict[str, Any] | None,
    initial: ResearchRunState,
) -> ResearchRunState | Command[Any] | None:
    """Continue a thread that already has a checkpoint instead of replaying input."""
    if resume_payload is not None:
        return Command(resume=resume_payload)
    snapshot = await graph.aget_state(config)
    if snapshot.next or snapshot.values:
        return None
    return initial


async def _policy_state_for_run(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_status: str,
) -> RunPolicyState:
    flags = await load_workspace_flags(session, workspace_id=workspace_id)
    kill = KillSwitch(aborted=run_status == "aborted", run_status=run_status)
    return make_policy_state(flags=flags, limits=limits_from_settings(), kill_switch=kill)


async def execute_research_run(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    worker_name: str,
) -> tuple[ResearchRunState, str, str | None]:
    """Returns (final_state, terminal_status, error_message)."""
    run = await get_run_for_workspace(session, workspace_id=workspace_id, run_id=run_id)
    policy = await _policy_state_for_run(session, workspace_id=workspace_id, run_status=run.status)
    calls, tokens, cost = await load_run_usage_totals(
        session,
        workspace_id=workspace_id,
        run_id=run_id,
    )
    policy.budgets.restore_usage(llm_calls=calls, tokens=tokens, usd=float(cost))

    async def _run_status_loader() -> str:
        current = await get_run_for_workspace(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
        )
        return current.status

    from multiagent_os.agents.role_fit.evidence_port import WorkspaceEvidenceSearchPort

    context = ResearchRunContext(
        workspace_id=workspace_id,
        user_id=run.user_id,
        run_id=run_id,
        policy_state=policy,
        run_status_loader=_run_status_loader,
        evidence_port=WorkspaceEvidenceSearchPort(workspace_id),
    )
    graph = _compiled_graph()
    trace_session = begin_run_trace_session(
        workspace_id=workspace_id,
        user_id=run.user_id,
        run_id=run_id,
        graph_name=run.graph_name,
    )
    config = invoke_config(
        thread_id=thread_id_for_run(run_id),
        callbacks=trace_session.callbacks if trace_session else None,
    )
    initial: ResearchRunState = {}
    if run.input_json:
        initial = cast(
            ResearchRunState,
            {k: v for k, v in run.input_json.items() if k in ResearchRunState.__annotations__},
        )

    await heartbeat_run_lease(
        session,
        workspace_id=workspace_id,
        run_id=run_id,
        worker_name=worker_name,
    )

    terminal_status = "completed"
    error: str | None = None

    # Approval enqueue marks the run pending before the worker resumes the checkpoint.
    resume_payload = await latest_resume_payload_for_run(
        session,
        workspace_id=workspace_id,
        run_id=run_id,
    )

    propagate_ctx = trace_session.propagate() if trace_session else None
    final: dict[str, Any] = dict(initial)
    try:
        policy.budgets.enforce()
        graph_input = await checkpoint_graph_input(
            graph,
            config,
            resume_payload=resume_payload,
            initial=initial,
        )
        stream_modes: list[Literal["values", "custom"]] = ["values", "custom"]
        stream_iter = graph.astream(
            graph_input,
            config,
            context=context,
            stream_mode=stream_modes,
        )

        async def _consume_stream() -> None:
            nonlocal final
            async for mode, chunk in stream_iter:
                if mode == "custom" and isinstance(chunk, dict):
                    # Commit progress on its own transaction so SSE can show it
                    # while the graph is still running.
                    async with tenant_session(workspace_id) as progress_session:
                        await append_run_event(
                            progress_session,
                            workspace_id=workspace_id,
                            run_id=run_id,
                            event_type="progress",
                            node=str(chunk.get("node")) if chunk.get("node") else None,
                            payload=sanitize_progress_payload(chunk),
                        )
                elif mode == "values" and isinstance(chunk, dict):
                    final = dict(chunk)

        with bind_run_budget(
            workspace_id=workspace_id,
            run_id=run_id,
            tracker=policy.budgets,
        ):
            if propagate_ctx is not None:
                with propagate_ctx:
                    await _consume_stream()
            else:
                await _consume_stream()
        if trace_session is not None:
            trace_id = trace_session.capture_trace_id()
            if trace_id:
                await set_run_langfuse_trace_id(
                    session,
                    workspace_id=workspace_id,
                    run_id=run_id,
                    trace_id=trace_id,
                )
        if final.get("__interrupt__"):
            record_interrupt_trajectory(
                agent="research_pipeline",
                node="human_approval",
                interrupt_type="waiting_approval",
            )
            terminal_status = WAITING_APPROVAL_STATUS
            final["run_status"] = WAITING_APPROVAL_STATUS
        else:
            final["run_status"] = final.get("run_status") or "completed"
            terminal_status = str(final["run_status"])
        if policy.model_answers:
            final["model_answers"] = dict(policy.model_answers)
        if resume_payload and not final.get("__interrupt__"):
            await clear_resume_payload_for_run(
                session,
                workspace_id=workspace_id,
                run_id=run_id,
            )
    except RunPolicyError as exc:
        snapshot = await graph.aget_state(config)
        partial = dict(snapshot.values) if snapshot and snapshot.values else dict(initial)
        partial["run_status"] = exc.status
        partial["run_failure_code"] = exc.code
        partial["run_failure_message"] = exc.message
        if policy.model_answers:
            partial["model_answers"] = dict(policy.model_answers)
        final = partial
        terminal_status = exc.status
        error = exc.message

    finally:
        flush_langfuse()

    await _record_node_events(session, workspace_id=workspace_id, run_id=run_id, final=final)
    return cast(ResearchRunState, final), terminal_status, error


async def _record_node_events(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    final: dict[str, Any],
) -> None:
    tokens = final.get("side_effect_tokens") or []
    for token in tokens:
        node = str(token).split(":", maxsplit=1)[0]
        await append_run_event(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
            event_type="node_complete",
            node=node,
            payload={"side_effect_token": token},
        )
    if final.get("__interrupt__"):
        await append_run_event(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
            event_type="waiting_approval",
            node="human_approval",
            payload={"run_status": WAITING_APPROVAL_STATUS},
        )
    terminal = str(final.get("run_status") or "")
    if terminal == "budget_exceeded":
        await append_run_event(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
            event_type="budget_exceeded",
            node=None,
            payload={
                "run_status": "budget_exceeded",
                "code": final.get("run_failure_code"),
                "message": final.get("run_failure_message"),
            },
        )
    if final.get("approval_complete") or terminal in {
        "completed",
        "failed",
        "aborted",
        "budget_exceeded",
        "paused",
    }:
        await append_run_event(
            session,
            workspace_id=workspace_id,
            run_id=run_id,
            event_type="run_complete",
            node="human_approval" if final.get("approval_complete") else None,
            payload={
                "research": bool(final.get("research_complete")),
                "fit": bool(final.get("fit_complete")),
                "outreach": bool(final.get("outreach_complete")),
                "approval": bool(final.get("approval_complete")),
                "export_unlocked": bool(final.get("export_unlocked")),
                "run_status": final.get("run_status"),
            },
        )


async def load_sanitized_run_state(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> dict[str, object]:
    await get_run_for_workspace(session, workspace_id=workspace_id, run_id=run_id)
    graph = _compiled_graph()
    config = invoke_config(thread_id=thread_id_for_run(run_id))
    snapshot = await graph.aget_state(config)
    raw = dict(snapshot.values) if snapshot and snapshot.values else {}
    return sanitize_run_state(raw)
