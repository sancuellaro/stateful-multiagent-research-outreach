# ADR 0002: Per-workspace rate limit on run creation

## Status

Accepted

## Context

`POST /runs` enqueues a research job. The schema already had `rate_limit_buckets`, and row-level security already covered that table, but the route did not consume a bucket. Login throttling is a separate in-memory counter and does not limit run creation. Two API processes would not share an in-memory counter.

## Decision

- Count `POST /runs` in `rate_limit_buckets` with bucket key `runs:create`.
- Take `workspace_id` from the authenticated tenant context, not from the request body.
- Use a fixed window. Defaults: 30 requests per 60 seconds (`RUN_CREATE_RATE_LIMIT`, `RUN_CREATE_RATE_WINDOW_SECONDS`).
- Lock the bucket row (`SELECT … FOR UPDATE`) so two API processes share one count.
- Reject with HTTP 429, a `Retry-After` header, and the standard error envelope (`RATE_LIMITED`).
- Enforce the check as a FastAPI dependency on the create-run route.

## Alternatives considered

- **In-memory counter.** Simpler, and already used for failed logins. It resets on process restart and is not shared across API replicas.
- **Gateway-only limit.** Useful at the edge, but this repository’s self-host path does not require a gateway. The application limit stays in force without one.
- **Sliding window log.** More precise at the boundary, and more rows to store and expire. A fixed window matches the existing `window_start` and `count` columns.

## Tradeoffs

- A fixed window can allow a burst at the boundary between two windows.
- The limit applies to the workspace, not to each user inside it.
- Login throttling remains in process memory. This change does not move that counter into Postgres.
- A rejected request does not create a run. The dependency runs before the route body is accepted.
