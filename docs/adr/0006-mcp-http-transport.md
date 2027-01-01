# ADR 0006: Research tools call MCP over HTTP

## Status

Accepted

## Context

The MCP server already checks a short-lived service JWT, a tool allowlist, and tenant scope. The research worker did not call that server. Intake and outreach called `mcp_server.services` in the same process. `agents/mcp_client.py` existed and was unused by the worker.

## Decision

- `TOOL_TRANSPORT=mcp` makes the default intake and outreach ports call `mcp_client.py` over streamable HTTP.
- Each call mints a service JWT with the run workspace, user, run, agent, and allowlist. `workspace_id` and `user_id` in tool arguments are dropped before the call.
- Docker Compose sets `TOOL_TRANSPORT=mcp` on the worker and points `MCP_HTTP_URL` at the MCP service. The MCP process listens on `0.0.0.0` inside the Compose network.
- Unit tests keep `TOOL_TRANSPORT=inprocess`. `APP_ENV=production` rejects in-process transport.
- If the MCP server is down, or `MCP_HTTP_URL` is missing, the call raises `McpTransportError`. The worker does not fall back to in-process services.
- Intake still checks its tool allowlist and URL policy before the call. Page text still arrives as fenced `wrapped_content`.

## Alternatives considered

- **Keep in-process calls and treat the HTTP server as a demo.** The worker would keep skipping the middleware limits that the HTTP server enforces.
- **Fall back to in-process services when HTTP fails.** A down MCP server would look healthy, and the production path would silently change.
- **Let unit tests require the MCP container.** The unit suite would depend on a second process for every tool call. Integration tests cover the HTTP path against the Compose server.

## Tradeoffs

- Each tool call opens an HTTP session. The in-process path is still available for unit tests.
- Role fit still searches evidence in Postgres. It does not call MCP.
- Middleware call limits apply on the HTTP path. The in-process test path does not pass through that middleware.
