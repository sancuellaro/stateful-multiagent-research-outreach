"""Worker MCP HTTP transport against the Compose MCP server."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from tests.factories import IsolationFixtures

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.intake_research.tools import McpHttpToolPort
from multiagent_os.agents.mcp_client import McpTransportError
from multiagent_os.core.config import get_settings
from multiagent_os.db.models import Evidence
from multiagent_os.db.session import tenant_session
from multiagent_os.knowledge.docs_service import create_text_doc
from multiagent_os.knowledge.ingest_service import process_knowledge_ingest

pytestmark = pytest.mark.integration

_CORPUS_A = """# Portfolio
## Payments
Built tenant-A payment APIs for checkout.
"""


@pytest.fixture
def _mcp_http(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOOL_TRANSPORT", "mcp")
    monkeypatch.setenv("MCP_HTTP_URL", "http://mcp:8766/mcp")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _seed_tenant_a(admin_engine: AsyncEngine, workspace_id: uuid.UUID) -> None:
    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(
            Evidence(
                id=uuid.uuid4(),
                workspace_id=workspace_id,
                title="Tenant A payments",
                organization="Org A",
                status="verified",
                summary="Checkout APIs",
            ),
        )
    async with tenant_session(workspace_id) as session:
        doc = await create_text_doc(
            session,
            workspace_id=workspace_id,
            title="Tenant A KB",
            body=_CORPUS_A,
            source_format="markdown",
        )
        await process_knowledge_ingest(session, workspace_id=workspace_id, doc_id=doc.id)


async def test_worker_http_port_keeps_tenant_isolation(
    isolation_fixtures: IsolationFixtures,
    admin_engine: AsyncEngine,
    _mcp_http: None,
) -> None:
    await _seed_tenant_a(admin_engine, isolation_fixtures.tenant_a.workspace_id)
    port = McpHttpToolPort(
        ResearchRunContext(
            workspace_id=isolation_fixtures.tenant_a.workspace_id,
            user_id=isolation_fixtures.tenant_a.user_id,
            run_id=uuid.uuid4(),
        )
    )
    search = await port.call("search_my_knowledge", {"query": "tenant-A payment APIs", "k": 5})
    hits = search.get("hits") or []
    assert hits
    blob = str(search)
    assert "tenant-B" not in blob
    assert str(isolation_fixtures.tenant_b.workspace_id) not in blob

    foreign = McpHttpToolPort(
        ResearchRunContext(
            workspace_id=isolation_fixtures.tenant_b.workspace_id,
            user_id=isolation_fixtures.tenant_b.user_id,
            run_id=uuid.uuid4(),
        )
    )
    other = await foreign.call("search_my_knowledge", {"query": "tenant-A payment APIs", "k": 5})
    assert other.get("hits") == []


async def test_worker_http_port_fails_when_mcp_is_down(
    isolation_fixtures: IsolationFixtures,
    monkeypatch: pytest.MonkeyPatch,
    _mcp_http: None,
) -> None:
    monkeypatch.setenv("MCP_HTTP_URL", "http://127.0.0.1:1/mcp")
    get_settings.cache_clear()
    port = McpHttpToolPort(
        ResearchRunContext(
            workspace_id=isolation_fixtures.tenant_a.workspace_id,
            user_id=isolation_fixtures.tenant_a.user_id,
            run_id=uuid.uuid4(),
        )
    )
    with pytest.raises(McpTransportError, match="mcp transport unavailable"):
        await port.call("search_my_knowledge", {"query": "payments", "k": 3})
