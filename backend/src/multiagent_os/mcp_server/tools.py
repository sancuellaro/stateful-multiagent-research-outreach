"""MCP tool handlers (read-only)."""

from __future__ import annotations

import uuid

from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import ValidationError

from multiagent_os.core.config import get_settings
from multiagent_os.mcp_server import services
from multiagent_os.mcp_server.constants import (
    TOOL_ADD_URL_TO_KNOWLEDGE,
    TOOL_DISCOVER_JOBS,
    TOOL_FETCH_PUBLIC_PAGE,
    TOOL_GET_VERIFIED_EVIDENCE,
    TOOL_INGEST_JOB,
    TOOL_RESEARCH_COMPANY,
    TOOL_SAVE_OUTREACH_DRAFT,
    TOOL_SEARCH_MY_KNOWLEDGE,
)
from multiagent_os.mcp_server.context import require_tool_context
from multiagent_os.mcp_server.errors import McpErrorCode, tool_error
from multiagent_os.mcp_server.schemas import (
    AddUrlToKnowledgeOutput,
    DiscoverJobsOutput,
    FetchPublicPageOutput,
    GetVerifiedEvidenceOutput,
    IngestJobOutput,
    ResearchCompanyOutput,
    SaveOutreachDraftOutput,
    SearchMyKnowledgeInput,
    SearchMyKnowledgeOutput,
)

_READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False)


async def search_my_knowledge_tool(query: str, k: int = 10) -> SearchMyKnowledgeOutput:
    ctx = require_tool_context()
    try:
        parsed = SearchMyKnowledgeInput(query=query, k=k)
    except ValidationError as exc:
        raise tool_error(McpErrorCode.VALIDATION, "Invalid search_my_knowledge arguments") from exc
    return await services.search_my_knowledge(ctx, query=parsed.query, k=parsed.k)


async def fetch_public_page_tool(url: str) -> FetchPublicPageOutput:
    ctx = require_tool_context()
    return await services.fetch_public_page(ctx, url=url)


async def research_company_tool(
    company_name: str,
    urls: list[str] | None = None,
    use_search: bool = False,
    refresh: bool = False,
) -> ResearchCompanyOutput:
    ctx = require_tool_context()
    return await services.research_company_tool(
        ctx,
        company_name=company_name,
        urls=urls or [],
        use_search=use_search,
        refresh=refresh,
    )


async def add_url_to_knowledge_tool(
    url: str,
    title: str | None = None,
) -> AddUrlToKnowledgeOutput:
    ctx = require_tool_context()
    return await services.add_url_to_knowledge_tool(ctx, url=url, title=title)


async def discover_jobs_tool(
    watchlist_id: str | None = None,
    schedule_only: bool = False,
) -> DiscoverJobsOutput:
    ctx = require_tool_context()
    parsed: uuid.UUID | None = None
    if watchlist_id is not None:
        try:
            parsed = uuid.UUID(watchlist_id)
        except ValueError as exc:
            raise tool_error(McpErrorCode.VALIDATION, "Invalid watchlist_id UUID") from exc
    return await services.discover_jobs(
        ctx,
        watchlist_id=parsed,
        schedule_only=schedule_only,
    )


async def ingest_job_tool(
    title: str,
    description_text: str | None = None,
    apply_url: str | None = None,
    company_name: str | None = None,
    page_url: str | None = None,
) -> IngestJobOutput:
    ctx = require_tool_context()
    return await services.ingest_job(
        ctx,
        title=title,
        description_text=description_text,
        apply_url=apply_url,
        company_name=company_name,
        page_url=page_url,
    )


async def save_outreach_draft_tool(
    channel: str,
    recipient_type: str,
    language: str,
    body: str,
    claims: list[dict[str, object]],
    rationale: str,
    follow_up_day: int = 0,
    subject: str | None = None,
    spanish_formality: str | None = None,
) -> SaveOutreachDraftOutput:
    ctx = require_tool_context()
    return await services.save_outreach_draft(
        ctx,
        channel=channel,
        recipient_type=recipient_type,
        language=language,
        body=body,
        claims=claims,
        rationale=rationale,
        follow_up_day=follow_up_day,
        subject=subject,
        spanish_formality=spanish_formality,
    )


async def get_verified_evidence_tool(
    evidence_id: str | None = None,
    limit: int = 20,
) -> GetVerifiedEvidenceOutput:
    ctx = require_tool_context()
    parsed_id: uuid.UUID | None = None
    if evidence_id is not None:
        try:
            parsed_id = uuid.UUID(evidence_id)
        except ValueError as exc:
            raise tool_error(McpErrorCode.VALIDATION, "Invalid evidence_id UUID") from exc
    return await services.get_verified_evidence(
        ctx,
        evidence_id=parsed_id,
        limit=limit,
    )


def register_tools(mcp: FastMCP) -> None:
    settings = get_settings()
    timeout = float(settings.mcp_tool_timeout_seconds)

    mcp.tool(
        name=TOOL_SEARCH_MY_KNOWLEDGE,
        annotations=_READ_ONLY,
        timeout=timeout,
    )(search_my_knowledge_tool)

    mcp.tool(
        name=TOOL_GET_VERIFIED_EVIDENCE,
        annotations=_READ_ONLY,
        timeout=timeout,
    )(get_verified_evidence_tool)

    mcp.tool(
        name=TOOL_FETCH_PUBLIC_PAGE,
        annotations=_READ_ONLY,
        timeout=timeout,
    )(fetch_public_page_tool)

    _writes = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False)
    mcp.tool(
        name=TOOL_DISCOVER_JOBS,
        annotations=_writes,
        timeout=timeout,
    )(discover_jobs_tool)

    mcp.tool(
        name=TOOL_INGEST_JOB,
        annotations=_writes,
        timeout=timeout,
    )(ingest_job_tool)

    mcp.tool(
        name=TOOL_RESEARCH_COMPANY,
        annotations=_writes,
        timeout=timeout,
    )(research_company_tool)

    mcp.tool(
        name=TOOL_ADD_URL_TO_KNOWLEDGE,
        annotations=_writes,
        timeout=timeout,
    )(add_url_to_knowledge_tool)

    mcp.tool(
        name=TOOL_SAVE_OUTREACH_DRAFT,
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,
            idempotent_hint=False,
        ),
        timeout=timeout,
    )(save_outreach_draft_tool)
