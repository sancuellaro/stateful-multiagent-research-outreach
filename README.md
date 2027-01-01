# Stateful Multi-Agent Research & Outreach Platform

[![CI](https://github.com/sancuellaro/stateful-multiagent-research-outreach/actions/workflows/ci.yml/badge.svg)](https://github.com/sancuellaro/stateful-multiagent-research-outreach/actions/workflows/ci.yml)

Self-hosted, multi-tenant workspace where **stateful LangGraph agents** research a role, match verified evidence, draft outreach and documents, and **stop for human approval** before anything could leave the platform.

![Platform demo preview](./docs/demo/preview.gif)

## Highlights

- Stateful LangGraph agents with Postgres checkpoints and human-approval interrupts.
- Multi-tenant isolation with PostgreSQL row-level security.
- Evidence-grounded outputs with a fail-closed claim verifier.
- Offline evals gated in CI with a mock LLM; the platform does not auto-send.

Full recording: [`docs/demo/platform-demo.mp4`](./docs/demo/platform-demo.mp4) · [`docs/demo/platform-demo.webm`](./docs/demo/platform-demo.webm). Load the fictional workspace with `make seed-demo` after `make up`.

## What it does

A workspace owner pastes a job description or a public board URL. Background agents then:

1. Research the company and extract structured requirements.
2. Score fit against **Evidence Vault** rows the user has verified.
3. Draft outreach and a tailored CV from that evidence only.
4. Pause on a human approval queue. The platform stores drafts and decisions. Sending stays a manual step.

Opportunity discovery reads public Greenhouse, Lever, and Ashby boards. LinkedIn and Indeed hosts are blocked. Manual paste still goes through the same safe fetch path used for other public URLs.

## Architecture

```mermaid
flowchart TB
  subgraph browser [Browser]
    Web[Next.js App Router]
  end
  subgraph compose [Docker Compose]
    Web -->|"/api/* rewrite"| API[FastAPI API]
    API --> PG[(PostgreSQL 16 + pgvector + RLS)]
    Worker[Worker process]
    MCP[MCP HTTP server]
    Worker --> PG
    API --> PG
    MCP --> API
    Worker --> LG[LangGraph checkpoints]
    LG --> PG
  end
  Web -.->|SSE /runs/.../events| API
```

| Process | Package entry | Role |
|--------|----------------|------|
| API | `multiagent_os.api.app` | HTTP, auth, tenant context, run control, SSE |
| Worker | `multiagent_os.worker` | Research graph jobs, imports, knowledge ingest, discovery, eval jobs |
| MCP | `multiagent_os.mcp_server` | Tenant-scoped tools such as hybrid search and safe page fetch |

One Python package, several processes, one database. See [`docs/adr/0001-modular-monolith.md`](./docs/adr/0001-modular-monolith.md).

## Agent graph (`research_pipeline`)

Parent graph: [`backend/src/multiagent_os/agents/graph.py`](./backend/src/multiagent_os/agents/graph.py). Checkpointed runs use Postgres (`langgraph-checkpoint-postgres`) unless `LANGGRAPH_CHECKPOINTER=memory`.

```mermaid
stateDiagram-v2
  [*] --> supervisor
  supervisor --> research: not research_complete
  research --> supervisor
  supervisor --> fit: not fit_complete
  fit --> supervisor
  supervisor --> outreach: not outreach_complete
  outreach --> supervisor
  supervisor --> human_approval: not approval_complete
  human_approval --> supervisor
  supervisor --> [*]: all phases complete
```

| Subgraph | Module | Purpose |
|----------|--------|---------|
| Intake & research | `agents/intake_research/` | JD + URL intake, company brief, requirements |
| Opportunity Matching | `agents/role_fit/` | Fit matrix / strategy from evidence + requirements |
| Outreach | `agents/outreach/` | Draft generation + lint; queues HITL artifact |
| Human approval | `agents/human_approval.py` | Interrupt until decisions on outreach and related gates |
| Document Studio (CV) | `agents/cv_tailoring/` | Tailor, deterministic verifier, optional judge, HITL |
| Practice | `agents/interview_prep/`, `agents/mock_interview/` | Separate graphs for prep and mock sessions |

The numeric fit score is computed in code. The LLM writes qualitative assessment and strategy. Policies (timeouts, tool allowlists, budgets, kill switch) live in [`backend/src/multiagent_os/agents/policies.py`](./backend/src/multiagent_os/agents/policies.py). Runtime detail: [`docs/agents.md`](./docs/agents.md).

## Stack

| Layer | Choice |
|-------|--------|
| API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy asyncio |
| Agents | LangGraph 1.x with Postgres checkpoints |
| Tools | FastMCP, tenant-scoped service JWT |
| Models | OpenAI, Anthropic, Google via LangChain; `LLM_PROVIDER=mock` in tests and CI |
| Web | Next.js 15 App Router, React 19, TypeScript strict, Tailwind CSS 4 |
| Data | PostgreSQL 16, pgvector, row-level security |
| Search | pgvector cosine + Postgres full-text (`ts_rank_cd`) fusion |
| Documents | pypdf ingest, WeasyPrint PDF export |
| Observability | structlog; optional Langfuse with content capture off by default |
| Runtime | Docker Compose: db, migrate, api, worker, mcp, web |

## Product modules

| Module | Route(s) | Role |
|--------|----------|------|
| Dashboard | `/dashboard` | Workspace overview |
| Opportunities | `/opportunities` | Paste ingest, ranking, board discovery |
| Outreach Pipeline | `/pipeline`, `/outreach` | Applications kanban and drafts |
| Human Approval Queue | `/approvals` | Resume paused runs |
| Document Studio | `/studio` | CV versions, PDF export, tailoring graph |
| Evidence Vault | `/evidence` | Verified catalog and import jobs |
| Knowledge | `/knowledge` | Ingest and hybrid search |
| Practice | `/practice`, `/interviews`, `/insights` | Interview graphs and insights |
| Admin Console | `/admin/*` | Users, prompts, flags, audit, system health |

UI tokens and copy rules: [`DESIGN.md`](./DESIGN.md).

## Feature status

| Area | Status | Notes |
|------|--------|--------|
| Multi-tenant RLS | Implemented | `workspace_id` on tenant tables; isolation tests |
| Auth (JWT cookies + CSRF) | Implemented | Invite / open / closed signup modes |
| Stateful `research_pipeline` | Implemented | Worker executes graphs; SSE progress |
| Human approval (outreach + CV) | Implemented | Drafts persist; export unlocks after approval |
| Evidence import and verification | Implemented | PDF / Markdown extract, then user verify |
| Hybrid knowledge search | Implemented | pgvector + Postgres FTS |
| Document Studio + PDF export | Implemented | WeasyPrint; verifier in `cv/verifier.py` |
| Opportunity board connectors | Implemented | Greenhouse, Lever, Ashby allowlisted HTTP |
| Safe public URL fetch | Implemented | `core/safe_fetch.py`, untrusted fences |
| MCP tenant tools | Implemented | Service JWT; health in admin. The Compose worker calls those tools over HTTP. |
| Run creation rate limit | Implemented | `POST /runs` consumes `rate_limit_buckets` per workspace; over the limit returns 429 and `Retry-After` |
| Run token budget | Partial | Calls through `get_chat_model` record tokens and estimated cost, including structured calls. Over the limit, the run stops as `budget_exceeded`. Default research nodes still use deterministic models and do not call the router. |
| Outreach grounding | Implemented | `ground_check` passes the verified evidence catalog into the shared layer-1 claim check. An unsupported claim blocks the draft and the lint error names why. |
| Subgraph checkpoints | Implemented | Intake, role fit, and outreach compile with the parent checkpointer. A worker restart continues the thread instead of replaying finished child nodes. |
| MCP HTTP from the worker | Implemented | Compose sets `TOOL_TRANSPORT=mcp`. Intake and outreach call `mcp_client.py` with a tenant-scoped service JWT. A down MCP server fails the call. Unit tests may use `inprocess`. |
| Graph-execution evals (mock LLM) | Implemented | `make eval` |
| Live LLM evals | Partial | `make eval-live` runs retrieval only |
| Observability (Langfuse) | Optional | See [`docs/observability.md`](./docs/observability.md) |
| CI quality gate | Implemented | [`.github/workflows/ci.yml`](./.github/workflows/ci.yml) |

## How to run

```bash
./scripts/setup.sh          # creates .env with generated secrets
make up                     # build, migrate, start db/api/worker/mcp/web
make seed                   # create the admin user from SEED_ADMIN_* in .env
make seed-demo              # fictional evidence, docs, opportunities, one pending approval
```

Windows, when GNU `make` is not installed:

```powershell
.\scripts\make.ps1 lint
.\scripts\make.ps1 test
```

- **Web UI:** http://localhost:3000
- **API (OpenAPI):** http://localhost:8000/docs
- **Admin login:** after `make seed`, sign in at http://localhost:3000/login with `SEED_ADMIN_EMAIL` and `SEED_ADMIN_PASSWORD` from `.env` (defaults in `.env.example`: `admin@example.com` and a generated password).
- **Compose notes:** [`deploy/README.md`](./deploy/README.md)

`LLM_PROVIDER=mock` is the default in `.env.example`. Live provider keys are optional and stay in the local `.env`.

## Tests and evals

```bash
make lint        # ruff + format check; web lint when node_modules exists
make typecheck   # mypy; web tsc when node_modules exists
make test        # pytest via Compose; web tests when configured
make eval        # golden fixture graders + mock-LLM graph evals
```

CI runs those four targets. Tests and CI use the mock LLM provider and do not call paid model APIs.

Golden datasets use fictional personas only: [`backend/evals/datasets/`](./backend/evals/datasets/). [`MANIFEST.json`](./backend/evals/datasets/MANIFEST.json) currently records **44** cases (hash `623773ae…`):

| Suite | Cases | Replay gate |
|-------|-------|-------------|
| matching | 8 | 100% |
| document_grounding | 10 | 100% |
| outreach | 7 | 100% |
| interview | 5 | 90% min |
| trajectory | 8 | 100% |
| security | 6 | 100% |

`make eval` has two offline parts:

1. Golden JSONL fixture graders (`backend/evals/datasets/`) score recorded fixtures.
2. Graph-execution evals (`backend/tests/unit/test_graph_evals.py`) run the real `research_pipeline`, claim verifier, and SSRF guardrail with `LLM_PROVIDER=mock`.

`make eval-live` is separate: it runs retrieval against a real provider when `EVAL_LIVE=1`. No human calibration labels are published.

## Security model

Platform invariants ([`AGENTS.md`](./AGENTS.md), [`.cursor/rules/00-invariants.mdc`](./.cursor/rules/00-invariants.mdc)):

1. **Tenant isolation** — Every tenant read or write uses `workspace_id` from authenticated context.
2. **Human send** — Agents persist drafts and approval records. Outbound email and messages stay a manual step.
3. **Evidence grounding** — Outreach and CV paths consume Evidence Vault rows. The CV verifier blocks unsupported claims (deterministic layer plus optional judge).
4. **Untrusted text** — Web pages, uploads, and tool payloads are fenced as data (`core/untrusted.py`). Side-effect tools are policy-gated per node.
5. **Secrets** — Workspace LLM keys are encrypted with `MASTER_ENCRYPTION_KEY` and stay out of graph state.

Deeper detail: [`docs/security.md`](./docs/security.md). Persistence: [`docs/data-model.md`](./docs/data-model.md).

## Tradeoffs

| Topic | Choice in this repo |
|-------|---------------------|
| Search ranking | Postgres FTS fused with vector similarity. Ranking is `ts_rank_cd` plus cosine distance ([`knowledge/search.py`](./backend/src/multiagent_os/knowledge/search.py)). |
| Fit score | Deterministic function over verified evidence. The model does not set the number. |
| LLM judge | Used in evals and as an optional CV layer. Human labels are sparse, and judges can disagree with reviewers. |
| CV verifier | Layer 1 is rule and entailment heuristics. It reduces unsupported claims and still leaves residual hallucination risk. |
| Worker | One polling loop over job queues ([`worker/__main__.py`](./backend/src/multiagent_os/worker/__main__.py)). Horizontal worker coordination is future work. |
| Live evals | CI grades fixtures and mock-LLM graph runs. Full live graph quality evals stay budget-gated. |
| Board coverage | Public Greenhouse, Lever, and Ashby APIs plus manual paste. LinkedIn listings are out of the fetch path. |
| Deployment | Self-host with Compose. Multi-region hosted SaaS is outside this artifact. |
| Run creation limit | Fixed window per workspace (default 30 per 60 seconds). A burst can still land on both sides of a window boundary. Login throttling stays in process memory. |
| Token budget | The metered wrapper records every chat and structured call. Mock prices are zero, so CI exercises token limits rather than dollar spend. Default pipeline nodes do not call that wrapper. |
| Outreach grounding | Layer 1 blocks missing evidence and structural mismatches. It does not prove every outreach sentence is true. The optional judge is not part of this gate. |
| Subgraph checkpoints | Child graphs keep their own state and are still invoked with `ainvoke`. Resume re-executes the node that was interrupted or that crashed. Finished child nodes are not rerun. |
| MCP transport | The worker HTTP path uses the MCP middleware limits. Unit tests can stay in process. There is no fallback from `mcp` to `inprocess` when the server is down. |

## What I would do next

- Add a second worker with lease-based leadership so graph jobs survive a single process restart under load.
- Publish a small set of human labels for the LLM judge and report agreement beside the replay gates.
- Extend `make eval-live` from retrieval to a budgeted live replay of `research_pipeline`.
- Write production Compose notes: backups, restore, and TLS termination. `make backup` / `make restore` are still stubs.
- Capture Document Studio and admin screens for the public docs set.
- Move the login throttle into a shared store so two API processes enforce the same failed-login count.
- Route the default research-node models through the metered wrapper if those nodes start calling a provider.
- Route role-fit evidence search through MCP if that lookup should share the same HTTP tool boundary as intake.

## Documentation map

- [`AGENTS.md`](./AGENTS.md) — layout, commands, invariants
- [`DESIGN.md`](./DESIGN.md) — UI tokens and copy rules
- [`deploy/README.md`](./deploy/README.md) — Compose entrypoints
- [`.github/workflows/ci.yml`](./.github/workflows/ci.yml) — CI workflow
- [`docs/data-model.md`](./docs/data-model.md) — persistence overview
- [`docs/security.md`](./docs/security.md) — fetch, MCP, and board allowlists
- [`docs/agents.md`](./docs/agents.md) — LangGraph runtime
- [`docs/observability.md`](./docs/observability.md) — logs and optional Langfuse
- [`docs/adr/0001-modular-monolith.md`](./docs/adr/0001-modular-monolith.md) — modular monolith decision
- [`docs/adr/0002-run-create-rate-limit.md`](./docs/adr/0002-run-create-rate-limit.md) — per-workspace rate limit on `POST /runs`
- [`docs/adr/0003-run-token-budget.md`](./docs/adr/0003-run-token-budget.md) — record model usage on the run budget
- [`docs/adr/0004-outreach-grounding-parity.md`](./docs/adr/0004-outreach-grounding-parity.md) — outreach grounding uses the shared claim check
- [`docs/adr/0005-subgraph-checkpoints.md`](./docs/adr/0005-subgraph-checkpoints.md) — child graphs checkpoint on the parent thread
- [`docs/adr/0006-mcp-http-transport.md`](./docs/adr/0006-mcp-http-transport.md) — research tools call MCP over HTTP

## Author

Built by Santiago Cuellar — Applied AI / Agent Engineer.

LinkedIn: [santiagocuellaro](https://www.linkedin.com/in/santiagocuellaro/)

## License

PolyForm Noncommercial 1.0.0. See [`LICENSE`](./LICENSE).
