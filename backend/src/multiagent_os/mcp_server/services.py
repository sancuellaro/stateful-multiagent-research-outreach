"""Read-only domain operations for MCP tools (tenant from ToolContext only)."""

from __future__ import annotations

import uuid

from sqlalchemy import select

from multiagent_os.core.exceptions import SafeFetchDenied
from multiagent_os.core.safe_fetch import safe_fetch_public_page
from multiagent_os.core.untrusted import html_to_clean_text, wrap
from multiagent_os.db.models import Evidence, OutreachDraft
from multiagent_os.db.session import tenant_session
from multiagent_os.discovery import service as discovery_service
from multiagent_os.knowledge.search import SearchContext, SearchFilters, hybrid_search
from multiagent_os.mcp_server.constants import AGENT_OUTREACH, TOOL_SAVE_OUTREACH_DRAFT
from multiagent_os.mcp_server.context import ToolContext
from multiagent_os.mcp_server.errors import McpErrorCode, tool_error
from multiagent_os.mcp_server.schemas import (
    AddUrlToKnowledgeOutput,
    DiscoverJobsOutput,
    FetchPublicPageOutput,
    GetVerifiedEvidenceOutput,
    IngestJobOutput,
    KnowledgeHitOut,
    ResearchCompanyOutput,
    SaveOutreachDraftOutput,
    SearchMyKnowledgeOutput,
    SourcedClaimOut,
    VerifiedEvidenceOut,
)
from multiagent_os.research.company import research_company
from multiagent_os.research.schemas import CompanyBrief, SourcedClaim
from multiagent_os.research.url_knowledge import add_url_to_knowledge


async def search_my_knowledge(
    ctx: ToolContext,
    *,
    query: str,
    k: int,
) -> SearchMyKnowledgeOutput:
    async with tenant_session(ctx.workspace_id) as session:
        search_ctx = SearchContext(
            session=session,
            workspace_id=ctx.workspace_id,
            user_id=ctx.user_id,
        )
        hits = await hybrid_search(search_ctx, query, k, SearchFilters())
    return SearchMyKnowledgeOutput(
        hits=[
            KnowledgeHitOut(
                chunk_id=str(hit.chunk_id),
                doc_id=str(hit.doc_id),
                evidence_id=str(hit.evidence_id) if hit.evidence_id else None,
                snippet=hit.snippet,
                rrf_score=hit.rrf_score,
            )
            for hit in hits
        ],
    )


async def get_verified_evidence(
    ctx: ToolContext,
    *,
    evidence_id: uuid.UUID | None,
    limit: int,
) -> GetVerifiedEvidenceOutput:
    async with tenant_session(ctx.workspace_id) as session:
        statement = (
            select(Evidence)
            .where(
                Evidence.workspace_id == ctx.workspace_id,
                Evidence.status == "verified",
            )
            .order_by(Evidence.created_at.desc())
            .limit(limit)
        )
        if evidence_id is not None:
            statement = statement.where(Evidence.id == evidence_id)
        rows = (await session.scalars(statement)).all()
    return GetVerifiedEvidenceOutput(
        evidences=[
            VerifiedEvidenceOut(
                id=str(row.id),
                title=row.title,
                organization=row.organization,
                status=row.status,
                summary=row.summary,
            )
            for row in rows
        ],
    )


async def fetch_public_page(
    _ctx: ToolContext,
    *,
    url: str,
) -> FetchPublicPageOutput:
    try:
        fetched = await safe_fetch_public_page(url)
    except SafeFetchDenied as exc:
        raise tool_error(McpErrorCode.VALIDATION, exc.message) from exc

    if fetched.content_type == "text/plain":
        plain = fetched.body.decode("utf-8", errors="replace")
    else:
        plain = html_to_clean_text(fetched.body)
    wrapped, flags = wrap(plain, source=fetched.final_url)
    return FetchPublicPageOutput(
        final_url=fetched.final_url,
        content_type=fetched.content_type,
        wrapped_content=wrapped,
        injection_flags=flags,
    )


async def discover_jobs(
    ctx: ToolContext,
    *,
    watchlist_id: uuid.UUID | None,
    schedule_only: bool,
) -> DiscoverJobsOutput:
    try:
        async with tenant_session(ctx.workspace_id) as session:
            stats = await discovery_service.discover_jobs(
                session,
                workspace_id=ctx.workspace_id,
                watchlist_id=watchlist_id,
                schedule_only=schedule_only,
            )
    except ValueError as exc:
        raise tool_error(McpErrorCode.VALIDATION, str(exc)) from exc
    return DiscoverJobsOutput(**stats)


async def ingest_job(
    ctx: ToolContext,
    *,
    title: str,
    description_text: str | None,
    apply_url: str | None,
    company_name: str | None,
    page_url: str | None,
) -> IngestJobOutput:
    try:
        async with tenant_session(ctx.workspace_id) as session:
            row = await discovery_service.ingest_job_manual(
                session,
                workspace_id=ctx.workspace_id,
                title=title,
                description_text=description_text,
                apply_url=apply_url,
                company_name=company_name,
                page_url=page_url,
            )
    except ValueError as exc:
        raise tool_error(McpErrorCode.VALIDATION, str(exc)) from exc
    except SafeFetchDenied as exc:
        raise tool_error(McpErrorCode.VALIDATION, exc.message) from exc

    salary_min = float(row.salary_min) if row.salary_min is not None else None
    salary_max = float(row.salary_max) if row.salary_max is not None else None
    return IngestJobOutput(
        job_id=str(row.id),
        title=row.title,
        apply_url=row.apply_url,
        is_remote=row.is_remote,
        salary_min=salary_min,
        salary_max=salary_max,
        salary_currency=row.salary_currency,
    )


def _claim_out(claim: SourcedClaim | None) -> SourcedClaimOut | None:
    if claim is None:
        return None
    return SourcedClaimOut(
        text=claim.text,
        source_url=claim.source_url,
        source_quote=claim.source_quote,
        inferred=claim.inferred,
    )


def _company_brief_out(brief: CompanyBrief) -> ResearchCompanyOutput:
    return ResearchCompanyOutput(
        company_name=brief.company_name,
        product=_claim_out(brief.product),
        customers=[c for c in (_claim_out(x) for x in brief.customers) if c],
        tech_stack_signals=[c for c in (_claim_out(x) for x in brief.tech_stack_signals) if c],
        stage=_claim_out(brief.stage),
        hiring_signals=[c for c in (_claim_out(x) for x in brief.hiring_signals) if c],
        likely_pain_points=[c for c in (_claim_out(x) for x in brief.likely_pain_points) if c],
        talking_points=[c for c in (_claim_out(x) for x in brief.talking_points) if c],
        source_urls=brief.source_urls,
        fetched_at=brief.fetched_at.isoformat(),
        cache_hit=brief.cache_hit,
    )


async def research_company_tool(
    ctx: ToolContext,
    *,
    company_name: str,
    urls: list[str],
    use_search: bool = False,
    refresh: bool = False,
) -> ResearchCompanyOutput:
    try:
        async with tenant_session(ctx.workspace_id) as session:
            brief = await research_company(
                session,
                workspace_id=ctx.workspace_id,
                company_name=company_name,
                urls=urls,
                user_id=ctx.user_id,
                use_search=use_search,
                refresh=refresh,
            )
    except SafeFetchDenied as exc:
        raise tool_error(McpErrorCode.VALIDATION, exc.message) from exc
    return _company_brief_out(brief)


async def save_outreach_draft(
    ctx: ToolContext,
    *,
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
    if ctx.agent != AGENT_OUTREACH:
        raise tool_error(
            McpErrorCode.TOOL_NOT_ALLOWED,
            f"{TOOL_SAVE_OUTREACH_DRAFT} is only allowed for the outreach agent",
        )
    if not body.strip():
        raise tool_error(McpErrorCode.VALIDATION, "body is required")
    row = OutreachDraft(
        workspace_id=ctx.workspace_id,
        subject=(subject or "").strip(),
        body=body.strip(),
        status="pending",
        channel=channel,
        recipient_type=recipient_type,
        language=language,
        spanish_formality=spanish_formality,
        claims=[dict(item) for item in claims],
        rationale=rationale,
        follow_up_day=follow_up_day,
        agent_run_id=ctx.run_id,
    )
    async with tenant_session(ctx.workspace_id) as session:
        session.add(row)
        await session.flush()
        draft_id = str(row.id)
    return SaveOutreachDraftOutput(draft_id=draft_id)


async def add_url_to_knowledge_tool(
    ctx: ToolContext,
    *,
    url: str,
    title: str | None,
) -> AddUrlToKnowledgeOutput:
    try:
        async with tenant_session(ctx.workspace_id) as session:
            doc = await add_url_to_knowledge(
                session,
                workspace_id=ctx.workspace_id,
                url=url,
                title=title,
            )
    except SafeFetchDenied as exc:
        raise tool_error(McpErrorCode.VALIDATION, exc.message) from exc
    return AddUrlToKnowledgeOutput(
        doc_id=str(doc.id),
        title=doc.title,
        source_type=doc.source_type,
    )
