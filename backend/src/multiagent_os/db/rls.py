"""Row-level security table lists and SQL helpers."""

from __future__ import annotations

# Tenant root: policy on workspace primary key.
RLS_WORKSPACE_ID_COLUMN_TABLES: frozenset[str] = frozenset(
    {
        "companies",
        "job_sources",
        "jobs",
        "job_opportunity_scores",
        "applications",
        "application_events",
        "api_keys_encrypted",
        "quotas",
        "usage_events",
        "document_imports",
        "evidences",
        "evidence_skills",
        "company_research_cache",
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

RLS_WORKSPACE_IS_ID_TABLES: frozenset[str] = frozenset({"workspaces"})

RLS_EXEMPT_TABLES: frozenset[str] = frozenset(
    {
        "users",
        "memberships",
        "refresh_tokens",
        "invites",
        "task_queue",
        "alembic_version",
    }
)

TENANT_CONTEXT_SETTING = "app.workspace_id"


def workspace_id_policy_sql(table: str) -> str:
    return f"""
    CREATE POLICY workspace_isolation ON {table}
      FOR ALL
      USING (
        workspace_id = NULLIF(current_setting('{TENANT_CONTEXT_SETTING}', true), '')::uuid
      )
      WITH CHECK (
        workspace_id = NULLIF(current_setting('{TENANT_CONTEXT_SETTING}', true), '')::uuid
      );
    """


def workspace_row_policy_sql(table: str) -> str:
    return f"""
    CREATE POLICY workspace_isolation ON {table}
      FOR ALL
      USING (
        id = NULLIF(current_setting('{TENANT_CONTEXT_SETTING}', true), '')::uuid
      )
      WITH CHECK (
        id = NULLIF(current_setting('{TENANT_CONTEXT_SETTING}', true), '')::uuid
      );
    """


AUDIT_IMMUTABLE_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION reject_audit_log_modification()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'audit_logs is append-only';
END;
$$;
"""

AUDIT_IMMUTABLE_TRIGGER_SQL = """
DROP TRIGGER IF EXISTS audit_logs_append_only ON audit_logs;
CREATE TRIGGER audit_logs_append_only
  BEFORE UPDATE OR DELETE ON audit_logs
  FOR EACH ROW EXECUTE FUNCTION reject_audit_log_modification();
"""
