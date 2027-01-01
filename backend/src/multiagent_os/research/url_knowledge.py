"""Add safe-fetched URL content to knowledge (external, not evidence)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.core.safe_fetch import safe_fetch_public_page
from multiagent_os.core.untrusted import html_to_clean_text, wrap
from multiagent_os.db.models import KnowledgeDoc
from multiagent_os.knowledge.docs_service import create_text_doc
from multiagent_os.knowledge.source_types import EXTERNAL_SOURCE_TYPE


async def add_url_to_knowledge(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    url: str,
    title: str | None = None,
) -> KnowledgeDoc:
    fetched = await safe_fetch_public_page(url)

    if fetched.content_type == "text/plain":
        plain = fetched.body.decode("utf-8", errors="replace")
    else:
        plain = html_to_clean_text(fetched.body)
    wrapped, _flags = wrap(plain, source=fetched.final_url)
    doc_title = title or f"External: {fetched.final_url[:200]}"
    return await create_text_doc(
        session,
        workspace_id=workspace_id,
        title=doc_title,
        body=wrapped,
        source_format="markdown",
        source_type=EXTERNAL_SOURCE_TYPE,
    )
