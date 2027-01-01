"""Tenant-gated access to agent runs (checkpoints use run id as thread_id)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.agents.graph import GRAPH_NAME
from multiagent_os.core.exceptions import ConflictError, CrossTenantAccessError, ForbiddenError
from multiagent_os.db.models import AgentRun, RunEvent, TaskQueue

WAITING_APPROVAL_STATUS = "waiting_approval"

RUN_EVENT_NOTIFY_CHANNEL = "run_events"

TERMINAL_RUN_STATUSES = frozenset(
    {
        "completed",
        "failed",
        "aborted",
        "budget_exceeded",
        "paused",
        WAITING_APPROVAL_STATUS,
    },
)

RESEARCH_RUN_TASK = "research_run"
_RUN_LEASE_SECONDS = 90


async def set_run_langfuse_trace_id(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    trace_id: str,
) -> None:
    run = await get_run_for_workspace(session, workspace_id=workspace_id, run_id=run_id)
    run.langfuse_trace_id = trace_id[:64]


async def get_run_for_workspace(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> AgentRun:
    row = await session.scalar(
        select(AgentRun).where(
            AgentRun.workspace_id == workspace_id,
            AgentRun.id == run_id,
        ),
    )
    if row is None:
        raise CrossTenantAccessError("Run not found")
    return row


def thread_id_for_run(run_id: uuid.UUID) -> str:
    return str(run_id)


async def create_research_run(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    input_payload: dict[str, Any] | None = None,
) -> AgentRun:
    run = AgentRun(
        workspace_id=workspace_id,
        graph_name=GRAPH_NAME,
        status="pending",
        user_id=user_id,
        input_json=input_payload,
    )
    session.add(run)
    await session.flush()
    key = f"research_run:{run.id}"
    session.add(
        TaskQueue(
            workspace_id=workspace_id,
            task_type=RESEARCH_RUN_TASK,
            resource_id=run.id,
            idempotency_key=key,
        ),
    )
    await append_run_event(
        session,
        workspace_id=workspace_id,
        run_id=run.id,
        event_type="run_created",
        node=None,
        payload={"graph_name": GRAPH_NAME},
    )
    return run


async def enqueue_run_resume(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    decision_idempotency_key: str,
) -> None:
    """Queue worker resume after an approval decision (same thread_id / run id)."""
    run = await get_run_for_workspace(session, workspace_id=workspace_id, run_id=run_id)
    run.status = "pending"
    key = f"research_run_resume:{run_id}:{decision_idempotency_key}"
    existing = await session.scalar(
        select(TaskQueue).where(
            TaskQueue.workspace_id == workspace_id,
            TaskQueue.idempotency_key == key,
        ),
    )
    if existing is not None:
        return
    session.add(
        TaskQueue(
            workspace_id=workspace_id,
            task_type=RESEARCH_RUN_TASK,
            resource_id=run_id,
            idempotency_key=key,
        ),
    )


async def append_run_event(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    event_type: str,
    node: str | None,
    payload: dict[str, Any] | None,
) -> RunEvent:
    next_seq = await session.scalar(
        select(func.coalesce(func.max(RunEvent.seq), 0) + 1).where(
            RunEvent.workspace_id == workspace_id,
            RunEvent.agent_run_id == run_id,
        ),
    )
    event = RunEvent(
        workspace_id=workspace_id,
        agent_run_id=run_id,
        seq=int(next_seq or 1),
        event_type=event_type,
        node=node,
        payload=payload,
    )
    session.add(event)
    await session.flush()
    await session.execute(
        text("SELECT pg_notify(:channel, :payload)"),
        {
            "channel": RUN_EVENT_NOTIFY_CHANNEL,
            "payload": json.dumps(
                {
                    "workspace_id": str(workspace_id),
                    "agent_run_id": str(run_id),
                    "seq": int(event.seq),
                },
            ),
        },
    )
    return event


async def abort_run_for_owner(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> AgentRun:
    run = await get_run_for_workspace(session, workspace_id=workspace_id, run_id=run_id)
    if run.user_id != actor_user_id:
        raise ForbiddenError("Only the run owner may abort this run")
    if run.status in TERMINAL_RUN_STATUSES:
        raise ConflictError("Run is already in a terminal state")
    run.status = "aborted"
    await append_run_event(
        session,
        workspace_id=workspace_id,
        run_id=run_id,
        event_type="run_aborted",
        node=None,
        payload={"by_user_id": str(actor_user_id)},
    )
    return run


async def acquire_run_lease(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    worker_name: str,
) -> AgentRun:
    run = await get_run_for_workspace(session, workspace_id=workspace_id, run_id=run_id)
    now = datetime.now(UTC)
    if (
        run.lease_holder
        and run.lease_holder != worker_name
        and run.lease_expires_at
        and run.lease_expires_at > now
    ):
        raise CrossTenantAccessError("Run lease held by another worker")
    run.lease_holder = worker_name
    run.lease_expires_at = now + timedelta(seconds=_RUN_LEASE_SECONDS)
    run.status = "running"
    return run


async def heartbeat_run_lease(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    worker_name: str,
) -> None:
    run = await get_run_for_workspace(session, workspace_id=workspace_id, run_id=run_id)
    if run.lease_holder != worker_name:
        return
    run.lease_expires_at = datetime.now(UTC) + timedelta(seconds=_RUN_LEASE_SECONDS)


async def release_run_lease(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    worker_name: str,
    status: str,
    error: str | None = None,
) -> None:
    run = await get_run_for_workspace(session, workspace_id=workspace_id, run_id=run_id)
    if run.lease_holder != worker_name:
        return
    run.status = status
    run.last_error = error[:512] if error else None
    run.lease_holder = None
    run.lease_expires_at = None


async def clear_stale_lease_if_expired(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
) -> None:
    """Allow a new worker to reclaim a run when the previous lease timed out."""
    run = await get_run_for_workspace(session, workspace_id=workspace_id, run_id=run_id)
    now = datetime.now(UTC)
    if run.status != "running":
        return
    if run.lease_expires_at and run.lease_expires_at < now:
        run.lease_holder = None
        run.lease_expires_at = None
        run.status = "pending"
