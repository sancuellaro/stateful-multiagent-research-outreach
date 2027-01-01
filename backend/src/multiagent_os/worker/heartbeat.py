"""Persist worker liveness for readiness probes."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import create_engine, text

from multiagent_os.core.config import get_settings

_DEFAULT_WORKER = "default"


def touch_worker_heartbeat(*, worker_name: str = _DEFAULT_WORKER) -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url_sync, pool_pre_ping=True)
    now = datetime.now(UTC)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO worker_heartbeats (worker_name, last_seen_at)
                VALUES (:name, :seen_at)
                ON CONFLICT (worker_name)
                DO UPDATE SET last_seen_at = EXCLUDED.last_seen_at
                """
            ),
            {"name": worker_name, "seen_at": now},
        )
