"""Integration: company research cache and URL knowledge."""

from __future__ import annotations

import pytest

from multiagent_os.db.session import tenant_session
from multiagent_os.knowledge.source_types import EXTERNAL_SOURCE_TYPE
from multiagent_os.research.company import research_company
from multiagent_os.research.url_knowledge import add_url_to_knowledge

pytestmark = pytest.mark.integration

_HOME_HTML = (
    b"<html><body><p>We build a collaboration platform "
    b"for distributed teams worldwide.</p></body></html>"
)


async def test_research_company_cache(isolation_fixtures, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures

    class _Result:
        final_url = "https://example.com/about"
        content_type = "text/html"
        body = _HOME_HTML

    async def _fake_fetch(url: str):
        _ = url
        return _Result()

    monkeypatch.setattr(
        "multiagent_os.research.company.safe_fetch_public_page",
        _fake_fetch,
    )

    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        first = await research_company(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            company_name="Example Co",
            urls=["https://example.com/about"],
        )
        second = await research_company(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            company_name="Example Co",
            urls=["https://example.com/about"],
        )
    assert first.cache_hit is False
    assert second.cache_hit is True
    assert second.product is not None


async def test_add_url_to_knowledge_external(
    isolation_fixtures, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures

    class _Result:
        final_url = "https://example.com/docs"
        content_type = "text/plain"
        body = b"Public API documentation for partners."

    async def _fake(url: str):
        _ = url
        return _Result()

    monkeypatch.setattr(
        "multiagent_os.research.url_knowledge.safe_fetch_public_page",
        _fake,
    )

    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        doc = await add_url_to_knowledge(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            url="https://example.com/docs",
        )
    assert doc.source_type == EXTERNAL_SOURCE_TYPE
    assert "untrusted_data" in doc.body_text
