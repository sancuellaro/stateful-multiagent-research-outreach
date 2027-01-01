"""Validate sourced claims against fetched page text."""

from __future__ import annotations

from datetime import datetime

from multiagent_os.knowledge.validation import quote_found_in_document
from multiagent_os.research.schemas import CompanyBrief, CompanyBriefDraft, SourcedClaim


def _validate_claim(claim: SourcedClaim | None, pages: dict[str, str]) -> SourcedClaim | None:
    if claim is None:
        return None
    if claim.inferred:
        return claim
    if not claim.source_url or not claim.source_quote:
        return None
    body = pages.get(claim.source_url)
    if body is None:
        return None
    if not quote_found_in_document(claim.source_quote, body):
        return None
    return claim


def _validate_list(claims: list[SourcedClaim], pages: dict[str, str]) -> list[SourcedClaim]:
    out: list[SourcedClaim] = []
    for claim in claims:
        validated = _validate_claim(claim, pages)
        if validated is not None:
            out.append(validated)
    return out


def validate_company_brief(
    draft: CompanyBriefDraft,
    *,
    company_name: str,
    pages: dict[str, str],
    source_urls: list[str],
    fetched_at: datetime,
    cache_hit: bool = False,
) -> CompanyBrief:
    return CompanyBrief(
        company_name=company_name,
        product=_validate_claim(draft.product, pages),
        customers=_validate_list(draft.customers, pages),
        tech_stack_signals=_validate_list(draft.tech_stack_signals, pages),
        stage=_validate_claim(draft.stage, pages),
        hiring_signals=_validate_list(draft.hiring_signals, pages),
        likely_pain_points=_validate_list(draft.likely_pain_points, pages),
        talking_points=_validate_list(draft.talking_points, pages),
        source_urls=source_urls,
        fetched_at=fetched_at,
        cache_hit=cache_hit,
    )
