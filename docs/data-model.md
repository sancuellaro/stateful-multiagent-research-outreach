# Data model (multi-tenant + RLS)

Tenancy anchor: **`workspaces`**. Request/worker code sets `app.workspace_id` (see `db/session.py`) before touching tenant data.

## ER diagram

```mermaid
erDiagram
  users ||--o{ memberships : has
  workspaces ||--o{ memberships : has
  workspaces ||--o{ invites : has
  users ||--o{ refresh_tokens : has

  workspaces ||--o{ companies : owns
  workspaces ||--o{ jobs : owns
  workspaces ||--o{ job_sources : owns
  workspaces ||--o{ applications : owns
  workspaces ||--o{ agent_runs : owns
  workspaces ||--o{ outreach_drafts : owns
  workspaces ||--o{ knowledge_docs : owns
  workspaces ||--o{ audit_logs : owns

  companies ||--o{ jobs : posts
  jobs ||--o{ applications : receives
  applications ||--o{ application_events : logs

  companies }o--|| applications : targets
  agent_runs ||--o{ run_events : emits
  agent_runs ||--o{ approvals : may_require

  knowledge_docs ||--o{ knowledge_chunks : chunks
  evidences ||--o{ evidence_skills : tags

  workspaces ||--o{ api_keys_encrypted : stores
  workspaces ||--o{ quotas : limits
  workspaces ||--o{ usage_events : meters
  workspaces ||--o{ feature_flags : toggles
  workspaces ||--o{ rate_limit_buckets : throttles

  workspaces ||--o{ cv_versions : profile
  workspaces ||--o{ interview_sessions : coaches
  interview_sessions ||--o{ interview_turns : turns

  workspaces ||--o{ eval_runs : evaluates
  eval_runs ||--o{ eval_results : results
  workspaces ||--o{ prompt_versions : prompts

  workspaces ||--o{ task_queue : schedules

  users {
    uuid id PK
    string email UK
    enum role "user|admin"
    enum status "active|suspended"
    timestamptz created_at
    timestamptz updated_at
  }

  workspaces {
    uuid id PK
    string name
    string slug UK
    timestamptz created_at
    timestamptz updated_at
  }

  memberships {
    uuid id PK
    uuid user_id FK
    uuid workspace_id FK
    string member_role
    timestamptz created_at
  }

  companies {
    uuid id PK
    uuid workspace_id FK
    string name
    timestamptz created_at
    timestamptz updated_at
  }

  jobs {
    uuid id PK
    uuid workspace_id FK
    uuid company_id FK
    string title
    timestamptz created_at
    timestamptz updated_at
  }

  applications {
    uuid id PK
    uuid workspace_id FK
    uuid job_id FK
    uuid company_id FK
    string status
    timestamptz created_at
    timestamptz updated_at
  }

  audit_logs {
    uuid id PK
    uuid workspace_id FK
    string action
    jsonb metadata
    timestamptz created_at
  }

  knowledge_chunks {
    uuid id PK
    uuid workspace_id FK
    uuid knowledge_doc_id FK
    vector embedding
    timestamptz created_at
  }
```

## Row-level security

| Category | Tables | Policy |
| -------- | ------ | ------ |
| Tenant root | `workspaces` | `id = current_setting('app.workspace_id')::uuid` |
| Tenant data | all other tables with `workspace_id` | `workspace_id = current_setting('app.workspace_id')::uuid` |
| System (no RLS) | `users`, `memberships`, `refresh_tokens`, `invites`, `task_queue` | App-layer auth only |

- **`multiagent_app`**: `LOGIN`, `NOSUPERUSER`, `NOBYPASSRLS` (API + worker + tests).
- **`multiagent_admin`**: `LOGIN`, `BYPASSRLS` (admin repositories only).
- Migrations run as the Postgres owner; API never connects as superuser.

## Composite foreign keys

Child rows reference `(workspace_id, parent_id)` so a UUID cannot be wired across tenants even if guessed.

## Immutable audit

`audit_logs` has a trigger rejecting `UPDATE` and `DELETE`.