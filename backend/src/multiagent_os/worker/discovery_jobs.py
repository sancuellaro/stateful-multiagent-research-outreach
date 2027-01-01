"""Refresh job watchlists from public board APIs."""

from __future__ import annotations

import logging

from multiagent_os.db.session import plain_session, tenant_session
from multiagent_os.discovery.sync import refresh_watchlist
from multiagent_os.discovery.watchlist import JOB_WATCHLIST_REFRESH_TASK
from multiagent_os.worker.task_queue import claim_next_task, complete_task, fail_task

logger = logging.getLogger(__name__)


async def process_one_discovery_job() -> bool:
    async with plain_session() as session:
        claimed = await claim_next_task(session, task_type=JOB_WATCHLIST_REFRESH_TASK)
    if claimed is None or claimed.resource_id is None:
        return False

    try:
        async with tenant_session(claimed.workspace_id) as session:
            await refresh_watchlist(
                session,
                workspace_id=claimed.workspace_id,
                watchlist_id=claimed.resource_id,
            )
    except Exception as exc:
        logger.exception("job watchlist refresh failed source_id=%s", claimed.resource_id)
        async with plain_session() as session:
            await fail_task(
                session,
                claimed.task_id,
                attempts=claimed.attempts,
                error=str(exc),
            )
        return True

    async with plain_session() as session:
        await complete_task(session, claimed.task_id)
    return True
