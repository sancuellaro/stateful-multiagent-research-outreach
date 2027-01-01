"""Test data factories (Postgres, admin connection)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from multiagent_os.auth.passwords import hash_password
from multiagent_os.db.models import (
    AgentRun,
    Application,
    Company,
    DocumentImport,
    Evidence,
    Job,
    KnowledgeDoc,
    Membership,
    User,
    Workspace,
)


@dataclass(frozen=True)
class TenantFixture:
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    password: str
    role: str


@dataclass(frozen=True)
class IsolationFixtures:
    tenant_a: TenantFixture
    tenant_b: TenantFixture
    admin: TenantFixture
    tenant_b_import_id: uuid.UUID
    tenant_b_evidence_id: uuid.UUID
    tenant_b_knowledge_doc_id: uuid.UUID
    tenant_b_job_id: uuid.UUID
    tenant_b_application_id: uuid.UUID
    tenant_b_run_id: uuid.UUID


async def create_workspace_user(
    admin_engine: AsyncEngine,
    *,
    label: str,
    role: str = "user",
    password: str = "Correct-Horse-123",
) -> TenantFixture:
    workspace_id = uuid.uuid4()
    user_id = uuid.uuid4()
    email = f"{label}-{workspace_id.hex[:8]}@example.com"
    slug = f"ws-{label}-{workspace_id.hex[:8]}"

    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(Workspace(id=workspace_id, name=f"{label} workspace", slug=slug))
        session.add(
            User(
                id=user_id,
                email=email,
                password_hash=hash_password(password),
                role=role,
                status="active",
            )
        )
        await session.flush()
        session.add(
            Membership(
                user_id=user_id,
                workspace_id=workspace_id,
                member_role="owner",
            )
        )

    return TenantFixture(
        workspace_id=workspace_id,
        user_id=user_id,
        email=email,
        password=password,
        role=role,
    )


async def _seed_tenant_b_import(
    admin_engine: AsyncEngine,
    *,
    workspace_id: uuid.UUID,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    import_id = uuid.uuid4()
    evidence_id = uuid.uuid4()
    knowledge_doc_id = uuid.uuid4()
    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(
            DocumentImport(
                id=import_id,
                workspace_id=workspace_id,
                filename="tenant-b-cv.md",
                media_type="text/markdown",
                byte_size=4,
                status="completed",
                file_bytes=b"body",
                parsed_text="tenant b cv",
            )
        )
        await session.flush()
        session.add(
            Evidence(
                id=evidence_id,
                workspace_id=workspace_id,
                document_import_id=import_id,
                title="Role B",
                organization="Org B",
                status="draft",
                source_quote="tenant b cv",
                page=1,
            )
        )
        session.add(
            KnowledgeDoc(
                id=knowledge_doc_id,
                workspace_id=workspace_id,
                title="Tenant B notes",
                body_text="private",
                source_type="pasted_text",
                source_format="text",
                ingestion_status="completed",
            )
        )
    return import_id, evidence_id, knowledge_doc_id


async def _seed_tenant_b_application(
    admin_engine: AsyncEngine,
    *,
    workspace_id: uuid.UUID,
) -> tuple[uuid.UUID, uuid.UUID]:
    company_id = uuid.uuid4()
    job_id = uuid.uuid4()
    application_id = uuid.uuid4()
    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(Company(id=company_id, workspace_id=workspace_id, name="Tenant B Corp"))
        await session.flush()
        session.add(
            Job(
                id=job_id,
                workspace_id=workspace_id,
                company_id=company_id,
                company_name="Tenant B Corp",
                title="Private role",
            ),
        )
        await session.flush()
        session.add(
            Application(
                id=application_id,
                workspace_id=workspace_id,
                job_id=job_id,
                company_id=company_id,
                status="saved",
                version=1,
            ),
        )
    return job_id, application_id


async def _seed_tenant_b_run(
    admin_engine: AsyncEngine,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
) -> uuid.UUID:
    run_id = uuid.uuid4()
    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(
            AgentRun(
                id=run_id,
                workspace_id=workspace_id,
                graph_name="research_pipeline",
                status="pending",
                user_id=user_id,
            ),
        )
    return run_id


async def build_isolation_fixtures(admin_engine: AsyncEngine) -> IsolationFixtures:
    tenant_a = await create_workspace_user(admin_engine, label="tenant-a")
    tenant_b = await create_workspace_user(admin_engine, label="tenant-b")
    admin = await create_workspace_user(admin_engine, label="admin", role="admin")
    import_id, evidence_id, knowledge_doc_id = await _seed_tenant_b_import(
        admin_engine,
        workspace_id=tenant_b.workspace_id,
    )
    job_id, application_id = await _seed_tenant_b_application(
        admin_engine,
        workspace_id=tenant_b.workspace_id,
    )
    run_id = await _seed_tenant_b_run(
        admin_engine,
        workspace_id=tenant_b.workspace_id,
        user_id=tenant_b.user_id,
    )
    return IsolationFixtures(
        tenant_a=tenant_a,
        tenant_b=tenant_b,
        admin=admin,
        tenant_b_import_id=import_id,
        tenant_b_evidence_id=evidence_id,
        tenant_b_knowledge_doc_id=knowledge_doc_id,
        tenant_b_job_id=job_id,
        tenant_b_application_id=application_id,
        tenant_b_run_id=run_id,
    )
