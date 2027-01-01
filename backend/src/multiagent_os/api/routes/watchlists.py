"""Watchlist CRUD, board sync, and discovery-agent runs."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status

from multiagent_os.api.schemas.watchlists import (
    DiscoveryRunRequest,
    DiscoveryRunResponse,
    DiscoveryStepResponse,
    WatchlistCreateRequest,
    WatchlistResponse,
    WatchlistSyncResponse,
)
from multiagent_os.auth.dependencies import DbSession, TenantContext, verify_csrf
from multiagent_os.db.models import JobSource as JobSourceRow
from multiagent_os.discovery.agent import run_discovery_agent
from multiagent_os.discovery.service import discover_jobs
from multiagent_os.discovery.watchlist_service import (
    create_watchlist,
    delete_watchlist,
    get_watchlist,
    list_watchlists,
)
from multiagent_os.opportunities.schemas import RankingPreferences
from multiagent_os.opportunities.scoring import rank_workspace_opportunities

router = APIRouter(tags=["watchlists"])


def _serialize(row: JobSourceRow) -> WatchlistResponse:
    return WatchlistResponse(
        id=str(row.id),
        name=row.name,
        provider=row.provider,
        board_token=row.board_token,
        keywords=list(row.keywords or []),
        remote_only=row.remote_only,
        region_filter=row.region_filter,
        lever_region=row.lever_region,
        enabled=row.enabled,
        last_refresh_at=row.last_refresh_at,
    )


@router.get("/watchlists")
async def list_watchlist_rows(ctx: TenantContext, session: DbSession) -> list[WatchlistResponse]:
    rows = await list_watchlists(session, workspace_id=ctx.workspace_id)
    return [_serialize(row) for row in rows]


@router.post("/watchlists", dependencies=[Depends(verify_csrf)])
async def create_watchlist_row(
    body: WatchlistCreateRequest,
    ctx: TenantContext,
    session: DbSession,
) -> WatchlistResponse:
    try:
        row = await create_watchlist(
            session,
            workspace_id=ctx.workspace_id,
            name=body.name,
            provider=body.provider,
            board_token=body.board_token,
            keywords=body.keywords,
            remote_only=body.remote_only,
            region_filter=body.region_filter,
            lever_region=body.lever_region,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return _serialize(row)


@router.delete("/watchlists/{watchlist_id}", dependencies=[Depends(verify_csrf)])
async def delete_watchlist_row(
    watchlist_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> dict[str, bool]:
    deleted = await delete_watchlist(
        session,
        workspace_id=ctx.workspace_id,
        watchlist_id=uuid.UUID(watchlist_id),
    )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found")
    return {"deleted": True}


@router.post("/watchlists/{watchlist_id}/sync", dependencies=[Depends(verify_csrf)])
async def sync_watchlist_row(
    watchlist_id: str,
    ctx: TenantContext,
    session: DbSession,
) -> WatchlistSyncResponse:
    row = await get_watchlist(
        session,
        workspace_id=ctx.workspace_id,
        watchlist_id=uuid.UUID(watchlist_id),
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found")
    try:
        stats = await discover_jobs(
            session,
            workspace_id=ctx.workspace_id,
            watchlist_id=row.id,
            schedule_only=False,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    ranked = await rank_workspace_opportunities(
        session,
        workspace_id=ctx.workspace_id,
        preferences=RankingPreferences(role_keywords=list(row.keywords or [])),
        user_id=ctx.user.id,
        run_role_fit=False,
    )
    return WatchlistSyncResponse(seen=stats["seen"], closed=stats["closed"], ranked=ranked)


@router.post("/discovery/run", dependencies=[Depends(verify_csrf)])
async def run_discovery(
    body: DiscoveryRunRequest,
    ctx: TenantContext,
    session: DbSession,
) -> DiscoveryRunResponse:
    result = await run_discovery_agent(
        session,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
        keywords=body.keywords,
        region=body.region,
        remote_only=body.remote_only,
        use_search=body.use_search,
    )
    return DiscoveryRunResponse(
        keywords=result.keywords,
        watchlists_synced=result.watchlists_synced,
        jobs_seen=result.jobs_seen,
        boards_added=result.boards_added,
        pages_fetched=result.pages_fetched,
        ranked=result.ranked,
        search_used=result.search_used,
        steps=[DiscoveryStepResponse(name=s.name, detail=s.detail) for s in result.steps],
        top_opportunities=result.top_opportunities,
    )
