"""Background worker entrypoint (idle until jobs are implemented)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import signal
from typing import Any

from multiagent_os.core.config import get_settings
from multiagent_os.observability.client import shutdown_langfuse
from multiagent_os.worker.heartbeat import touch_worker_heartbeat

logger = logging.getLogger(__name__)
_SHUTDOWN = asyncio.Event()


def _request_shutdown() -> None:
    _SHUTDOWN.set()


async def _open_checkpointer() -> Any:
    import os

    if os.environ.get("LANGGRAPH_CHECKPOINTER", "postgres").lower() == "memory":
        return None
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

    from multiagent_os.core.config import get_settings
    from multiagent_os.db.checkpoint import set_checkpointer, sqlalchemy_to_psycopg_dsn

    settings = get_settings()
    dsn = sqlalchemy_to_psycopg_dsn(settings.database_url_sync)
    cm = AsyncPostgresSaver.from_conn_string(dsn)
    saver = await cm.__aenter__()
    set_checkpointer(saver)
    return cm


async def _idle_loop() -> None:
    get_settings()
    logger.info("worker started")
    touch_worker_heartbeat()
    checkpointer_cm = await _open_checkpointer()
    from multiagent_os.worker.discovery_jobs import process_one_discovery_job
    from multiagent_os.worker.import_jobs import process_one_import_job
    from multiagent_os.worker.knowledge_jobs import process_one_knowledge_job
    from multiagent_os.worker.research_jobs import process_one_research_job

    while not _SHUTDOWN.is_set():
        try:
            processed = await process_one_research_job()
            if not processed:
                processed = await process_one_import_job()
            if not processed:
                processed = await process_one_knowledge_job()
            if not processed:
                processed = await process_one_discovery_job()
        except Exception:
            logger.exception("worker job loop error")
            processed = False
        if processed:
            touch_worker_heartbeat()
            continue
        try:
            await asyncio.wait_for(_SHUTDOWN.wait(), timeout=1.0)
        except TimeoutError:
            touch_worker_heartbeat()
            logger.debug("worker heartbeat")
    if checkpointer_cm is not None:
        await checkpointer_cm.__aexit__(None, None, None)
    shutdown_langfuse()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, _request_shutdown)
    try:
        loop.run_until_complete(_idle_loop())
    finally:
        shutdown_langfuse()
        loop.close()


if __name__ == "__main__":
    main()
