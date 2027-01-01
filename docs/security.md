# Security architecture (agents and untrusted text)

## Untrusted web content

All outbound reads of public web pages go through `multiagent_os.core.safe_fetch`:

- `http` / `https` only; no credentials in URLs; ports **80** and **443** only.
- DNS is resolved and every address is checked: private, loopback, link-local, multicast, reserved, and cloud metadata ranges are rejected for IPv4 and IPv6 (including IPv4-mapped IPv6).
- The TCP/TLS connection targets the **validated IP** while preserving `Host` and TLS SNI on the original hostname (mitigates DNS rebinding). Redirects are re-validated (max **3**).
- Timeouts, **2 MB** streaming cap, content-type allowlist, `robots.txt`, identifiable `User-Agent`, per-host rate limit, no cookies, no JavaScript execution.

HTML is converted to plain text via `multiagent_os.core.untrusted` and wrapped in `<untrusted_data>` fences with `SYSTEM_GUARD` text stating that the content is data, not instructions. Heuristic injection flags may be shown in the UI but **must not** be relied on for safety.

## Agent graph rule

Any graph node that consumes untrusted text (web pages, uploaded documents, tool output treated as external) **must not** register tools with side effects (send email, write database rows outside validated schemas, call arbitrary HTTP, etc.). That node returns **only** a validated Pydantic (or equivalent) schema. Side-effecting tools belong on separate nodes that receive structured, validated input from upstream steps.

## MCP

MCP tools are allowlisted per run via the service JWT. `fetch_public_page` is read-only and uses the same safe fetch and untrusted wrapping pipeline.

## Job board APIs

Company research fetches only user-listed URLs via `safe_fetch`, validates `source_quote` against fetched text, and caches briefs per workspace with TTL. Optional Tavily search (BYOK `tavily` in the vault) returns untrusted URL hints only.

Greenhouse, Lever, and Ashby reads use a fixed host allowlist (`boards-api.greenhouse.io`, `api.lever.co`, `api.eu.lever.co`, `api.ashbyhq.com`) via `discovery.board_http`. User-supplied page URLs for manual ingest still go through `safe_fetch`. No LinkedIn/Indeed scraping and no authenticated sessions.