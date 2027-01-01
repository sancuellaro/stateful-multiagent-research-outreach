"""Cross-tenant HTTP isolation and route registration guardrails."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from tests.csrf_helpers import csrf_header_from_client
from tests.factories import IsolationFixtures
from tests.tenant_isolation_registry import (
    TENANT_ISOLATION_CASES,
    TenantIsolationCase,
    is_exempt_route,
    iter_routes_with_path_params,
)

from multiagent_os.api.app import create_app
from multiagent_os.auth.csrf import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from multiagent_os.core.config import get_settings
from multiagent_os.db.session import reset_engine_cache

pytestmark = pytest.mark.integration

_ORIGIN = {"Origin": "http://localhost:3000"}


def test_all_param_routes_registered_or_exempt() -> None:
    registered = {(case.method, case.path_template) for case in TENANT_ISOLATION_CASES}
    missing: list[str] = []
    for method, path in iter_routes_with_path_params():
        if is_exempt_route(method, path):
            continue
        if (method, path) not in registered:
            missing.append(f"{method} {path}")
    assert not missing, (
        "Tenant-scoped routes with path parameters must register in "
        "TENANT_ISOLATION_CASES or EXEMPT_* lists:\n" + "\n".join(missing)
    )


@pytest.mark.parametrize(
    "case",
    TENANT_ISOLATION_CASES
    if TENANT_ISOLATION_CASES
    else [pytest.param(None, marks=pytest.mark.skip("no tenant id routes registered yet"))],
    ids=lambda case: case.name if isinstance(case, TenantIsolationCase) else "skipped",
)
def test_cross_tenant_returns_expected_status(
    case: TenantIsolationCase | None,
    isolation_fixtures: IsolationFixtures,
    authenticated_client_a: TestClient,
) -> None:
    if case is None:
        return
    _ = isolation_fixtures
    path, headers = case.build_target(isolation_fixtures)
    if case.method not in {"GET", "HEAD"}:
        headers = {**headers, **csrf_header_from_client(authenticated_client_a)}
    extra: dict[str, object] = {}
    if case.method == "POST" and path.endswith("/review"):
        extra["json"] = {"action": "discard"}
    elif case.method == "POST" and path.endswith("/move"):
        extra["json"] = {"to_status": "preparing", "expected_version": 1}
    elif case.method == "POST" and path.endswith("/notes"):
        extra["json"] = {"text": "probe", "expected_version": 1}
    elif case.method == "PATCH" and path.startswith("/applications/"):
        extra["json"] = {"expected_version": 1, "next_action": "noop"}
    elif case.method == "POST" and path.endswith("/resume"):
        extra["json"] = {
            "approval_id": str(isolation_fixtures.tenant_b_run_id),
            "action": "approve",
            "content_sha256": "0" * 64,
            "artifact_version": 1,
            "decision_idempotency_key": "tenant-isolation-probe",
        }
    response = authenticated_client_a.request(case.method, path, headers=headers, **extra)
    assert response.status_code == case.expected_status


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


@pytest.fixture
def authenticated_client_a(isolation_fixtures: IsolationFixtures) -> TestClient:
    client = TestClient(create_app())
    tenant = isolation_fixtures.tenant_a
    _login(client, tenant.email, tenant.password)
    return client
