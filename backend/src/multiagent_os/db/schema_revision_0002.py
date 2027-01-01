"""Frozen ORM snapshot of the schema created by revision 20260325_0002.

Revision 0002 originally called ``Base.metadata.create_all()`` against live
models. Later model growth made a fresh ``alembic upgrade head`` create the
current schema up front, so subsequent revisions failed on duplicate columns
and tables. This snapshot keeps 0002 creating only the tables and columns that
existed at that revision.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from multiagent_os.db.base import NAMING_CONVENTION


class Revision0002Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


Base = Revision0002Base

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
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class Invite(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "invites"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class TaskQueue(Base, UUIDPrimaryKeyMixin):
    """Scheduling metadata only — no tenant payload columns."""

    __tablename__ = "task_queue"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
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
    __table_args__ = _tenant_table_args("job_sources")


class Job(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "jobs"
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    __table_args__ = (
        *_tenant_table_args("jobs"),
        ForeignKeyConstraint(
            ["workspace_id", "company_id"],
            ["companies.workspace_id", "companies.id"],
            name="fk_jobs_company_workspace",
        ),
    )


class Application(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "applications"
    job_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    __table_args__ = (
        *_tenant_table_args("applications"),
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
    )


class ApplicationEvent(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "application_events"
    application_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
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
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = _tenant_table_args("api_keys_encrypted")


class Quota(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "quotas"
    metric: Mapped[str] = mapped_column(String(64), nullable=False)
    limit_value: Mapped[int] = mapped_column(nullable=False)
    __table_args__ = _tenant_table_args("quotas")


class UsageEvent(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "usage_events"
    metric: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity: Mapped[int] = mapped_column(nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = _tenant_table_args("usage_events")


class Evidence(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "evidences"
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    __table_args__ = _tenant_table_args("evidences")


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


class KnowledgeDoc(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "knowledge_docs"
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    __table_args__ = _tenant_table_args("knowledge_docs")


class KnowledgeChunk(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "knowledge_chunks"
    knowledge_doc_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[Any | None] = mapped_column(Vector(1536), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = (
        *_tenant_table_args("knowledge_chunks"),
        ForeignKeyConstraint(
            ["workspace_id", "knowledge_doc_id"],
            ["knowledge_docs.workspace_id", "knowledge_docs.id"],
            name="fk_knowledge_chunks_doc_workspace",
        ),
    )


class AgentRun(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "agent_runs"
    graph_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    __table_args__ = _tenant_table_args("agent_runs")


class RunEvent(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "run_events"
    agent_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    __table_args__ = (
        *_tenant_table_args("run_events"),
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
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    __table_args__ = _tenant_table_args("approvals")


class OutreachDraft(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "outreach_drafts"
    subject: Mapped[str] = mapped_column(String(512), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = _tenant_table_args("outreach_drafts")


class CvVersion(Base, UUIDPrimaryKeyMixin, _TenantMixin, TimestampMixin):
    __tablename__ = "cv_versions"
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    __table_args__ = _tenant_table_args("cv_versions")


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
    __table_args__ = _tenant_table_args("eval_runs")


class EvalResult(Base, UUIDPrimaryKeyMixin, _TenantMixin):
    __tablename__ = "eval_results"
    eval_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    case_name: Mapped[str] = mapped_column(String(128), nullable=False)
    passed: Mapped[bool] = mapped_column(nullable=False)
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
    __table_args__ = _tenant_table_args("rate_limit_buckets")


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
