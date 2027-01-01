"""MCP tool server: auth, allowlist, and tenant isolation."""

from __future__ import annotations

import uuid

import pytest
from fastmcp import Client
from fastmcp.client.transports import FastMCPTransport
from fastmcp.utilities.tests import asgi_server
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from multiagent_os.db.models import Evidence
from multiagent_os.db.session import tenant_session
from multiagent_os.knowledge.docs_service import create_text_doc
from multiagent_os.knowledge.ingest_service import process_knowledge_ingest
from multiagent_os.mcp_server.app import create_mcp_server
from multiagent_os.mcp_server.constants import (
    TOOL_GET_VERIFIED_EVIDENCE,
    TOOL_SEARCH_MY_KNOWLEDGE,
)
from multiagent_os.mcp_server.middleware import reset_mcp_limits_for_tests
from multiagent_os.mcp_server.tokens import mint_mcp_service_token
from multiagent_os.mcp_server.usage import reset_mcp_usage_for_tests

pytestmark = pytest.mark.integration

_CORPUS_A = """# Portfolio
## Payments
Built tenant-A payment APIs for checkout.
"""


@pytest.fixture(autouse=True)
def _reset_mcp_state() -> None:
    reset_mcp_limits_for_tests()
    reset_mcp_usage_for_tests()
    create_mcp_server.cache_clear()
    yield
    reset_mcp_limits_for_tests()
    reset_mcp_usage_for_tests()
    create_mcp_server.cache_clear()


def _token(
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    run_id: uuid.UUID | None = None,
    allowed_tools: list[str] | None = None,
) -> str:
    return mint_mcp_service_token(
        workspace_id=workspace_id,
        user_id=user_id,
        run_id=run_id or uuid.uuid4(),
        agent="test-agent",
        allowed_tools=allowed_tools or [TOOL_SEARCH_MY_KNOWLEDGE, TOOL_GET_VERIFIED_EVIDENCE],
    )


async def _seed_tenant_a_data(admin_engine: AsyncEngine, workspace_id: uuid.UUID) -> uuid.UUID:
    evidence_id = uuid.uuid4()
    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(
            Evidence(
                id=evidence_id,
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
    return evidence_id


async def test_in_memory_tool_requires_auth_context() -> None:
    mcp = create_mcp_server()
    async with Client(FastMCPTransport(mcp)) as client:
        with pytest.raises(Exception) as exc_info:
            await client.call_tool(TOOL_SEARCH_MY_KNOWLEDGE, {"query": "payments", "k": 3})
    assert "unauthenticated" in str(exc_info.value).lower()


async def test_http_rejects_missing_token() -> None:
    mcp = create_mcp_server()
    async with asgi_server(mcp, transport="streamable-http", stateless_http=True) as server:
        async with server.http_client() as http:
            response = await http.post(
                server.url, json={"jsonrpc": "2.0", "id": 1, "method": "ping"}
            )
        assert response.status_code == 401


async def test_tool_not_allowed(isolation_fixtures) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    token = _token(
        workspace_id=fixtures.tenant_a.workspace_id,
        user_id=fixtures.tenant_a.user_id,
        allowed_tools=[TOOL_SEARCH_MY_KNOWLEDGE],
    )
    mcp = create_mcp_server()
    async with (
        asgi_server(mcp, transport="streamable-http", stateless_http=True) as server,
        server.client(auth=token) as client,
    ):
        with pytest.raises(Exception) as exc_info:
            await client.call_tool(TOOL_GET_VERIFIED_EVIDENCE, {"limit": 5})
    assert "tool_not_allowed" in str(exc_info.value).lower()


async def test_tenant_token_never_returns_other_workspace_data(
    isolation_fixtures,
    admin_engine: AsyncEngine,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    tenant_a_evidence = await _seed_tenant_a_data(
        admin_engine,
        fixtures.tenant_a.workspace_id,
    )
    token = _token(
        workspace_id=fixtures.tenant_a.workspace_id,
        user_id=fixtures.tenant_a.user_id,
    )
    mcp = create_mcp_server()
    async with (
        asgi_server(mcp, transport="streamable-http", stateless_http=True) as server,
        server.client(auth=token) as client,
    ):
        search = await client.call_tool(
            TOOL_SEARCH_MY_KNOWLEDGE,
            {"query": "tenant-A payment APIs", "k": 5},
        )
        search_data = search.structured_content or {}
        assert search_data["hits"]

        evidence = await client.call_tool(TOOL_GET_VERIFIED_EVIDENCE, {"limit": 20})
        evidence_payload = evidence.structured_content or {}
        evidence_ids = {row["id"] for row in evidence_payload["evidences"]}
        assert str(tenant_a_evidence) in evidence_ids
        assert str(fixtures.tenant_b_evidence_id) not in evidence_ids

        foreign = await client.call_tool(
            TOOL_GET_VERIFIED_EVIDENCE,
            {"evidence_id": str(fixtures.tenant_b_evidence_id), "limit": 1},
        )
        foreign_payload = foreign.structured_content or {}
        assert foreign_payload["evidences"] == []
