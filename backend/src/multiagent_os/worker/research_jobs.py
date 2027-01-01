"""LangGraph research runs from task_queue."""

from __future__ import annotations

import logging

from multiagent_os.agents.policy_errors import RunPolicyError
from multiagent_os.agents.run_service import (
    RESEARCH_RUN_TASK,
    acquire_run_lease,
    clear_stale_lease_if_expired,
    release_run_lease,
)
from multiagent_os.agents.runner import execute_research_run
from multiagent_os.db.session import plain_session, tenant_session
from multiagent_os.worker.task_queue import claim_next_task, complete_task, fail_task

logger = logging.getLogger(__name__)

WORKER_NAME = "research-worker"


async def process_one_research_job() -> bool:
    async with plain_session() as session:
        claimed = await claim_next_task(session, task_type=RESEARCH_RUN_TASK)
    if claimed is None or claimed.resource_id is None:
        return False

    run_id = claimed.resource_id
    success = False
    error = ""
    terminal_status = "failed"
    policy_error: str | None = None
    try:
        async with tenant_session(claimed.workspace_id) as session:
            await clear_stale_lease_if_expired(
                session,
                workspace_id=claimed.workspace_id,
                run_id=run_id,
            )
            await acquire_run_lease(
                session,
                workspace_id=claimed.workspace_id,
                run_id=run_id,
                worker_name=WORKER_NAME,
            )
            _final, terminal_status, policy_error = await execute_research_run(
                session,
                workspace_id=claimed.workspace_id,
                run_id=run_id,
                worker_name=WORKER_NAME,
            )
            await release_run_lease(
                session,
                workspace_id=claimed.workspace_id,
                run_id=run_id,
                worker_name=WORKER_NAME,
                status=terminal_status,
                error=policy_error,
            )
        success = terminal_status in ("completed", "waiting_approval")
        if not success:
            error = policy_error or terminal_status
    except RunPolicyError as exc:
        logger.warning("research run policy stop run_id=%s status=%s", run_id, exc.status)
        error = exc.message
        try:
            async with tenant_session(claimed.workspace_id) as session:
                await release_run_lease(
                    session,
                    workspace_id=claimed.workspace_id,
                    run_id=run_id,
                    worker_name=WORKER_NAME,
                    status=exc.status,
                    error=exc.message,
                )
        except OSError:
            logger.exception("failed to release lease run_id=%s", run_id)
    except Exception as exc:
        logger.exception("research run failed run_id=%s", run_id)
        error = str(exc)
        try:
            async with tenant_session(claimed.workspace_id) as session:
                await release_run_lease(
                    session,
                    workspace_id=claimed.workspace_id,
                    run_id=run_id,
                    worker_name=WORKER_NAME,
                    status="failed",
                    error=error,
                )
        except OSError:
            logger.exception("failed to release lease run_id=%s", run_id)

    async with plain_session() as session:
        if success:
            await complete_task(session, claimed.task_id)
        else:
            await fail_task(
                session,
                claimed.task_id,
                attempts=claimed.attempts,
                error=error or "research run failed",
            )
    return True
