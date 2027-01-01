"""Registry for parametrized cross-tenant HTTP isolation tests."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from starlette.routing import BaseRoute

from multiagent_os.api.app import create_app

CaseBuilder = Callable[[Any], tuple[str, dict[str, str]]]


@dataclass(frozen=True)
class TenantIsolationCase:
    name: str
    method: str
    path_template: str
    build_target: CaseBuilder
    expected_status: int = 404


TENANT_ISOLATION_CASES: list[TenantIsolationCase] = []

_ORIGIN_HEADERS = {"Origin": "http://localhost:3000"}


def _tenant_b_import_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/imports/{fixtures.tenant_b_import_id}", _ORIGIN_HEADERS


def _tenant_b_evidences_list_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/imports/{fixtures.tenant_b_import_id}/evidences", _ORIGIN_HEADERS


def _tenant_b_evidence_review_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/evidences/{fixtures.tenant_b_evidence_id}/review", _ORIGIN_HEADERS


# Routes with path parameters that are not cross-tenant resource IDs (or are global).
EXEMPT_PARAM_ROUTES: frozenset[tuple[str, str]] = frozenset(
    {
        ("POST", "/vault/secrets/{provider}/test"),
        ("DELETE", "/vault/secrets/{provider}"),
    }
)

EXEMPT_PATH_PREFIXES: tuple[str, ...] = (
    "/auth/",
    "/admin/",
    "/docs",
    "/openapi.json",
)


def register_tenant_isolation(case: TenantIsolationCase) -> TenantIsolationCase:
    TENANT_ISOLATION_CASES.append(case)
    return case


def iter_routes_with_path_params() -> list[tuple[str, str]]:
    app = create_app()
    found: list[tuple[str, str]] = []
    for route in app.routes:
        if not isinstance(route, BaseRoute):
            continue
        path = getattr(route, "path", None)
        methods = getattr(route, "methods", None)
        if not path or "{" not in path or not methods:
            continue
        for method in sorted(methods):
            if method in {"HEAD", "OPTIONS"}:
                continue
            found.append((method, path))
    return found


def is_exempt_route(method: str, path: str) -> bool:
    if (method, path) in EXEMPT_PARAM_ROUTES:
        return True
    return any(path.startswith(prefix) for prefix in EXEMPT_PATH_PREFIXES)


register_tenant_isolation(
    TenantIsolationCase(
        name="imports-get-other-workspace",
        method="GET",
        path_template="/imports/{import_id}",
        build_target=_tenant_b_import_target,
    )
)
register_tenant_isolation(
    TenantIsolationCase(
        name="imports-evidences-other-workspace",
        method="GET",
        path_template="/imports/{import_id}/evidences",
        build_target=_tenant_b_evidences_list_target,
    )
)
register_tenant_isolation(
    TenantIsolationCase(
        name="evidence-review-other-workspace",
        method="POST",
        path_template="/evidences/{evidence_id}/review",
        build_target=_tenant_b_evidence_review_target,
    )
)


def _tenant_b_knowledge_doc_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/knowledge/docs/{fixtures.tenant_b_knowledge_doc_id}", _ORIGIN_HEADERS


register_tenant_isolation(
    TenantIsolationCase(
        name="knowledge-doc-get-other-workspace",
        method="GET",
        path_template="/knowledge/docs/{doc_id}",
        build_target=_tenant_b_knowledge_doc_target,
    )
)


def _tenant_b_application_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/applications/{fixtures.tenant_b_application_id}", _ORIGIN_HEADERS


def _tenant_b_application_timeline_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/applications/{fixtures.tenant_b_application_id}/timeline", _ORIGIN_HEADERS


def _tenant_b_application_move_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/applications/{fixtures.tenant_b_application_id}/move", _ORIGIN_HEADERS


def _tenant_b_application_notes_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/applications/{fixtures.tenant_b_application_id}/notes", _ORIGIN_HEADERS


register_tenant_isolation(
    TenantIsolationCase(
        name="application-get-other-workspace",
        method="GET",
        path_template="/applications/{application_id}",
        build_target=_tenant_b_application_target,
    )
)
register_tenant_isolation(
    TenantIsolationCase(
        name="application-timeline-other-workspace",
        method="GET",
        path_template="/applications/{application_id}/timeline",
        build_target=_tenant_b_application_timeline_target,
    )
)
register_tenant_isolation(
    TenantIsolationCase(
        name="application-move-other-workspace",
        method="POST",
        path_template="/applications/{application_id}/move",
        build_target=_tenant_b_application_move_target,
    )
)
register_tenant_isolation(
    TenantIsolationCase(
        name="application-notes-other-workspace",
        method="POST",
        path_template="/applications/{application_id}/notes",
        build_target=_tenant_b_application_notes_target,
    )
)
register_tenant_isolation(
    TenantIsolationCase(
        name="application-patch-other-workspace",
        method="PATCH",
        path_template="/applications/{application_id}",
        build_target=_tenant_b_application_target,
    )
)


def _tenant_b_run_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/runs/{fixtures.tenant_b_run_id}", _ORIGIN_HEADERS


register_tenant_isolation(
    TenantIsolationCase(
        name="agent-run-get-other-workspace",
        method="GET",
        path_template="/runs/{run_id}",
        build_target=_tenant_b_run_target,
    )
)


def _tenant_b_run_events_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/runs/{fixtures.tenant_b_run_id}/events", _ORIGIN_HEADERS


def _tenant_b_run_state_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/runs/{fixtures.tenant_b_run_id}/state", _ORIGIN_HEADERS


def _tenant_b_run_resume_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/runs/{fixtures.tenant_b_run_id}/resume", _ORIGIN_HEADERS


def _tenant_b_run_abort_target(fixtures: Any) -> tuple[str, dict[str, str]]:
    return f"/runs/{fixtures.tenant_b_run_id}/abort", _ORIGIN_HEADERS


register_tenant_isolation(
    TenantIsolationCase(
        name="agent-run-events-other-workspace",
        method="GET",
        path_template="/runs/{run_id}/events",
        build_target=_tenant_b_run_events_target,
    )
)
register_tenant_isolation(
    TenantIsolationCase(
        name="agent-run-state-other-workspace",
        method="GET",
        path_template="/runs/{run_id}/state",
        build_target=_tenant_b_run_state_target,
    )
)
register_tenant_isolation(
    TenantIsolationCase(
        name="agent-run-resume-other-workspace",
        method="POST",
        path_template="/runs/{run_id}/resume",
        build_target=_tenant_b_run_resume_target,
    )
)
register_tenant_isolation(
    TenantIsolationCase(
        name="agent-run-abort-other-workspace",
        method="POST",
        path_template="/runs/{run_id}/abort",
        build_target=_tenant_b_run_abort_target,
    )
)
