# Agent runtime (LangGraph)

Stateful research runs execute in the **worker** via `task_queue`, not in HTTP handlers. API routes only create `agent_runs` rows and enqueue work.

## Graph topology

```mermaid
flowchart TD
  START([start]) --> supervisor[supervisor]
  supervisor -->|research incomplete| research[intake_research subgraph]
  supervisor -->|research done, fit incomplete| fit[role_fit subgraph]
  supervisor -->|fit done, outreach incomplete| outreach[outreach subgraph]
  supervisor -->|all complete| END_NODE([end])
  research --> supervisor
  fit --> supervisor
  outreach --> supervisor
```

Routing in `supervisor` is **deterministic** from `ResearchRunState` flags (`research_complete`, `fit_complete`, `outreach_complete`). No LLM chooses the path in this skeleton.

### Intake / research subgraph (`agents/intake_research/`)

```mermaid
flowchart LR
  v[validate_input] --> p[parse_jd]
  p --> pl[plan_research]
  pl --> rl[research_loop]
  rl -->|budget or answered| syn[synthesize]
  rl -->|iterations left| rl
  syn --> val[validate_output]
  val -->|one repair| rep[repair_output]
  rep --> val
  val --> done([end])
```

`research_loop` calls read-only MCP tools (`fetch_public_page`, `research_company`, `search_my_knowledge`) with a **hard cap of 6** iterations. Tool plans come from the scripted/mock model and question ids — never from untrusted page text. Outputs: validated `JobRequirements` + `CompanyBrief`.

### Role-fit subgraph (`agents/role_fit/`)

```mermaid
flowchart LR
  v[validate_input] --> rw[retrieval_wave]
  rw -->|Send up to 4| ro[retrieve_one]
  ro --> rw
  rw --> a[assess]
  a --> cr[critic]
  cr -->|one revision| rev[revise_assess]
  rev --> cr
  cr --> sc[score]
  sc --> st[strategy]
  st --> done([end])
```

Parallel retrieval uses LangGraph `Send` with **max 4** concurrent tasks per wave. **Score** reuses `compute_role_fit_score` (deterministic); the LLM never sets the numeric fit score. **Critic** downgrades met/partial rows when cited evidence is unverified or snippets do not support the claim (at most **one** revision round). **Strategy** outputs `apply` | `apply_with_gap_plan` | `skip` with verified `top_strengths`, gaps, positioning, and questions to ask.

### Mock interview (`agents/mock_interview/`)

Turn-by-turn **LangGraph** loop: `ask_question` → `interrupt()` for text answer → `evaluate_answer` (1–5 rubric on technical_depth, clarity, structure, honesty) → optional `ask_follow_up` → `advance_turn` → `finalize_report`. Each dimension requires an **answer substring quote** or the score is rejected. Checkpoint + `Command(resume=MockInterviewAnswer)` makes sessions resumable. Weak spots persist as `knowledge_docs` with `source_type=weak_spot` (excluded from grounding); closing report lists strengths, three priorities, and **study brief offers** (topics only; generation stays a separate write task). Modes `en` / `es`; text only.

### Interview prep subgraph (`agents/interview_prep/`)

`gather` (JD, company brief, fit matrix/strategy, `past_weak_spots`) → `plan_coverage` → parallel `generate_category` via LangGraph `Send` (technical, system design, behavioral, project deep-dive) → `dedupe` → `quality_check`. Questions include category, likely reason, rubric points, optional `evidence_ids`, knowledge `study_links`, and STAR outlines only on verified evidence. Output carries an explicit disclaimer: practice questions, not employer-sourced. Injectable `interview_prep_model`, `evidence_port`, and `knowledge_chunk_port` for tests; default model is deterministic (no live LLM in unit tests).

### Outreach subgraph (`agents/outreach/`)

```mermaid
flowchart LR
  v[validate_input] --> ca[choose_angle]
  ca --> d[draft]
  d --> cr[critique]
  cr -->|max 1| rv[revise]
  rv --> gc[ground_check]
  cr --> gc
  gc --> sd[save_draft]
  sd -->|+4 +9 days| ca
  sd --> done([end])
```

Drafts are **never sent**. `save_outreach_draft` (MCP) persists pending rows scoped to the JWT workspace; only the `outreach` agent may call it. **ground_check** enforces channel length, banned phrases, claim backing, and follow-up novelty. Writing rules live in `prompts/files/outreach_writer/v1.txt`.

After outreach, **`human_approval`** pauses the parent graph with `interrupt()` (no LLM; idempotent DB bootstrap before the interrupt). Only the **run owner** may decide via `POST /runs/{run_id}/resume` (or legacy `/approvals/{id}/decision`); stale `content_sha256` → `409`. Decisions append `audit_logs` in the same transaction. The worker resumes with `Command(resume=decision)` on the same `thread_id`. **`export_unlocked`** gates copy/export only; sending is always manual.

### CV versions (`cv_versions` / `cv/versions/`)

Immutable rows per job: `parent_version_id`, document JSON, verifier report, prompt/model versions, `approval_id`, `pdf_sha256`. Edits insert a new draft (re-verification required); approval inserts a new approved snapshot. `GET /cv/{id}/diff?base=...` returns structural diff; applications store `approved_cv_version_id` for what was sent.

### CV export (`cv/render/`)

Jinja2 HTML + print CSS → PDF (WeasyPrint, single column, selectable text). LaTeX source export with strict escaping (no TeX on server). Draft watermark unless verifier + approval unlock a final download. Worker calls `render_cv_in_worker` with a timeout.

### CV tailoring (`agents/cv_tailoring/`)

LangGraph flow: `analyze_target` → `select_evidence` → `order` → `rephrase` (one claim per step) → `assemble` → `verifier` ⇄ `rephrase` / `remediate` → `human_approval`. Shared `cv/verifier.py` runs layer-1 deterministic checks plus optional layer-2 `task=judge` entailment (judge unavailable ⇒ `artifact_verified=false`). Blocked claims get one repair pass, then evidence wording or removal; report is stored for the user. This does not eliminate all hallucinations.

### Live control (SSE)

`GET /runs/{id}/events` streams `run_events` as **Server-Sent Events** (`Last-Event-ID` replay, comment heartbeats, closes on terminal status). Inserts call `pg_notify` on channel `run_events`; the stream **LISTEN**s with polling fallback. `GET /runs/{id}/state` returns a **sanitized** checkpoint snapshot (no prompts, secrets, or raw untrusted text). `POST /runs/{id}/abort` sets cooperative **aborted** status (checked between nodes via `run_status_loader`). Nodes emit UI-safe **progress** through LangGraph `get_stream_writer()` → persisted `progress` events.

### Policies (`agents/policies.py`)

Every graph node is registered via `add_policy_node` with LangGraph `RetryPolicy` (transient 429/5xx/timeouts only), per-node timeout, and `recursion_limit` on invoke. `ResearchRunContext.policy_state` tracks per-run LLM/tool/token/USD/wall budgets, feature flags (`agents.global`, `agents.<name>`), and kill-switch abort. Terminal statuses: `completed`, `waiting_approval`, `failed`, `aborted`, `budget_exceeded`, `paused`.

## Durability

| Concern | Implementation |
|--------|----------------|
| Thread id | `agent_runs.id` (server-generated UUID) |
| Checkpointer | `AsyncPostgresSaver` (`langgraph-checkpoint-postgres`); tables created in **migrate** job via `PostgresSaver.setup()` + `GRANT` to `multiagent_app` |
| Tenant safety | Checkpoint tables are **not** tenant-scoped; workers load `agent_runs` under RLS before reading/writing checkpoints |
| Resume | Worker reloads `ResearchRunContext` from `agent_runs` on every continuation |
| Orphans | Expired `lease_expires_at` clears lease; task retry re-executes graph from last checkpoint |

## State vs context

- **`ResearchRunState`** (`agents/state.py`): checkpointed, JSON-safe structured results and idempotency tokens — never secrets or ORM instances.
- **`ResearchRunContext`** (`agents/context.py`): `workspace_id`, `user_id`, `run_id` passed as LangGraph `context=`; rebuilt from `agent_runs` whenever a run resumes.

## Observability

`run_events` rows append on creation, per-node completion, and run completion (`seq`, `type`, `node`, sanitized `payload`).

## Prompts

Versioned files under `multiagent_os/prompts/files/<name>/v1.txt`, loaded through `PromptRegistry.get(name)` for future `prompt_versions` overrides.