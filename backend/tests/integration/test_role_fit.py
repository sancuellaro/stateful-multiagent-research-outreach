"""Integration tests for role-fit matching against verified evidence."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from multiagent_os.db.models import Evidence
from multiagent_os.db.session import tenant_session
from multiagent_os.knowledge.evidence_sync import sync_verified_evidence
from multiagent_os.knowledge.ingest_service import process_knowledge_ingest
from multiagent_os.knowledge.jd_validation import validate_job_requirements
from multiagent_os.knowledge.role_adaptation import (
    compute_role_fit_score,
    match_requirements,
)
from multiagent_os.knowledge.role_adaptation_schemas import JobRequirementsDraft, QuotedItem

pytestmark = pytest.mark.integration

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "role_fit"


async def _seed_verified_payment_evidence(isolation_fixtures) -> tuple[uuid.UUID, uuid.UUID]:
    from tests.factories import IsolationFixtures

    fixtures: IsolationFixtures = isolation_fixtures
    ws = fixtures.tenant_a.workspace_id
    evidence_id = uuid.uuid4()
    async with tenant_session(ws) as session:
        session.add(
            Evidence(
                id=evidence_id,
                workspace_id=ws,
                title="Payment APIs",
                organization="Acme",
                status="verified",
                source_quote="Built payment APIs in Python",
                summary="PostgreSQL backed payment APIs",
            )
        )
        await session.flush()
        ev = await session.get(Evidence, evidence_id)
        assert ev is not None
        ev.summary = (
            "5+ years Python experience building payment APIs with PostgreSQL "
            "and row level security."
        )
        doc = await sync_verified_evidence(session, workspace_id=ws, evidence=ev)
        await process_knowledge_ingest(session, workspace_id=ws, doc_id=doc.id)
    return ws, evidence_id


async def test_match_links_verified_evidence(isolation_fixtures) -> None:
    ws, evidence_id = await _seed_verified_payment_evidence(isolation_fixtures)
    jd = (_FIXTURES / "jd_backend.md").read_text(encoding="utf-8")
    requirements = validate_job_requirements(
        JobRequirementsDraft(
            title="Senior Backend Engineer",
            seniority_asked="Senior",
            must_have=[
                QuotedItem(
                    label="Python experience",
                    source_quote="5+ years Python experience",
                ),
                QuotedItem(
                    label="PostgreSQL RLS",
                    source_quote="PostgreSQL and row level security",
                ),
            ],
            nice_to_have=[],
            responsibilities=[],
        ),
        jd,
    )
    async with tenant_session(ws) as session:
        matrix = await match_requirements(
            session,
            workspace_id=ws,
            requirements=requirements,
        )
        score = compute_role_fit_score(matrix)
    python_row = next(row for row in matrix if "Python" in row.requirement)
    assert python_row.status in {"met", "partial"}
    assert evidence_id in python_row.evidence_ids
    assert score > 0.0
    async with tenant_session(ws) as session:
        row = await session.scalar(select(Evidence).where(Evidence.id == evidence_id))
        assert row is not None
        assert row.status == "verified"
