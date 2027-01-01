"""Integration tests for CV import → draft evidences pipeline."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from tests.csrf_helpers import csrf_header_from_client

from multiagent_os.api.app import create_app
from multiagent_os.auth.csrf import CSRF_COOKIE_NAME, CSRF_HEADER_NAME
from multiagent_os.core.config import get_settings
from multiagent_os.db.models import DocumentImport, Evidence
from multiagent_os.db.session import reset_engine_cache, tenant_session
from multiagent_os.knowledge.import_service import process_document_import

pytestmark = pytest.mark.integration

_ORIGIN = {"Origin": "http://localhost:3000"}
_CV_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "cv" / "synthetic_cv.md"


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
def client() -> TestClient:
    get_settings.cache_clear()
    reset_engine_cache()
    return TestClient(create_app())


async def test_import_pipeline_creates_only_draft_evidences(
    admin_engine: AsyncEngine,
    isolation_fixtures,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    raw = _CV_FIXTURE.read_bytes()
    import_id = uuid.uuid4()

    async with AsyncSession(admin_engine) as session, session.begin():
        row = DocumentImport(
            id=import_id,
            workspace_id=fixtures.tenant_a.workspace_id,
            filename="synthetic_cv.md",
            media_type="text/markdown",
            byte_size=len(raw),
            status="pending",
            file_bytes=raw,
            created_by_user_id=fixtures.tenant_a.user_id,
        )
        session.add(row)

    async with tenant_session(fixtures.tenant_a.workspace_id) as session:
        stats = await process_document_import(
            session,
            workspace_id=fixtures.tenant_a.workspace_id,
            import_id=import_id,
        )
        rows = (
            await session.scalars(
                select(Evidence).where(
                    Evidence.workspace_id == fixtures.tenant_a.workspace_id,
                    Evidence.document_import_id == import_id,
                )
            )
        ).all()

    assert stats.created >= 1
    assert rows
    assert all(row.status == "draft" for row in rows)
    assert all(row.status != "verified" for row in rows)
    assert any("number_not_in_quote" in (row.validation_flags or []) for row in rows)


def test_import_http_upload_and_review(
    client: TestClient,
    isolation_fixtures,
) -> None:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    _login(client, fixtures.tenant_a.email, fixtures.tenant_a.password)

    files = {"file": ("synthetic_cv.md", _CV_FIXTURE.read_bytes(), "text/markdown")}
    response = client.post("/imports", files=files, headers=csrf_header_from_client(client))
    assert response.status_code == 200, response.text
    import_id = response.json()["id"]

    import asyncio

    async def _process() -> None:
        async with tenant_session(fixtures.tenant_a.workspace_id) as session:
            await process_document_import(
                session,
                workspace_id=fixtures.tenant_a.workspace_id,
                import_id=uuid.UUID(import_id),
            )

    asyncio.run(_process())

    listed = client.get(f"/imports/{import_id}", headers=_ORIGIN)
    assert listed.status_code == 200
    assert listed.json()["status"] == "completed"

    evidences = client.get(f"/imports/{import_id}/evidences", headers=_ORIGIN).json()
    assert evidences
    evidence_id = evidences[0]["id"]
    assert evidences[0]["status"] == "draft"

    accept = client.post(
        f"/evidences/{evidence_id}/review",
        json={"action": "accept"},
        headers=csrf_header_from_client(client),
    )
    assert accept.status_code == 200
    assert accept.json()["status"] == "accepted"
    assert accept.json()["status"] != "verified"
