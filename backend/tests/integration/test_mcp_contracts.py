"""MCP per-tool contract tests: happy path, validation, timeout, auth."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from fastmcp.utilities.tests import asgi_server

from multiagent_os.api.app import create_app
from multiagent_os.auth.csrf import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from multiagent_os.core.config import get_settings
from multiagent_os.core.safe_fetch import SafeFetchResult
from multiagent_os.db.session import reset_engine_cache
from multiagent_os.mcp_server import services
from multiagent_os.mcp_server.app import create_mcp_server
from multiagent_os.mcp_server.constants import (
    AGENT_OUTREACH,
    ALL_TOOLS,
    TOOL_ADD_URL_TO_KNOWLEDGE,
    TOOL_DISCOVER_JOBS,
    TOOL_FETCH_PUBLIC_PAGE,
    TOOL_GET_VERIFIED_EVIDENCE,
    TOOL_INGEST_JOB,
    TOOL_RESEARCH_COMPANY,
    TOOL_SAVE_OUTREACH_DRAFT,
    TOOL_SEARCH_MY_KNOWLEDGE,
)
from multiagent_os.mcp_server.health import build_mcp_health_payload
from multiagent_os.mcp_server.middleware import reset_mcp_limits_for_tests
from multiagent_os.mcp_server.tokens import mint_mcp_service_token
from multiagent_os.mcp_server.usage import reset_mcp_usage_for_tests
from multiagent_os.research.schemas import CompanyBrief, SourcedClaim

pytestmark = pytest.mark.integration

_ORIGIN = {"Origin": "http://localhost:3000"}

_INVALID_ARGS: dict[str, dict[str, Any]] = {
    TOOL_SEARCH_MY_KNOWLEDGE: {"query": ""},
    TOOL_GET_VERIFIED_EVIDENCE: {"evidence_id": "not-a-uuid", "limit": 5},
    TOOL_FETCH_PUBLIC_PAGE: {"url": "not-a-url"},
    TOOL_DISCOVER_JOBS: {"watchlist_id": "bad-uuid"},
    TOOL_INGEST_JOB: {"title": ""},
    TOOL_RESEARCH_COMPANY: {"company_name": ""},
    TOOL_ADD_URL_TO_KNOWLEDGE: {"url": "ftp://example.com/no"},
    TOOL_SAVE_OUTREACH_DRAFT: {
        "channel": "email",
        "recipient_type": "recruiter",
        "language": "en",
        "body": "",
        "claims": [],
        "rationale": "contract validation",
    },
}

_HAPPY_ARGS: dict[str, dict[str, Any]] = {
    TOOL_SEARCH_MY_KNOWLEDGE: {"query": "payments", "k": 3},
    TOOL_GET_VERIFIED_EVIDENCE: {"limit": 5},
    TOOL_FETCH_PUBLIC_PAGE: {"url": "https://example.com/page"},
    TOOL_DISCOVER_JOBS: {"schedule_only": True},
    TOOL_INGEST_JOB: {"title": "Contract test role"},
    TOOL_RESEARCH_COMPANY: {"company_name": "Example Co", "urls": []},
    TOOL_ADD_URL_TO_KNOWLEDGE: {"url": "https://example.com/docs"},
    TOOL_SAVE_OUTREACH_DRAFT: {
        "channel": "email",
        "recipient_type": "recruiter",
        "language": "en",
        "body": "Hello, I am interested in the fictional role.",
        "claims": [{"text": "Built APIs", "evidence_id": "11111111-1111-4111-8111-111111111101"}],
        "rationale": "contract happy path",
        "subject": "Interest in the role",
    },
}


@dataclass(frozen=True)
class _ClientBundle:
    server: Any
    client: Any


@pytest.fixture(autouse=True)
def _reset_mcp_state() -> None:
    reset_mcp_limits_for_tests()
    reset_mcp_usage_for_tests()
    get_settings.cache_clear()
    create_mcp_server.cache_clear()
    yield
    reset_mcp_limits_for_tests()
    reset_mcp_usage_for_tests()
    create_mcp_server.cache_clear()


def _token(
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    allowed_tools: list[str] | None = None,
    agent: str = "contract-test",
) -> str:
    return mint_mcp_service_token(
        workspace_id=workspace_id,
        user_id=user_id,
        run_id=uuid.uuid4(),
        agent=agent,
        allowed_tools=allowed_tools or sorted(ALL_TOOLS),
    )


async def _mcp_client(
    fixtures,
    *,
    allowed_tools: list[str] | None = None,
    agent: str = "contract-test",
):
    from contextlib import asynccontextmanager

    mcp = create_mcp_server()
    token = _token(
        workspace_id=fixtures.tenant_a.workspace_id,
        user_id=fixtures.tenant_a.user_id,
        allowed_tools=allowed_tools,
        agent=agent,
    )
    server_cm = asgi_server(mcp, transport="streamable-http", stateless_http=True)

    @asynccontextmanager
    async def _open():
        async with server_cm as server, server.client(auth=token) as client:
            yield _ClientBundle(server=server, client=client)

    return _open


def _install_happy_mocks(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _fake_fetch(url: str) -> SafeFetchResult:
        return SafeFetchResult(
            final_url=url,
            content_type="text/plain",
            body=b"Sample public page for contract tests.",
        )

    monkeypatch.setattr(
        "multiagent_os.core.safe_fetch.safe_fetch_public_page",
        _fake_fetch,
    )
    monkeypatch.setattr(
        "multiagent_os.mcp_server.services.safe_fetch_public_page",
        _fake_fetch,
    )
    monkeypatch.setattr(
        "multiagent_os.research.url_knowledge.safe_fetch_public_page",
        _fake_fetch,
    )
    monkeypatch.setattr(
        "multiagent_os.research.company.safe_fetch_public_page",
        _fake_fetch,
    )

    brief = CompanyBrief(
        company_name="Example Co",
        product=SourcedClaim(
            text="SaaS platform",
            source_url=None,
            source_quote=None,
            inferred=True,
        ),
        customers=[],
        tech_stack_signals=[],
        stage=None,
        hiring_signals=[],
        likely_pain_points=[],
        talking_points=[],
        source_urls=[],
        fetched_at=datetime.now(UTC),
        cache_hit=False,
    )

    async def _fake_research(*_args, **_kwargs):
        return brief

    monkeypatch.setattr("multiagent_os.research.company.research_company", _fake_research)
    monkeypatch.setattr("multiagent_os.mcp_server.services.research_company", _fake_research)


@pytest.mark.mcp
@pytest.mark.parametrize("tool_name", sorted(ALL_TOOLS))
async def test_mcp_contract_validation_error(
    tool_name: str,
    isolation_fixtures,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    invalid = _INVALID_ARGS[tool_name]
    agent = AGENT_OUTREACH if tool_name == TOOL_SAVE_OUTREACH_DRAFT else "contract-test"
    opener = await _mcp_client(fixtures, agent=agent)
    async with opener() as bundle:
        with pytest.raises(Exception) as exc_info:
            await bundle.client.call_tool(tool_name, invalid)
    message = str(exc_info.value).lower()
    assert any(token in message for token in ("validation", "invalid", "required", "error"))


@pytest.mark.mcp
@pytest.mark.parametrize("tool_name", sorted(ALL_TOOLS))
async def test_mcp_contract_permission_denied(
    tool_name: str,
    isolation_fixtures,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    other = sorted(set(ALL_TOOLS) - {tool_name})[0]
    opener = await _mcp_client(fixtures, allowed_tools=[other])
    async with opener() as bundle:
        with pytest.raises(Exception) as exc_info:
            await bundle.client.call_tool(tool_name, _HAPPY_ARGS[tool_name])
    assert "tool_not_allowed" in str(exc_info.value).lower()


@pytest.mark.mcp
@pytest.mark.parametrize("tool_name", sorted(ALL_TOOLS))
async def test_mcp_contract_happy_path(
    tool_name: str,
    isolation_fixtures,
    admin_engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.factories import IsolationFixtures
    from tests.integration.test_mcp_tools import _seed_tenant_a_data

    fixtures: IsolationFixtures = isolation_fixtures
    _install_happy_mocks(monkeypatch)
    await _seed_tenant_a_data(admin_engine, fixtures.tenant_a.workspace_id)

    agent = AGENT_OUTREACH if tool_name == TOOL_SAVE_OUTREACH_DRAFT else "contract-test"
    opener = await _mcp_client(fixtures, agent=agent)
    async with opener() as bundle:
        result = await bundle.client.call_tool(tool_name, _HAPPY_ARGS[tool_name])
    assert not result.is_error, result
    assert result.data is not None


@pytest.mark.mcp
async def test_mcp_contract_tool_timeout(
    isolation_fixtures,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    monkeypatch.setenv("MCP_TOOL_TIMEOUT_SECONDS", "1")
    get_settings.cache_clear()
    create_mcp_server.cache_clear()

    async def _slow_search(ctx, *, query: str, k: int):  # noqa: ANN001, ARG001
        await asyncio.sleep(3)
        from multiagent_os.mcp_server.schemas import SearchMyKnowledgeOutput

        return SearchMyKnowledgeOutput(hits=[])

    monkeypatch.setattr(services, "search_my_knowledge", _slow_search)

    opener = await _mcp_client(fixtures)
    async with opener() as bundle:
        with pytest.raises(Exception) as exc_info:
            await bundle.client.call_tool(
                TOOL_SEARCH_MY_KNOWLEDGE,
                {"query": "timeout", "k": 1},
            )
    assert "timeout" in str(exc_info.value).lower() or "timed out" in str(exc_info.value).lower()


@pytest.mark.mcp
async def test_mcp_usage_recorded_in_health(
    isolation_fixtures,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    _install_happy_mocks(monkeypatch)
    opener = await _mcp_client(fixtures)
    async with opener() as bundle:
        await bundle.client.call_tool(TOOL_FETCH_PUBLIC_PAGE, _HAPPY_ARGS[TOOL_FETCH_PUBLIC_PAGE])

    mcp = create_mcp_server()
    health = await build_mcp_health_payload(mcp)
    usage = health["tool_usage"][TOOL_FETCH_PUBLIC_PAGE]
    assert usage.get("success_count", 0) >= 1
    assert usage.get("last_success_at") is not None


@pytest.fixture
def client() -> TestClient:
    get_settings.cache_clear()
    reset_engine_cache()
    return TestClient(create_app())


@pytest.mark.mcp
async def test_mcp_cross_tenant_discover_watchlist(isolation_fixtures, admin_engine) -> None:
    from sqlalchemy.ext.asyncio import AsyncSession
    from tests.factories import IsolationFixtures

    from multiagent_os.db.models import JobSource

    fixtures: IsolationFixtures = isolation_fixtures
    foreign_watchlist = uuid.uuid4()
    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(
            JobSource(
                id=foreign_watchlist,
                workspace_id=fixtures.tenant_b.workspace_id,
                name="Foreign watchlist",
                provider="greenhouse",
                board_token="foreign-co",
                enabled=True,
            ),
        )

    opener = await _mcp_client(fixtures)
    async with opener() as bundle:
        with pytest.raises(Exception) as exc_info:
            await bundle.client.call_tool(
                TOOL_DISCOVER_JOBS,
                {"watchlist_id": str(foreign_watchlist), "schedule_only": True},
            )
    assert "watchlist" in str(exc_info.value).lower()


def _login(client: TestClient, email: str, password: str) -> None:
    get_settings.cache_clear()
    reset_engine_cache()
    client.cookies.set(CSRF_COOKIE_NAME, "bootstrap-csrf")
    response = client.post(
        "/auth/login",
        json={"email": email, "password": password},
        headers={CSRF_HEADER_NAME: "bootstrap-csrf", **_ORIGIN},
    )
    assert response.status_code == 200, response.text


@pytest.mark.mcp
def test_internal_mcp_health_requires_admin(isolation_fixtures, client: TestClient) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    _login(client, fixtures.tenant_a.email, fixtures.tenant_a.password)
    assert client.get("/internal/mcp/health").status_code == 403


@pytest.mark.mcp
def test_internal_mcp_health_admin_payload(isolation_fixtures, client: TestClient) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    _login(client, fixtures.admin.email, fixtures.admin.password)
    response = client.get("/internal/mcp/health")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ok"
    assert body["tool_count"] == len(ALL_TOOLS)
    assert isinstance(body["schema_hash"], str)
    assert set(body["tool_usage"]) == set(ALL_TOOLS)
