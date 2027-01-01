"""Process document import tasks from task_queue."""

from __future__ import annotations

import logging

from sqlalchemy import select

from multiagent_os.db.models import DocumentImport
from multiagent_os.db.session import plain_session, tenant_session
from multiagent_os.knowledge.import_service import process_document_import
from multiagent_os.worker.task_queue import claim_next_task, complete_task, fail_task

logger = logging.getLogger(__name__)
_IMPORT_TASK = "document_import"


async def process_one_import_job() -> bool:
    async with plain_session() as session:
        claimed = await claim_next_task(session, task_type=_IMPORT_TASK)
    if claimed is None or claimed.resource_id is None:
        return False

    success = False
    error = ""
    try:
        async with tenant_session(claimed.workspace_id) as session:
            await process_document_import(
                session,
                workspace_id=claimed.workspace_id,
                import_id=claimed.resource_id,
            )
            doc = await session.scalar(
                select(DocumentImport).where(
                    DocumentImport.workspace_id == claimed.workspace_id,
                    DocumentImport.id == claimed.resource_id,
                )
            )
            success = doc is not None and doc.status == "completed"
            if not success and doc and doc.error_message:
                error = doc.error_message
    except Exception as exc:
        logger.exception("import job failed import_id=%s", claimed.resource_id)
        error = str(exc)

    async with plain_session() as session:
        if success:
            await complete_task(session, claimed.task_id)
        else:
            await fail_task(
                session,
                claimed.task_id,
                attempts=claimed.attempts,
                error=error or "import failed",
            )
    return True
