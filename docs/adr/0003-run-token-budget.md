# ADR 0003: Record model usage on the run budget

## Status

Accepted

## Context

`RunBudgetTracker.record_llm` already enforced call, token, and cost limits, but nothing in `backend/src` called it. Usage rows were written only for plain chat calls. Structured calls, which are the calls extract, judge, and company research actually make, skipped the metered wrapper. The mock provider already returned deterministic token counts for plain chat.

The default `research_pipeline` nodes still use deterministic in-process models. They do not call the router. The budget therefore applies to calls that go through `get_chat_model`.

## Decision

- Keep `MeteredChatModel` as the single chat wrapper.
- Route `with_structured_output` through that wrapper, including the mock provider's deterministic usage.
- After the usage row is flushed, call `record_llm` with the token total and the estimated cost when a run budget is bound.
- Bind that budget for the duration of `execute_research_run`.
- On resume, restore totals from `usage_events` for that workspace and run. Restoring replaces the counters. It does not add them again.
- If the restored or newly recorded usage exceeds a limit, stop with status `budget_exceeded` and append a `budget_exceeded` run event. The SSE stream already emits stored run events.

## Alternatives considered

- **Count only plain `ainvoke`.** That would miss the structured calls the product actually makes.
- **Recount usage by replaying every stored call through `record_llm` on resume.** That double-counts if the restore runs twice.
- **Stop before writing the usage row.** The run would lose the record of the call that crossed the limit.

## Tradeoffs

- Mock prices in `models.yaml` are zero, so the mock path exercises the token and call limits. The dollar limit matters when a priced provider returns usage.
- A research run whose nodes never call the router does not spend this budget. That remains true while those nodes stay deterministic.
- The usage write and the budget stop share the worker transaction. The stop happens after the usage row is flushed, not in the middle of that write.
