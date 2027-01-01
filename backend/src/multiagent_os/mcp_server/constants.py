"""MCP tool names and claim keys (tenant comes from JWT, never from tool args)."""

from __future__ import annotations

MCP_AUDIENCE = "mcp"

TOOL_SEARCH_MY_KNOWLEDGE = "search_my_knowledge"
TOOL_GET_VERIFIED_EVIDENCE = "get_verified_evidence"
TOOL_FETCH_PUBLIC_PAGE = "fetch_public_page"
TOOL_DISCOVER_JOBS = "discover_jobs"
TOOL_INGEST_JOB = "ingest_job"
TOOL_RESEARCH_COMPANY = "research_company"
TOOL_ADD_URL_TO_KNOWLEDGE = "add_url_to_knowledge"
TOOL_SAVE_OUTREACH_DRAFT = "save_outreach_draft"

AGENT_OUTREACH = "outreach"

ALL_TOOLS: frozenset[str] = frozenset(
    {
        TOOL_SEARCH_MY_KNOWLEDGE,
        TOOL_GET_VERIFIED_EVIDENCE,
        TOOL_FETCH_PUBLIC_PAGE,
        TOOL_DISCOVER_JOBS,
        TOOL_INGEST_JOB,
        TOOL_RESEARCH_COMPANY,
        TOOL_ADD_URL_TO_KNOWLEDGE,
        TOOL_SAVE_OUTREACH_DRAFT,
    },
)

CLAIM_WORKSPACE_ID = "workspace_id"
CLAIM_USER_ID = "user_id"
CLAIM_RUN_ID = "run_id"
CLAIM_AGENT = "agent"
CLAIM_ALLOWED_TOOLS = "allowed_tools"
