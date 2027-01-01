"""Server-Sent Events stream of run_events with LISTEN/NOTIFY and polling fallback."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
from fastapi.sse import ServerSentEvent
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.agents.run_service import (
    RUN_EVENT_NOTIFY_CHANNEL,
    TERMINAL_RUN_STATUSES,
    get_run_for_workspace,
)
from multiagent_os.core.config import get_settings
from multiagent_os.db.models import RunEvent
from multiagent_os.db.session import tenant_session

_POLL_FALLBACK_SECONDS = 2.0


def _asyncpg_dsn() -> str:
    url = get_settings().database_url
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


def _event_payload(row: RunEvent) -> dict[str, Any]:
    return {
        "seq": row.seq,
        "event_type": row.event_type,
        "node": row.node,
        "payload": row.payload,
        "created_at": row.created_at.isoformat(),
    }


async def _fetch_events_after(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    after_seq: int,
) -> list[RunEvent]:
    rows = (
        await session.scalars(
            select(RunEvent)
            .where(
                RunEvent.workspace_id == workspace_id,
                RunEvent.agent_run_id == run_id,
                RunEvent.seq > after_seq,
            )
            .order_by(RunEvent.seq),
        )
    ).all()
    return list(rows)


class _RunEventNotifyQueue:
    def __init__(self, *, workspace_id: uuid.UUID, run_id: uuid.UUID) -> None:
        self._workspace_id = workspace_id
        self._run_id = run_id
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._conn: asyncpg.Connection | None = None

    def _on_notify(self, _conn: asyncpg.Connection, _pid: int, _channel: str, payload: str) -> None:
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            return
        if data.get("workspace_id") != str(self._workspace_id):
            return
        if data.get("agent_run_id") != str(self._run_id):
            return
        self._queue.put_nowait(data)

    async def start(self) -> bool:
        try:
            self._conn = await asyncpg.connect(_asyncpg_dsn())
            await self._conn.add_listener(RUN_EVENT_NOTIFY_CHANNEL, self._on_notify)
        except (OSError, asyncpg.PostgresError):
            self._conn = None
            return False
        return True

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.remove_listener(RUN_EVENT_NOTIFY_CHANNEL, self._on_notify)
            await self._conn.close()
            self._conn = None

    async def wait(self, timeout: float) -> bool:
        try:
            await asyncio.wait_for(self._queue.get(), timeout=timeout)
            return True
        except TimeoutError:
            return False


async def stream_run_events_sse(
    *,
    workspace_id: uuid.UUID,
    run_id: uuid.UUID,
    last_event_id: int | None,
) -> AsyncIterator[ServerSentEvent]:
    """Yield SSE events; closes after the run reaches a terminal status."""
    after_seq = last_event_id or 0
    listener = _RunEventNotifyQueue(workspace_id=workspace_id, run_id=run_id)
    listen_ok = await listener.start()
    try:
        while True:
            async with tenant_session(workspace_id) as session:
                run = await get_run_for_workspace(
                    session,
                    workspace_id=workspace_id,
                    run_id=run_id,
                )
                rows = await _fetch_events_after(
                    session,
                    workspace_id=workspace_id,
                    run_id=run_id,
                    after_seq=after_seq,
                )
                run_status = run.status

            for row in rows:
                after_seq = row.seq
                yield ServerSentEvent(
                    id=str(row.seq),
                    event=row.event_type,
                    data=_event_payload(row),
                )

            if run_status in TERMINAL_RUN_STATUSES:
                yield ServerSentEvent(
                    id=str(after_seq),
                    event="run_terminal",
                    data={"status": run_status},
                )
                return

            wait_for = _POLL_FALLBACK_SECONDS
            woke = await listener.wait(wait_for)
            if not woke:
                yield ServerSentEvent(comment="heartbeat")
            _ = listen_ok
    finally:
        await listener.close()
