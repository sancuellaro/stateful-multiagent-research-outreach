"""Agent run control plane (enqueue only — graphs run in the worker)."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from multiagent_os.agents.graph import GRAPH_NAME
from multiagent_os.agents.run_control import resume_run_with_decision
from multiagent_os.agents.run_event_sse import stream_run_events_sse
from multiagent_os.agents.run_service import (
    abort_run_for_owner,
    create_research_run,
    get_run_for_workspace,
)
from multiagent_os.agents.runner import load_sanitized_run_state
from multiagent_os.api.rate_limit_deps import enforce_run_create_rate_limit
from multiagent_os.api.schemas.runs import (
    CreateRunRequest,
    ResumeRunRequest,
    ResumeRunResponse,
    RunResponse,
    RunStateResponse,
)
from multiagent_os.auth.dependencies import DbSession, TenantContext, verify_csrf
from multiagent_os.core.exceptions import CrossTenantAccessError
from multiagent_os.db.models import AgentRun

router = APIRouter(tags=["runs"])


def _run_response(row: AgentRun) -> RunResponse:
    return RunResponse(
        id=str(row.id),
        graph_name=row.graph_name,
        status=row.status,
        created_at=row.created_at,
        updated_at=row.updated_at,
        last_error=row.last_error,
    )


def _parse_last_event_id(request: Request) -> int | None:
    raw = request.headers.get("last-event-id") or request.headers.get("Last-Event-ID")
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


async def _require_workspace_run(
    run_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> uuid.UUID:
    """Resolve the run before an SSE generator starts so missing rows become HTTP 404."""
    rid = uuid.UUID(run_id)
    try:
        await get_run_for_workspace(session, workspace_id=ctx.workspace_id, run_id=rid)
    except CrossTenantAccessError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found") from exc
    return rid


@router.post(
    "/runs",
    dependencies=[Depends(verify_csrf), Depends(enforce_run_create_rate_limit)],
)
async def create_run(
    body: CreateRunRequest,
    ctx: TenantContext,
    session: DbSession,
) -> RunResponse:
    if body.graph_name != GRAPH_NAME:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported graph_name {body.graph_name!r}",
        )
    payload = dict(body.input or {})
    jd = str(payload.get("job_description_text") or "").strip()
    company = str(payload.get("company_name") or "").strip()
    if len(jd) < 20:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="job_description_text is required and must be at least 20 characters",
        )
    if not company:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="company_name is required",
        )
    row = await create_research_run(
        session,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        input_payload=payload,
    )
    return _run_response(row)


@router.get("/runs/{run_id}")
async def get_run(
    run_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> RunResponse:
    row = await get_run_for_workspace(
        session,
        workspace_id=ctx.workspace_id,
        run_id=uuid.UUID(run_id),
    )
    return _run_response(row)


@router.get("/runs/{run_id}/events", response_class=EventSourceResponse)
async def stream_run_events(
    request: Request,
    ctx: TenantContext,
    rid: Annotated[uuid.UUID, Depends(_require_workspace_run)],
) -> AsyncIterator[ServerSentEvent]:
    last_seq = _parse_last_event_id(request)
    async for event in stream_run_events_sse(
        workspace_id=ctx.workspace_id,
        run_id=rid,
        last_event_id=last_seq,
    ):
        yield event


@router.get("/runs/{run_id}/state")
async def get_run_state(
    run_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> RunStateResponse:
    rid = uuid.UUID(run_id)
    row = await get_run_for_workspace(session, workspace_id=ctx.workspace_id, run_id=rid)
    state = await load_sanitized_run_state(
        session,
        workspace_id=ctx.workspace_id,
        run_id=rid,
    )
    return RunStateResponse(run_id=str(rid), run_status=row.status, state=state)


@router.post("/runs/{run_id}/resume", dependencies=[Depends(verify_csrf)])
async def resume_run(
    run_id: str,
    body: ResumeRunRequest,
    ctx: TenantContext,
    session: DbSession,
) -> ResumeRunResponse:
    return await resume_run_with_decision(
        session,
        workspace_id=ctx.workspace_id,
        run_id=uuid.UUID(run_id),
        actor_user_id=ctx.user.id,
        body=body,
    )


@router.post("/runs/{run_id}/abort", dependencies=[Depends(verify_csrf)])
async def abort_run(
    run_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> RunResponse:
    row = await abort_run_for_owner(
        session,
        workspace_id=ctx.workspace_id,
        run_id=uuid.UUID(run_id),
        actor_user_id=ctx.user.id,
    )
    return _run_response(row)
