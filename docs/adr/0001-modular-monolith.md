# ADR 0001: Modular monolith, one Python package, several processes

## Status

Accepted (scaffold)

## Context

The platform needs an HTTP API, long-running agent graphs, an MCP tool surface, and background jobs. We want self-hosting without operating a large distributed system, and we need strict tenant isolation on every data path.

## Decision

- **One monorepo** with `backend/` (single installable package `multiagent_os`) and `web/` (Next.js).
- **Modular monolith**: clear module boundaries (`api`, `db`, `agents`, `worker`, `mcp_server`, …) inside one codebase and one deployment artifact family.
- **Several processes** in production (API server, worker, optional MCP server) built from the **same package**, started with different entrypoints — not separate microservice repositories.
- **One database**: PostgreSQL 16 with pgvector and row-level security. No MongoDB or auxiliary document store.

## Consequences

- Cross-cutting concerns (auth context, `workspace_id`, logging redaction) stay consistent because they share one code tree.
- Scaling starts with vertical scaling and multiple worker replicas; split-by-service is deferred until measurable need.
- Deploy artifacts remain simple (compose or a small set of containers) for portfolio/self-host demos.