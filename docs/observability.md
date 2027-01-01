# Observability (Langfuse)

Optional tracing for LangGraph agent runs: nodes, LLM tokens/latency/cost (from `backend/config/models.yaml`), tool-call trajectory metadata, and human-approval interrupts.

## Default stack

The root `docker-compose.yml` does **not** include Langfuse (heavy). Use [Langfuse Cloud](https://cloud.langfuse.com) or self-host Langfuse separately when you need the UI.

## Enable tracing

Set in `.env` (worker and API processes that execute graphs):

| Variable | Purpose |
|----------|---------|
| `LANGFUSE_PUBLIC_KEY` | Project public key |
| `LANGFUSE_SECRET_KEY` | Project secret key |
| `LANGFUSE_HOST` | API host (default `https://cloud.langfuse.com`) |
| `LANGFUSE_CAPTURE_CONTENT` | `true` to allow CV/JD-sized bodies in exported spans; default `false` redacts them |

When keys are empty, tracing is **fully disabled**: no client initialization, no outbound network, no errors.

## What gets recorded

- **Trace session**: `user_id` and `session_id` (= platform `run_id`) via `propagate_attributes()`; metadata includes `tenant_id` (workspace UUID).
- **LangChain**: `CallbackHandler` on graph `astream` for model spans.
- **Metered LLM**: usage rows in Postgres plus Langfuse events with `cost_usd`, token counts, and `latency_ms` from the model catalog.
- **Nodes**: span per guarded node with `agent` / `agent_node`.
- **Tools**: events with `tool_name`, `args_hash`, `status`, `retries` (for eval trajectory assertions).
- **Interrupts**: `waiting_approval` events when the graph pauses for HITL.
- **Correlation**: `agent_runs.langfuse_trace_id` after a run executes.

## Masking

The Langfuse client uses a mask function that redacts emails, phone-like strings, and API-key patterns. With `LANGFUSE_CAPTURE_CONTENT=false`, large text fields (CV/JD bodies, draft bodies, page fetches) are replaced before export.

## Evals (P43–P45)

Golden cases live in `backend/evals/datasets/*.jsonl` (see `backend/evals/datasets/README.md`). The **local eval harness and dataset validator tests remain the source of truth** and must pass with Langfuse disabled.

When Langfuse is enabled, the same runs produce traces suitable for offline checks:

| Local harness | Langfuse mapping (when configured) |
|---------------|-------------------------------------|
| Fixture case id | Dataset item name / metadata tag |
| Harness run batch | Langfuse **dataset run** linked to that dataset |
| Per-case scores (cost, tokens, latency caps) | Langfuse **scores** on the trace or dataset run |
| Trajectory assertions (tool order, interrupt) | Trace events filtered by `trajectory_kind` (`tool_call`, `interrupt`, `llm_usage`) |

Langfuse datasets/experiments are optional conveniences for comparing runs in the Langfuse UI; they do not replace repository eval tests or block merges when Langfuse is unavailable.

## Operations

- Worker calls `flush()` after each research run and `shutdown()` on process exit.
- Do not log Langfuse keys or prompt bodies in application logs.