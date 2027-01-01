"""Database operations invoked from Alembic migrations (roles, RLS, grants)."""

from __future__ import annotations

import os

from sqlalchemy import text
from sqlalchemy.engine import Connection

from multiagent_os.db.base import Base
from multiagent_os.db.rls import (
    AUDIT_IMMUTABLE_FUNCTION_SQL,
    AUDIT_IMMUTABLE_TRIGGER_SQL,
    RLS_WORKSPACE_IS_ID_TABLES,
    workspace_id_policy_sql,
    workspace_row_policy_sql,
)
from multiagent_os.db.schema_revision_0002 import Revision0002Base

# Tables and RLS coverage as of revision 20260325_0002. Later revisions add
# columns/tables and must enable RLS on the new tenant tables themselves.
REVISION_0002_RLS_WORKSPACE_ID_COLUMN_TABLES: frozenset[str] = frozenset(
    {
        "companies",
        "job_sources",
        "jobs",
        "applications",
        "application_events",
        "api_keys_encrypted",
        "quotas",
        "usage_events",
        "evidences",
        "evidence_skills",
        "knowledge_docs",
        "knowledge_chunks",
        "agent_runs",
        "run_events",
        "approvals",
        "outreach_drafts",
        "cv_versions",
        "interview_sessions",
        "interview_turns",
        "prompt_versions",
        "eval_runs",
        "eval_results",
        "feature_flags",
        "rate_limit_buckets",
        "audit_logs",
    }
)


def create_schema(bind: Connection) -> None:
    """Create the revision-0002 schema (not live models)."""
    Revision0002Base.metadata.create_all(bind)


def drop_schema(bind: Connection) -> None:
    Base.metadata.drop_all(bind)


def ensure_database_roles(bind: Connection) -> None:
    app_user = os.environ["POSTGRES_APP_USER"]
    admin_user = os.environ.get("MULTIAGENT_ADMIN_DB_USER", "multiagent_admin")
    admin_password = os.environ.get("MULTIAGENT_ADMIN_DB_PASSWORD", os.environ["DB_APP_PASSWORD"])
    escaped = admin_password.replace("'", "''")

    bind.execute(text(f"ALTER ROLE {app_user} NOSUPERUSER NOBYPASSRLS"))
    bind.execute(
        text(
            f"""
            DO $$
            BEGIN
              IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{admin_user}') THEN
                CREATE ROLE {admin_user} LOGIN PASSWORD '{escaped}' BYPASSRLS NOSUPERUSER;
              ELSE
                ALTER ROLE {admin_user} BYPASSRLS NOSUPERUSER LOGIN PASSWORD '{escaped}';
              END IF;
            END
            $$;
            """
        )
    )


def enable_workspace_id_rls(bind: Connection, table: str) -> None:
    bind.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
    bind.execute(text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
    bind.execute(text(f"DROP POLICY IF EXISTS workspace_isolation ON {table}"))
    bind.execute(text(workspace_id_policy_sql(table)))


def grant_table_privileges(bind: Connection, table: str) -> None:
    app_user = os.environ["POSTGRES_APP_USER"]
    admin_user = os.environ.get("MULTIAGENT_ADMIN_DB_USER", "multiagent_admin")
    for role in (app_user, admin_user):
        bind.execute(text(f'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE "{table}" TO "{role}"'))


def apply_row_level_security(bind: Connection) -> None:
    """Enable RLS for revision-0002 tenant tables only."""
    for table in sorted(RLS_WORKSPACE_IS_ID_TABLES):
        bind.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        bind.execute(text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        bind.execute(text(f"DROP POLICY IF EXISTS workspace_isolation ON {table}"))
        bind.execute(text(workspace_row_policy_sql(table)))

    for table in sorted(REVISION_0002_RLS_WORKSPACE_ID_COLUMN_TABLES):
        enable_workspace_id_rls(bind, table)


def apply_audit_immutability(bind: Connection) -> None:
    bind.execute(text(AUDIT_IMMUTABLE_FUNCTION_SQL))
    bind.execute(text(AUDIT_IMMUTABLE_TRIGGER_SQL))


def grant_app_privileges(bind: Connection) -> None:
    app_user = os.environ["POSTGRES_APP_USER"]
    admin_user = os.environ.get("MULTIAGENT_ADMIN_DB_USER", "multiagent_admin")
    for role in (app_user, admin_user):
        bind.execute(text(f"GRANT USAGE ON SCHEMA public TO {role}"))
        bind.execute(
            text(
                f"""
                GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {role};
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role};
                """
            )
        )
