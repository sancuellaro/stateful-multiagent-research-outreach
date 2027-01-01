"""Study brief generation (task=write) with citation validation and persistence."""

from __future__ import annotations

import json
import uuid

from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.db.models import KnowledgeDoc
from multiagent_os.knowledge.citations import (
    InvalidChunkCitationError,
    validate_study_brief_citations,
)
from multiagent_os.knowledge.gap_analyzer import analyze_knowledge_gaps
from multiagent_os.knowledge.search import SearchContext, SearchFilters, hybrid_search
from multiagent_os.knowledge.source_types import STUDY_BRIEF_SOURCE_TYPE
from multiagent_os.knowledge.study_brief_schemas import GapItemResult, StudyBriefContent
from multiagent_os.llm.context import LlmCallContext
from multiagent_os.llm.router import get_chat_model

_STUDY_BRIEF_SYSTEM = """You help a candidate study for an opportunity.
Rules:
- Never claim the user's experience or credentials unless backed by cited material.
- Paragraphs with source=my_knowledge MUST include valid chunk_ids from the CONTEXT block only.
- Paragraphs with source=model_general are general knowledge; leave chunk_ids empty.
- from_your_material MUST use only source=my_knowledge.
- Interview questions and open questions may mix sources; label each paragraph accurately.
- Do not invent chunk_ids.
"""


def _context_block(
    gaps: list[GapItemResult],
    snippets: dict[uuid.UUID, str],
) -> str:
    lines = ["GAP SUMMARY:"]
    for item in gaps:
        lines.append(
            f"- {item.topic}: {item.status} chunks={','.join(str(c) for c in item.chunk_ids)}"
        )
    lines.append("\nCONTEXT SNIPPETS (cite these chunk ids for my_knowledge):")
    for chunk_id, snippet in snippets.items():
        lines.append(f"[chunk_id={chunk_id}]\n{snippet}\n")
    return "\n".join(lines)


async def _gather_snippets(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    gaps: list[GapItemResult],
) -> dict[uuid.UUID, str]:
    ctx = SearchContext(session=session, workspace_id=workspace_id)
    snippets: dict[uuid.UUID, str] = {}
    for item in gaps:
        if not item.chunk_ids:
            hits = await hybrid_search(ctx, item.topic, 3, SearchFilters())
            for hit in hits:
                snippets.setdefault(hit.chunk_id, hit.snippet)
        for chunk_id in item.chunk_ids:
            if chunk_id in snippets:
                continue
            hits = await hybrid_search(ctx, item.topic, 5, SearchFilters())
            for hit in hits:
                if hit.chunk_id == chunk_id:
                    snippets[chunk_id] = hit.snippet
                    break
    return snippets


async def generate_study_brief_draft(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    opportunity_title: str,
    topics: list[str],
    user_id: uuid.UUID | None = None,
) -> tuple[StudyBriefContent, list[GapItemResult]]:
    gaps = await analyze_knowledge_gaps(
        session,
        workspace_id=workspace_id,
        topics=topics,
        user_id=user_id,
    )
    snippets = await _gather_snippets(session, workspace_id=workspace_id, gaps=gaps)
    context = _context_block(gaps, snippets)

    llm_ctx = LlmCallContext(
        session=session,
        workspace_id=workspace_id,
        user_id=user_id,
        task="write",
    )
    model = await get_chat_model(llm_ctx, "write")
    structured = model.with_structured_output(StudyBriefContent)
    messages = [
        SystemMessage(content=_STUDY_BRIEF_SYSTEM),
        HumanMessage(
            content=(
                f"Opportunity: {opportunity_title}\n"
                f"Required topics: {', '.join(topics)}\n\n"
                f"write task: produce a StudyBriefContent JSON object.\n\n{context}"
            ),
        ),
    ]
    result = await structured.ainvoke(messages)
    if not isinstance(result, StudyBriefContent):
        content = StudyBriefContent.model_validate(result)
    else:
        content = result
    if content.opportunity_title.strip() != opportunity_title.strip():
        content = content.model_copy(update={"opportunity_title": opportunity_title})
    return content, gaps


async def save_study_brief(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    content: StudyBriefContent,
) -> KnowledgeDoc:
    await validate_study_brief_citations(session, workspace_id=workspace_id, content=content)
    body = json.dumps(content.model_dump(mode="json"), ensure_ascii=False, indent=2)
    row = KnowledgeDoc(
        workspace_id=workspace_id,
        title=f"Study brief: {content.opportunity_title}",
        body_text=body,
        source_type=STUDY_BRIEF_SOURCE_TYPE,
        source_format="json",
        ingestion_status="skipped",
    )
    session.add(row)
    await session.flush()
    return row


async def create_study_brief(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    opportunity_title: str,
    topics: list[str],
    user_id: uuid.UUID | None = None,
) -> tuple[KnowledgeDoc, StudyBriefContent, list[GapItemResult]]:
    draft, gaps = await generate_study_brief_draft(
        session,
        workspace_id=workspace_id,
        opportunity_title=opportunity_title,
        topics=topics,
        user_id=user_id,
    )
    try:
        doc = await save_study_brief(session, workspace_id=workspace_id, content=draft)
    except InvalidChunkCitationError:
        raise
    return doc, draft, gaps
