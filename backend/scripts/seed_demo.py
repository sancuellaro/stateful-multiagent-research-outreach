#!/usr/bin/env python
"""Idempotent fictional demo data for the local admin workspace."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from dotenv import load_dotenv

_REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_REPO_ROOT / ".env", override=True)

if os.environ.get("POSTGRES_HOST") == "db":
    os.environ["POSTGRES_HOST"] = "127.0.0.1"
    user = os.environ["POSTGRES_APP_USER"]
    pwd = os.environ["DB_APP_PASSWORD"]
    host = os.environ["POSTGRES_HOST"]
    port = os.environ["POSTGRES_PORT"]
    db = os.environ["POSTGRES_DB"]
    os.environ["DATABASE_URL"] = f"postgresql+psycopg://{user}:{pwd}@{host}:{port}/{db}"

from sqlalchemy import select, text

from multiagent_os.applications.service import create_application
from multiagent_os.core.config import get_settings
from multiagent_os.db.models import (
    Application,
    Approval,
    DocumentImport,
    Evidence,
    EvidenceSkill,
    Job,
    JobOpportunityScore,
    KnowledgeDoc,
    Membership,
    User,
)
from multiagent_os.db.rls import TENANT_CONTEXT_SETTING
from multiagent_os.db.session import get_sessionmaker, reset_engine_cache
from multiagent_os.discovery.service import ingest_job_manual
from multiagent_os.db.session import tenant_session
from multiagent_os.knowledge.docs_service import create_text_doc
from multiagent_os.knowledge.ingest_service import process_knowledge_ingest
from multiagent_os.opportunities.schemas import RankingPreferences
from multiagent_os.opportunities.scoring import rank_workspace_opportunities

_IMPORT_NAME = "demo-portfolio-nimbus.md"
_EVIDENCE = (
    (
        "Python reporting pipelines",
        "Northline Analytics",
        "Built batch Python pipelines that published weekly SQL dashboards for operations leads.",
        ("Python", "SQL"),
    ),
    (
        "PostgreSQL service ownership",
        "Harbor Ledger",
        "Owned a PostgreSQL-backed API, including migrations, indexes, and on-call fixes.",
        ("PostgreSQL", "FastAPI"),
    ),
    (
        "Human review for outbound drafts",
        "Fieldnote Studio",
        "Shipped an internal review queue so generated drafts stayed unpublished until a person approved them.",
        ("LangGraph", "Review"),
    ),
)
_JOBS = (
    (
        "Platform Engineer",
        "Nimbus Analytics",
        "Remote role building Python services, SQL reporting, and PostgreSQL APIs for a fictional analytics team.",
    ),
    (
        "Backend Engineer",
        "Cedar Relay",
        "Design FastAPI endpoints, write SQL, and keep tenant data isolated in PostgreSQL.",
    ),
    (
        "Applied AI Engineer",
        "Lumen Forge",
        "Build LangGraph workflows that draft outreach and stop for human approval before anything is sent.",
    ),
)
_DOCS = (
    (
        "Nimbus Analytics public brief",
        "Nimbus Analytics is a fictional company. It sells reporting tools and hires platform engineers who know Python and SQL.",
    ),
    (
        "Interview notes: evidence rules",
        "Only verified evidence may appear in outreach drafts. Unverified claims stay out of the approval queue.",
    ),
)


async def _workspace_for_admin() -> tuple[uuid.UUID, uuid.UUID]:
    settings = get_settings()
    email = settings.seed_admin_email.strip().lower()
    factory = get_sessionmaker()
    async with factory() as session:
        user = await session.scalar(select(User).where(User.email == email))
        if user is None:
            raise SystemExit("Run make seed before make seed-demo")
        membership = await session.scalar(select(Membership).where(Membership.user_id == user.id))
        if membership is None:
            raise SystemExit("Admin user has no workspace membership")
        return user.id, membership.workspace_id


async def _seed_rows(user_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
    factory = get_sessionmaker()
    async with factory() as session, session.begin():
        await session.execute(
            text("SELECT set_config(:key, :value, true)"),
            {"key": TENANT_CONTEXT_SETTING, "value": str(workspace_id)},
        )
        existing_import = await session.scalar(
            select(DocumentImport).where(
                DocumentImport.workspace_id == workspace_id,
                DocumentImport.filename == _IMPORT_NAME,
            )
        )
        if existing_import is None:
            imported = DocumentImport(
                workspace_id=workspace_id,
                filename=_IMPORT_NAME,
                media_type="text/markdown",
                byte_size=128,
                status="completed",
                page_count=1,
                parsed_text="Fictional portfolio notes for the local demo.",
                file_bytes=b"Fictional portfolio notes for the local demo.",
                created_by_user_id=user_id,
            )
            session.add(imported)
            await session.flush()
            for title, org, summary, skills in _EVIDENCE:
                evidence = Evidence(
                    workspace_id=workspace_id,
                    document_import_id=imported.id,
                    title=title,
                    organization=org,
                    status="verified",
                    source_quote=f"Portfolio note: {summary}",
                    summary=summary,
                )
                session.add(evidence)
                await session.flush()
                for skill in skills:
                    session.add(
                        EvidenceSkill(
                            workspace_id=workspace_id,
                            evidence_id=evidence.id,
                            skill_name=skill,
                        )
                    )

        for row in (
            await session.scalars(
                select(Evidence).where(
                    Evidence.workspace_id == workspace_id,
                    Evidence.title.in_([item[0] for item in _EVIDENCE]),
                )
            )
        ).all():
            if row.summary and (not row.source_quote or row.source_quote == row.summary):
                row.source_quote = f"Portfolio note: {row.summary}"

        for title, company, description in _JOBS:
            found = await session.scalar(
                select(Job).where(
                    Job.workspace_id == workspace_id,
                    Job.title == title,
                    Job.company_name == company,
                )
            )
            if found is None:
                await ingest_job_manual(
                    session,
                    workspace_id=workspace_id,
                    title=title,
                    description_text=description,
                    apply_url=None,
                    company_name=company,
                    page_url=None,
                )

        for title, body in _DOCS:
            found_doc = await session.scalar(
                select(KnowledgeDoc).where(
                    KnowledgeDoc.workspace_id == workspace_id,
                    KnowledgeDoc.title == title,
                )
            )
            if found_doc is None:
                await create_text_doc(
                    session,
                    workspace_id=workspace_id,
                    title=title,
                    body=body,
                )

        from multiagent_os.db.models import JobSource

        watchlists = (
            await session.scalars(select(JobSource).where(JobSource.workspace_id == workspace_id))
        ).all()
        for watchlist in watchlists:
            watchlist.enabled = False

        demo_companies = {company for _title, company, _description in _JOBS}
        stale_jobs = (
            await session.scalars(
                select(Job).where(
                    Job.workspace_id == workspace_id,
                    Job.closed_at.is_(None),
                )
            )
        ).all()
        now = datetime.now(UTC)
        for job in stale_jobs:
            if job.company_name not in demo_companies:
                job.closed_at = now

        await rank_workspace_opportunities(
            session,
            workspace_id=workspace_id,
            preferences=RankingPreferences(role_keywords=["Python", "SQL", "PostgreSQL"]),
            user_id=user_id,
            run_role_fit=False,
        )

        evidence_rows = (
            await session.scalars(
                select(Evidence).where(
                    Evidence.workspace_id == workspace_id,
                    Evidence.status == "verified",
                )
            )
        ).all()
        evidence_ids = [str(row.id) for row in evidence_rows]
        scores = (
            await session.scalars(
                select(JobOpportunityScore).where(JobOpportunityScore.workspace_id == workspace_id)
            )
        ).all()
        for score in scores:
            score.role_fit_score = 78
            score.role_fit_matrix = [
                {
                    "requirement": "Python services",
                    "category": "must_have",
                    "status": "met",
                    "evidence_ids": evidence_ids[:1],
                    "rationale": "Verified Python reporting work is in the evidence vault.",
                },
                {
                    "requirement": "PostgreSQL",
                    "category": "must_have",
                    "status": "met",
                    "evidence_ids": evidence_ids[1:2],
                    "rationale": "Verified PostgreSQL service ownership is in the evidence vault.",
                },
                {
                    "requirement": "Public cloud certification",
                    "category": "nice_to_have",
                    "status": "gap",
                    "evidence_ids": [],
                    "rationale": "No verified certification is stored for this workspace.",
                },
            ]

        brief_title = "Study brief: Platform Engineer"
        existing_brief = await session.scalar(
            select(KnowledgeDoc).where(
                KnowledgeDoc.workspace_id == workspace_id,
                KnowledgeDoc.title == brief_title,
            )
        )
        if existing_brief is not None:
            existing_brief.ingestion_status = "completed"
        else:
            session.add(
                KnowledgeDoc(
                    workspace_id=workspace_id,
                    title=brief_title,
                    body_text=json.dumps(
                        {
                            "opportunity_title": "Platform Engineer practice set",
                            "interview_questions": [
                                "Walk through a Python pipeline you verified.",
                                "How do you keep tenant data isolated in PostgreSQL?",
                                "Where should a human approve an outreach draft?",
                            ],
                        }
                    ),
                    source_type="study_brief",
                    source_format="text",
                    ingestion_status="completed",
                )
            )

        weak_title = "Practice note: tenant isolation"
        existing_weak = await session.scalar(
            select(KnowledgeDoc).where(
                KnowledgeDoc.workspace_id == workspace_id,
                KnowledgeDoc.title == weak_title,
            )
        )
        if existing_weak is None:
            session.add(
                KnowledgeDoc(
                    workspace_id=workspace_id,
                    title=weak_title,
                    body_text=json.dumps(
                        {
                            "session_id": "demo-practice-platform",
                            "opportunity_title": "Platform Engineer mock session",
                            "topic": "Explain how workspace_id is enforced before a query runs.",
                        }
                    ),
                    source_type="weak_spot",
                    source_format="text",
                    ingestion_status="completed",
                )
            )

        jobs = (
            await session.scalars(
                select(Job).where(
                    Job.workspace_id == workspace_id,
                    Job.company_name.in_(["Nimbus Analytics", "Cedar Relay"]),
                )
            )
        ).all()
        for index, job in enumerate(jobs):
            existing_app = await session.scalar(
                select(Application).where(
                    Application.workspace_id == workspace_id,
                    Application.job_id == job.id,
                )
            )
            if existing_app is None:
                app = await create_application(
                    session,
                    workspace_id=workspace_id,
                    user_id=user_id,
                    job_id=job.id,
                )
            else:
                app = existing_app
            if index == 0:
                app.status = "applied"
                app.next_action = "Follow up with the hiring manager"
                app.due_at = datetime.now(UTC) + timedelta(days=2)
                app.follow_ups = [
                    {
                        "id": "demo-follow-up",
                        "action": "Send a short follow-up after the first review",
                        "due_at": (datetime.now(UTC) + timedelta(days=2)).isoformat(),
                    }
                ]
            elif app.status == "saved":
                app.status = "ready"

        pending_approvals = (
            await session.scalars(
                select(Approval).where(
                    Approval.workspace_id == workspace_id,
                    Approval.status == "pending",
                )
            )
        ).all()
        for approval in pending_approvals:
            body = str((approval.artifact_json or {}).get("body") or "")
            if body == "Pending outreach draft":
                approval.status = "rejected"


def _ensure_pending_approval() -> None:
    settings = get_settings()
    api = os.environ.get("SMOKE_API_URL", "http://127.0.0.1:8000")
    origin = os.environ.get("APP_ORIGIN", "http://localhost:3000")
    with httpx.Client(base_url=api, timeout=30.0) as client:
        client.cookies.set("csrf_token", "bootstrap-csrf")
        login = client.post(
            "/auth/login",
            json={
                "email": settings.seed_admin_email,
                "password": settings.seed_admin_password,
            },
            headers={"Origin": origin, "X-CSRF-Token": "bootstrap-csrf"},
        )
        if login.status_code != 200:
            raise SystemExit(f"demo login failed: {login.status_code}")
        queue = client.get("/approvals/queue")
        queue.raise_for_status()
        pending = queue.json()
        if pending and all(
            "verified project evidence" in str(item.get("preview") or "") for item in pending
        ):
            return
        token = [c.value for c in client.cookies.jar if c.name == "csrf_token"][-1]
        created = client.post(
            "/runs",
            json={
                "graph_name": "research_pipeline",
                "input": {
                    "company_name": "Northwind Labs",
                    "job_description_text": (
                        "Platform engineer for Northwind Labs. Must know Python, SQL, and PostgreSQL."
                    ),
                    "user_urls": ["https://example.com/"],
                },
            },
            headers={"Origin": origin, "X-CSRF-Token": token},
        )
        if created.status_code != 200:
            raise SystemExit(f"demo run failed: {created.status_code}")
        run_id = created.json()["id"]
        for _ in range(60):
            row = client.get(f"/runs/{run_id}")
            row.raise_for_status()
            if row.json()["status"] == "waiting_approval":
                return
            time.sleep(1)
        raise SystemExit("demo run did not reach human approval")


async def _ingest_pending_docs(workspace_id: uuid.UUID) -> None:
    factory = get_sessionmaker()
    async with factory() as session:
        rows = (
            await session.scalars(
                select(KnowledgeDoc).where(
                    KnowledgeDoc.workspace_id == workspace_id,
                    KnowledgeDoc.ingestion_status != "completed",
                )
            )
        ).all()
        doc_ids = [row.id for row in rows]
    for doc_id in doc_ids:
        async with tenant_session(workspace_id) as session:
            await process_knowledge_ingest(
                session,
                workspace_id=workspace_id,
                doc_id=doc_id,
            )


async def _run() -> None:
    get_settings.cache_clear()
    reset_engine_cache()
    user_id, workspace_id = await _workspace_for_admin()
    await _seed_rows(user_id, workspace_id)
    await _ingest_pending_docs(workspace_id)
    _ensure_pending_approval()
    print("Demo workspace is ready with fictional evidence, docs, opportunities, and one pending approval")


def main() -> None:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_run())


if __name__ == "__main__":
    main()
