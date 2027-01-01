"""ORM models for the multi-tenant schema."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from multiagent_os.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

# --- System tables (no RLS) ---


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")


class Workspace(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "workspaces"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    managed_credits_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    managed_credits_balance_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6),
        nullable=False,
        default=Decimal("0"),
    )
    managed_credits_reserved_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6),
        nullable=False,
        default=Decimal("0"),
    )


class Membership(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "memberships"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    member_role: Mapped[str] = mapped_column(String(32), nullable=False, default="member")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("user_id", "workspace_id", name="uq_memberships_user_workspace"),
        Index("ix_memberships_workspace_id", "workspace_id"),
    )


class RefreshToken(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replaced_by_token_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("refresh_tokens.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class Invite(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "invites"

    invite_kind: Mapped[str] = mapped_column(String(32), nullable=False, default="signup")
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
    )
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class WorkerHeartbeat(Base):
    """System table: background worker liveness (no RLS)."""

    __tablename__ = "worker_heartbeats"

    worker_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TaskQueue(Base, UUIDPrimaryKeyMixin):
    """Scheduling metadata only — no tenant payload columns."""

    __tablename__ = "task_queue"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(nullable=False, default=5)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(512), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


# --- Tenant-owned tables (RLS) ---


class _TenantMixin:
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )


def _tenant_table_args(name: str) -> tuple[Any, ...]:
    return (UniqueConstraint("workspace_id", "id", name=f"uq_{name}_workspace_id"),)


class Company(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "companies"
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    __table_args__ = _tenant_table_args("companies")


class JobSource(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "job_sources"
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="greenhouse")
    board_token: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    keywords: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    remote_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    region_filter: Mapped[str | None] = mapped_column(String(128), nullable=True)
    lever_region: Mapped[str] = mapped_column(String(8), nullable=False, default="us")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_refresh_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = _tenant_table_args("job_sources")


class Job(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "jobs"
    job_source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    location: Mapped[str | None] = mapped_column(String(512), nullable=True)
    apply_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    description_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_remote: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    salary_min: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    salary_max: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    salary_currency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    raw_payload_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    canonical_apply_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    dedup_fingerprint: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    duplicate_of_job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    __table_args__ = (
        *_tenant_table_args("jobs"),
        UniqueConstraint(
            "workspace_id",
            "job_source_id",
            "external_id",
            name="uq_jobs_workspace_source_external",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "company_id"],
            ["companies.workspace_id", "companies.id"],
            name="fk_jobs_company_workspace",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "job_source_id"],
            ["job_sources.workspace_id", "job_sources.id"],
            name="fk_jobs_source_workspace",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "duplicate_of_job_id"],
            ["jobs.workspace_id", "jobs.id"],
            name="fk_jobs_duplicate_of_workspace",
        ),
    )


class JobOpportunityScore(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "job_opportunity_scores"

    job_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    prefilter_score: Mapped[float] = mapped_column(Numeric(6, 2), nullable=False, default=0)
    prefilter_reasons: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    attention_rank: Mapped[int | None] = mapped_column(nullable=True)
    role_fit_score: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    score_breakdown: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    role_fit_matrix: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    scorer_version: Mapped[str] = mapped_column(String(32), nullable=False)
    scored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    stale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    evidence_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    __table_args__ = (
        *_tenant_table_args("job_opportunity_scores"),
        UniqueConstraint("workspace_id", "job_id", name="uq_job_opportunity_scores_job"),
        ForeignKeyConstraint(
            ["workspace_id", "job_id"],
            ["jobs.workspace_id", "jobs.id"],
            name="fk_job_opportunity_scores_job_workspace",
        ),
    )


class Application(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "applications"
    job_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="saved")
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    approved_cv_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    user_notes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    contacts: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    next_action: Mapped[str | None] = mapped_column(String(512), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    follow_ups: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    __table_args__ = (
        *_tenant_table_args("applications"),
        UniqueConstraint("workspace_id", "job_id", name="uq_applications_workspace_job"),
        ForeignKeyConstraint(
            ["workspace_id", "job_id"],
            ["jobs.workspace_id", "jobs.id"],
            name="fk_applications_job_workspace",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "company_id"],
            ["companies.workspace_id", "companies.id"],
            name="fk_applications_company_workspace",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "approved_cv_version_id"],
            ["cv_versions.workspace_id", "cv_versions.id"],
            name="fk_applications_approved_cv_workspace",
        ),
    )


class ApplicationEvent(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "application_events"
    application_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = (
        *_tenant_table_args("application_events"),
        ForeignKeyConstraint(
            ["workspace_id", "application_id"],
            ["applications.workspace_id", "applications.id"],
            name="fk_application_events_app_workspace",
        ),
    )


class ApiKeyEncrypted(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "api_keys_encrypted"
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    last4: Mapped[str] = mapped_column(String(4), nullable=False)
    nonce: Mapped[str] = mapped_column(Text, nullable=False)
    key_version: Mapped[int] = mapped_column(nullable=False, default=1)
    ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        *_tenant_table_args("api_keys_encrypted"),
        UniqueConstraint("workspace_id", "provider", name="uq_api_keys_workspace_provider"),
    )


class Quota(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "quotas"
    metric: Mapped[str] = mapped_column(String(64), nullable=False)
    limit_value: Mapped[int] = mapped_column(nullable=False)
    __table_args__ = _tenant_table_args("quotas")


class UsageEvent(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "usage_events"
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    node: Mapped[str | None] = mapped_column(String(128), nullable=True)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    input_tokens: Mapped[int] = mapped_column(nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(nullable=False, default=0)
    latency_ms: Mapped[int | None] = mapped_column(nullable=True)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False, default=Decimal("0"))
    key_source: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = _tenant_table_args("usage_events")


class DocumentImport(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "document_imports"
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    media_type: Mapped[str] = mapped_column(String(128), nullable=False)
    byte_size: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    page_count: Mapped[int | None] = mapped_column(nullable=True)
    parsed_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_bytes: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    result_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    __table_args__ = _tenant_table_args("document_imports")


class Evidence(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "evidences"
    document_import_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    organization: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    source_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    page: Mapped[int | None] = mapped_column(nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    validation_flags: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    __table_args__ = (
        *_tenant_table_args("evidences"),
        ForeignKeyConstraint(
            ["workspace_id", "document_import_id"],
            ["document_imports.workspace_id", "document_imports.id"],
            name="fk_evidences_import_workspace",
        ),
    )


class EvidenceSkill(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "evidence_skills"
    evidence_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    skill_name: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = (
        *_tenant_table_args("evidence_skills"),
        ForeignKeyConstraint(
            ["workspace_id", "evidence_id"],
            ["evidences.workspace_id", "evidences.id"],
            name="fk_evidence_skills_evidence_workspace",
        ),
    )


class CompanyResearchCache(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "company_research_cache"

    cache_key: Mapped[str] = mapped_column(String(64), nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    urls_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    brief_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = (
        *_tenant_table_args("company_research_cache"),
        UniqueConstraint("workspace_id", "cache_key", name="uq_company_research_cache_key"),
    )


class KnowledgeDoc(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "knowledge_docs"
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="pasted_text")
    source_format: Mapped[str] = mapped_column(String(32), nullable=False, default="markdown")
    source_ref_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    ingestion_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    last_ingested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    __table_args__ = _tenant_table_args("knowledge_docs")


class KnowledgeChunk(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "knowledge_chunks"
    knowledge_doc_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    chunk_index: Mapped[int] = mapped_column(nullable=False, default=0)
    chunk_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default="{}",
    )
    embedding: Mapped[Any | None] = mapped_column(Vector(1536), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = (
        *_tenant_table_args("knowledge_chunks"),
        UniqueConstraint(
            "workspace_id",
            "knowledge_doc_id",
            "content_hash",
            name="uq_knowledge_chunks_doc_hash",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "knowledge_doc_id"],
            ["knowledge_docs.workspace_id", "knowledge_docs.id"],
            ondelete="CASCADE",
            name="fk_knowledge_chunks_doc_workspace",
        ),
    )


class AgentRun(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "agent_runs"
    graph_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    input_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    lease_holder: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[str | None] = mapped_column(String(512), nullable=True)
    langfuse_trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    __table_args__ = _tenant_table_args("agent_runs")


class RunEvent(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "run_events"
    agent_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    seq: Mapped[int] = mapped_column(nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    node: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = (
        *_tenant_table_args("run_events"),
        UniqueConstraint(
            "workspace_id",
            "agent_run_id",
            "seq",
            name="uq_run_events_run_seq",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "agent_run_id"],
            ["agent_runs.workspace_id", "agent_runs.id"],
            name="fk_run_events_run_workspace",
        ),
    )


class Approval(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "approvals"
    subject_type: Mapped[str] = mapped_column(String(64), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    artifact_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    artifact_version: Mapped[int] = mapped_column(nullable=False, default=1)
    content_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    artifact_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    decision_idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    resume_payload_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    __table_args__ = (
        *_tenant_table_args("approvals"),
        UniqueConstraint(
            "workspace_id",
            "idempotency_key",
            name="uq_approvals_workspace_idempotency",
        ),
        UniqueConstraint(
            "workspace_id",
            "decision_idempotency_key",
            name="uq_approvals_workspace_decision_idempotency",
        ),
    )


class OutreachDraft(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "outreach_drafts"
    subject: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="email")
    recipient_type: Mapped[str] = mapped_column(String(32), nullable=False, default="recruiter")
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    spanish_formality: Mapped[str | None] = mapped_column(String(8), nullable=True)
    claims: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    follow_up_day: Mapped[int] = mapped_column(nullable=False, default=0)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    __table_args__ = _tenant_table_args("outreach_drafts")


class CvVersion(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "cv_versions"
    label: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    parent_version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    document_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    verifier_report_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    prompt_versions_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    model_versions_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    approval_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    pdf_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    __table_args__ = (
        *_tenant_table_args("cv_versions"),
        ForeignKeyConstraint(
            ["workspace_id", "parent_version_id"],
            ["cv_versions.workspace_id", "cv_versions.id"],
            name="fk_cv_versions_parent_workspace",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "job_id"],
            ["jobs.workspace_id", "jobs.id"],
            name="fk_cv_versions_job_workspace",
        ),
        ForeignKeyConstraint(
            ["workspace_id", "approval_id"],
            ["approvals.workspace_id", "approvals.id"],
            name="fk_cv_versions_approval_workspace",
        ),
    )


class InterviewSession(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "interview_sessions"
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    __table_args__ = _tenant_table_args("interview_sessions")


class InterviewTurn(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "interview_turns"
    session_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = (
        *_tenant_table_args("interview_turns"),
        ForeignKeyConstraint(
            ["workspace_id", "session_id"],
            ["interview_sessions.workspace_id", "interview_sessions.id"],
            name="fk_interview_turns_session_workspace",
        ),
    )


class PromptVersion(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "prompt_versions"
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = _tenant_table_args("prompt_versions")


class EvalRun(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "eval_runs"
    suite_name: Mapped[str] = mapped_column(String(128), nullable=False)
    mode: Mapped[str | None] = mapped_column(String(16), nullable=True)
    dataset_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    measurement_kind: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rubric_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    judge_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    metrics_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    passed: Mapped[bool | None] = mapped_column(nullable=True)
    __table_args__ = _tenant_table_args("eval_runs")


class EvalResult(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "eval_results"
    eval_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    case_name: Mapped[str] = mapped_column(String(128), nullable=False)
    passed: Mapped[bool] = mapped_column(nullable=False)
    details_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = (
        *_tenant_table_args("eval_results"),
        ForeignKeyConstraint(
            ["workspace_id", "eval_run_id"],
            ["eval_runs.workspace_id", "eval_runs.id"],
            name="fk_eval_results_run_workspace",
        ),
    )


class FeatureFlag(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "feature_flags"
    flag_key: Mapped[str] = mapped_column(String(128), nullable=False)
    enabled: Mapped[bool] = mapped_column(nullable=False, default=False)
    __table_args__ = _tenant_table_args("feature_flags")


class RateLimitBucket(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "rate_limit_buckets"
    bucket_key: Mapped[str] = mapped_column(String(128), nullable=False)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    count: Mapped[int] = mapped_column(nullable=False, default=0)
    __table_args__ = (
        *_tenant_table_args("rate_limit_buckets"),
        UniqueConstraint(
            "workspace_id",
            "bucket_key",
            name="uq_rate_limit_buckets_workspace_bucket",
        ),
    )


class AuditLog(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    """Append-only tenant audit trail."""

    __tablename__ = "audit_logs"
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = _tenant_table_args("audit_logs")
