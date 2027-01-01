"""Company brief validation and deterministic research."""

from __future__ import annotations

from datetime import UTC, datetime

from multiagent_os.research.company import build_deterministic_draft
from multiagent_os.research.schemas import CompanyBriefDraft, SourcedClaim
from multiagent_os.research.validation import validate_company_brief


def test_company_research_rejects_bad_quotes() -> None:
    pages = {"https://example.com/": "We build payment APIs for global merchants."}
    draft = CompanyBriefDraft(
        product=SourcedClaim(
            text="Payments APIs",
            source_url="https://example.com/",
            source_quote="fabricated quote",
            inferred=False,
        ),
        talking_points=[
            SourcedClaim(
                text="Inference",
                source_url=None,
                source_quote=None,
                inferred=True,
            ),
        ],
    )
    brief = validate_company_brief(
        draft,
        company_name="Acme",
        pages=pages,
        source_urls=list(pages),
        fetched_at=datetime.now(UTC),
    )
    assert brief.product is None
    assert len(brief.talking_points) == 1


def test_company_research_deterministic_quote_grounded() -> None:
    body = (
        "Acme Corp offers a payments platform for enterprise customers. "
        "We are hiring backend engineers in remote roles."
    )
    pages = {
        "https://acme.example/": body,
        "https://acme.example/careers": (
            "Join our engineering team — we are hiring backend engineers."
        ),
    }
    draft = build_deterministic_draft(pages)
    brief = validate_company_brief(
        draft,
        company_name="Acme",
        pages=pages,
        source_urls=list(pages.keys()),
        fetched_at=datetime.now(UTC),
    )
    assert brief.product is not None
    assert brief.product.source_quote
    assert brief.product.source_quote in body
