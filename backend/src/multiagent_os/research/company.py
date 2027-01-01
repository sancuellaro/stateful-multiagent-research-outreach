"""Fetch public company pages and build a sourced CompanyBrief."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime

from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.core.config import get_settings
from multiagent_os.core.exceptions import SafeFetchDenied
from multiagent_os.core.safe_fetch import safe_fetch_public_page
from multiagent_os.core.untrusted import html_to_clean_text, wrap
from multiagent_os.llm.context import LlmCallContext
from multiagent_os.llm.router import get_chat_model
from multiagent_os.research.cache import cache_key, get_cached_brief, store_brief
from multiagent_os.research.schemas import CompanyBrief, CompanyBriefDraft, SourcedClaim
from multiagent_os.research.search import NullSearchProvider, resolve_search_provider
from multiagent_os.research.validation import validate_company_brief

_SYSTEM = """You summarize a company using ONLY the provided untrusted web page blocks.
Rules:
- For each claim with inferred=false, source_quote MUST be an exact substring
  from the block for source_url.
- Mark strategic guesses as inferred=true (no fabricated quotes).
- Leave unknown sections null or empty.
- Do not collect personal data or invent email addresses.
- tech_stack_signals need explicit mentions in text unless inferred=true.
"""

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


async def fetch_company_pages(urls: list[str], *, max_pages: int) -> dict[str, str]:
    pages: dict[str, str] = {}
    seen: set[str] = set()
    for raw in urls:
        url = raw.strip()
        if not url or url in seen:
            continue
        if len(pages) >= max_pages:
            break
        seen.add(url)
        try:
            fetched = await safe_fetch_public_page(url)
        except SafeFetchDenied:
            continue
        if fetched.content_type == "text/plain":
            text = fetched.body.decode("utf-8", errors="replace")
        else:
            text = html_to_clean_text(fetched.body)
        pages[fetched.final_url] = text
    return pages


def _first_sentence_matching(text: str, needles: tuple[str, ...]) -> tuple[str, str] | None:
    for sentence in _SENTENCE_SPLIT.split(text):
        cleaned = sentence.strip()
        if len(cleaned) < 30:
            continue
        lower = cleaned.lower()
        if any(needle in lower for needle in needles):
            return cleaned, cleaned
    chunk = text.strip()[:240]
    return (chunk, chunk) if len(chunk) >= 30 else None


def build_deterministic_draft(pages: dict[str, str]) -> CompanyBriefDraft:
    if not pages:
        return CompanyBriefDraft()
    url, body = next(iter(pages.items()))
    product_quote = _first_sentence_matching(body, ("product", "platform", "solution", "we build"))
    hiring: list[SourcedClaim] = []
    for page_url, text in pages.items():
        if any(word in page_url.lower() for word in ("career", "jobs", "join")):
            hit = _first_sentence_matching(text, ("hiring", "role", "engineer", "team"))
            if hit:
                hiring.append(
                    SourcedClaim(
                        text=hit[0][:500],
                        source_url=page_url,
                        source_quote=hit[1],
                        inferred=False,
                    ),
                )
    return CompanyBriefDraft(
        product=(
            SourcedClaim(
                text=product_quote[0][:500],
                source_url=url,
                source_quote=product_quote[1],
                inferred=False,
            )
            if product_quote
            else None
        ),
        hiring_signals=hiring,
        talking_points=[
            SourcedClaim(
                text="Reference verified product and hiring pages in outreach.",
                source_url=None,
                source_quote=None,
                inferred=True,
            ),
        ],
    )


async def _llm_draft(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    company_name: str,
    pages: dict[str, str],
    user_id: uuid.UUID | None,
) -> CompanyBriefDraft:
    blocks: list[str] = []
    for page_url, text in pages.items():
        wrapped, _flags = wrap(text[:120_000], source=page_url)
        blocks.append(wrapped)
    corpus = "\n\n".join(blocks)
    llm_ctx = LlmCallContext(
        session=session,
        workspace_id=workspace_id,
        user_id=user_id,
        task="reason",
    )
    model = await get_chat_model(llm_ctx, "reason")
    structured = model.with_structured_output(CompanyBriefDraft)
    messages = [
        SystemMessage(content=_SYSTEM),
        HumanMessage(
            content=(
                f"Company name: {company_name}\n\n"
                f"Summarize into CompanyBriefDraft JSON.\n\n{corpus}"
            ),
        ),
    ]
    result = await structured.ainvoke(messages)
    if isinstance(result, CompanyBriefDraft):
        return result
    return CompanyBriefDraft.model_validate(result)


async def research_company(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    company_name: str,
    urls: list[str],
    user_id: uuid.UUID | None = None,
    max_pages: int | None = None,
    use_search: bool = False,
    refresh: bool = False,
) -> CompanyBrief:
    cfg = get_settings()
    limit = max_pages or cfg.company_research_max_pages
    candidate_urls = list(urls)
    if use_search:
        provider = await resolve_search_provider(session, workspace_id=workspace_id)
        if isinstance(provider, NullSearchProvider):
            provider = NullSearchProvider()
        found = await provider.find_company_urls(company_name=company_name, max_results=5)
        for link in found:
            if link not in candidate_urls:
                candidate_urls.append(link)

    key = cache_key(company_name, candidate_urls)
    if not refresh:
        cached = await get_cached_brief(session, workspace_id=workspace_id, key=key)
        if cached is not None:
            return cached

    pages = await fetch_company_pages(candidate_urls, max_pages=limit)
    if not pages:
        raise SafeFetchDenied("No company pages could be fetched")

    if cfg.llm_provider.strip().lower() == "mock":
        draft = build_deterministic_draft(pages)
    else:
        draft = await _llm_draft(
            session,
            workspace_id=workspace_id,
            company_name=company_name,
            pages=pages,
            user_id=user_id,
        )

    fetched_at = datetime.now(UTC)
    brief = validate_company_brief(
        draft,
        company_name=company_name,
        pages=pages,
        source_urls=list(pages.keys()),
        fetched_at=fetched_at,
        cache_hit=False,
    )
    await store_brief(
        session,
        workspace_id=workspace_id,
        key=key,
        company_name=company_name,
        urls=candidate_urls,
        brief=brief,
    )
    return brief
