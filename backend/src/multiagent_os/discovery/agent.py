"""Bounded discovery agent: watchlists, public pages, then ranking."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.core.exceptions import SafeFetchDenied
from multiagent_os.core.safe_fetch import safe_fetch_public_page
from multiagent_os.db.models import Evidence, EvidenceSkill
from multiagent_os.discovery.board_urls import BoardRef, extract_board_refs, parse_board_url
from multiagent_os.discovery.service import discover_jobs
from multiagent_os.discovery.watchlist_service import create_watchlist, list_watchlists
from multiagent_os.opportunities.query import list_opportunities
from multiagent_os.opportunities.schemas import RankingPreferences
from multiagent_os.opportunities.scoring import rank_workspace_opportunities
from multiagent_os.research.search import resolve_search_provider

PageFetcher = Callable[[str], Awaitable[str]]

_MAX_NEW_BOARDS = 5
_MAX_PAGES = 6
_MAX_KEYWORDS = 12
_BLOCKED_HOST_MARKERS = ("linkedin.com", "indeed.com")


@dataclass
class DiscoveryStep:
    name: str
    detail: str


@dataclass
class DiscoveryResult:
    keywords: list[str]
    watchlists_synced: int
    jobs_seen: int
    boards_added: int
    pages_fetched: int
    ranked: int
    search_used: bool
    steps: list[DiscoveryStep] = field(default_factory=list)
    top_opportunities: list[dict[str, object]] = field(default_factory=list)


async def _default_fetch_page(url: str) -> str:
    fetched = await safe_fetch_public_page(url)
    return fetched.body.decode("utf-8", errors="replace")


def _blocked_url(url: str) -> bool:
    lowered = url.lower()
    return any(marker in lowered for marker in _BLOCKED_HOST_MARKERS)


async def evidence_keywords(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> list[str]:
    skills = (
        await session.scalars(
            select(EvidenceSkill.skill_name)
            .join(
                Evidence,
                (Evidence.workspace_id == EvidenceSkill.workspace_id)
                & (Evidence.id == EvidenceSkill.evidence_id),
            )
            .where(
                EvidenceSkill.workspace_id == workspace_id,
                Evidence.status == "verified",
            ),
        )
    ).all()
    titles = (
        await session.scalars(
            select(Evidence.title).where(
                Evidence.workspace_id == workspace_id,
                Evidence.status == "verified",
            ),
        )
    ).all()
    ordered: list[str] = []
    seen: set[str] = set()
    for raw in [*skills, *titles]:
        token = " ".join(str(raw).split()).strip()
        key = token.lower()
        if len(token) < 2 or key in seen:
            continue
        seen.add(key)
        ordered.append(token)
        if len(ordered) >= _MAX_KEYWORDS:
            break
    return ordered


async def run_discovery_agent(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID | None,
    keywords: list[str] | None = None,
    region: str | None = None,
    remote_only: bool = False,
    use_search: bool = True,
    fetch_page: PageFetcher | None = None,
) -> DiscoveryResult:
    steps: list[DiscoveryStep] = []
    derived = [k.strip() for k in (keywords or []) if k.strip()]
    if not derived:
        derived = await evidence_keywords(session, workspace_id=workspace_id)
        steps.append(
            DiscoveryStep(
                "profile",
                f"Using {len(derived)} keywords from verified evidence"
                if derived
                else "No verified evidence keywords yet; ranking will use listing text only",
            ),
        )
    else:
        steps.append(DiscoveryStep("profile", f"Using {len(derived)} requested keywords"))

    existing = await list_watchlists(session, workspace_id=workspace_id)
    sync_stats = await discover_jobs(
        session,
        workspace_id=workspace_id,
        watchlist_id=None,
        schedule_only=False,
    )
    steps.append(
        DiscoveryStep(
            "sync_watchlists",
            f"Synced {len(existing)} watchlists; saw {sync_stats['seen']} listings",
        ),
    )

    boards_added = 0
    pages_fetched = 0
    search_used = False
    if use_search:
        provider = await resolve_search_provider(session, workspace_id=workspace_id)
        query_bits = [*derived[:6], "careers greenhouse lever ashby"]
        if region:
            query_bits.append(region)
        urls = await provider.find_public_urls(query=" ".join(query_bits), max_results=8)
        search_used = bool(urls)
        refs: list[BoardRef] = []
        page_urls: list[str] = []
        for url in urls:
            if _blocked_url(url):
                continue
            direct = parse_board_url(url)
            if direct is not None:
                refs.append(direct)
            else:
                page_urls.append(url)
        fetcher = fetch_page or _default_fetch_page
        for page_url in page_urls[:_MAX_PAGES]:
            try:
                html = await fetcher(page_url)
            except (SafeFetchDenied, OSError, ValueError):
                continue
            pages_fetched += 1
            refs.extend(extract_board_refs(html))
        unique: dict[tuple[str, str], BoardRef] = {}
        for ref in refs:
            unique[(ref.provider, ref.board_token)] = ref
        for ref in list(unique.values())[:_MAX_NEW_BOARDS]:
            before = await list_watchlists(session, workspace_id=workspace_id)
            known = {(row.provider, row.board_token) for row in before}
            if (ref.provider, ref.board_token) in known:
                continue
            created = await create_watchlist(
                session,
                workspace_id=workspace_id,
                name=f"{ref.provider}:{ref.board_token}",
                provider=ref.provider,
                board_token=ref.board_token,
                keywords=derived,
                remote_only=remote_only,
                region_filter=region,
                lever_region=ref.lever_region,
            )
            boards_added += 1
            extra = await discover_jobs(
                session,
                workspace_id=workspace_id,
                watchlist_id=created.id,
                schedule_only=False,
            )
            sync_stats["seen"] = int(sync_stats["seen"]) + int(extra["seen"])
        steps.append(
            DiscoveryStep(
                "public_search",
                (
                    f"Search returned {len(urls)} URLs; added {boards_added} boards; "
                    f"fetched {pages_fetched} public pages"
                    if search_used
                    else "No Tavily key or no public search hits; skipped board discovery"
                ),
            ),
        )
    else:
        steps.append(DiscoveryStep("public_search", "Search disabled for this run"))

    prefs = RankingPreferences(
        role_keywords=derived,
        require_remote_utc5_compatible=remote_only,
    )
    ranked = await rank_workspace_opportunities(
        session,
        workspace_id=workspace_id,
        preferences=prefs,
        user_id=user_id,
        run_role_fit=False,
    )
    steps.append(DiscoveryStep("rank", f"Ranked {ranked} opportunities against the profile"))

    top = await list_opportunities(
        session,
        workspace_id=workspace_id,
        include_filtered_out=False,
        limit=8,
    )
    return DiscoveryResult(
        keywords=derived,
        watchlists_synced=len(existing) + boards_added,
        jobs_seen=int(sync_stats["seen"]),
        boards_added=boards_added,
        pages_fetched=pages_fetched,
        ranked=ranked,
        search_used=search_used,
        steps=steps,
        top_opportunities=top,
    )
