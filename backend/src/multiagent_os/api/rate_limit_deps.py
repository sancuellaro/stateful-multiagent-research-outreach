"""FastAPI dependency that enforces the workspace run-creation rate limit."""

from __future__ import annotations

from multiagent_os.auth.dependencies import DbSession, TenantContext
from multiagent_os.core.config import get_settings
from multiagent_os.core.exceptions import RateLimitedError
from multiagent_os.core.rate_limit import RUN_CREATE_BUCKET, consume_workspace_rate_limit


async def enforce_run_create_rate_limit(ctx: TenantContext, session: DbSession) -> None:
    settings = get_settings()
    decision = await consume_workspace_rate_limit(
        session,
        workspace_id=ctx.workspace_id,
        bucket_key=RUN_CREATE_BUCKET,
        limit=settings.run_create_rate_limit,
        window_seconds=settings.run_create_rate_window_seconds,
    )
    if decision.allowed:
        return
    raise RateLimitedError(
        (
            "This workspace has reached its limit for starting research runs. "
            f"Wait {decision.retry_after_seconds} seconds and try again."
        ),
        retry_after=decision.retry_after_seconds,
        details={
            "limit": decision.limit,
            "window_seconds": decision.window_seconds,
            "retry_after_seconds": decision.retry_after_seconds,
        },
    )
