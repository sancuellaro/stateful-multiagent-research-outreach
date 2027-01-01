"""Outreach subgraph tests (scripted model, recording save port)."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.outreach.graph import build_outreach_graph
from multiagent_os.agents.outreach.model import ScriptedOutreachModel
from multiagent_os.agents.outreach.schemas import FOLLOW_UP_DAYS
from multiagent_os.agents.outreach.state import OutreachState
from multiagent_os.agents.outreach.tools import RecordingOutreachToolPort
from multiagent_os.agents.policies import make_policy_state
from multiagent_os.cv.schema import EvidenceCatalog, EvidenceRecord
from multiagent_os.mcp_server import services
from multiagent_os.mcp_server.constants import AGENT_OUTREACH, TOOL_SAVE_OUTREACH_DRAFT
from multiagent_os.mcp_server.context import ToolContext
from multiagent_os.mcp_server.errors import McpErrorCode

pytestmark = pytest.mark.asyncio

_EVIDENCE = uuid.uuid4()
_FAKE = uuid.uuid4()
_COMPANY_URL = "https://acme.com/about"


def _brief() -> dict[str, object]:
    return {
        "company_name": "Acme",
        "product": {
            "text": "Acme builds payments APIs",
            "source_url": _COMPANY_URL,
            "source_quote": "payments APIs",
            "inferred": False,
        },
        "source_urls": [_COMPANY_URL],
        "fetched_at": datetime.now(UTC).isoformat(),
        "cache_hit": False,
    }


def _strategy() -> dict[str, object]:
    return {
        "recommendation": "apply",
        "fit_score": 72.0,
        "top_strengths": [str(_EVIDENCE)],
        "gaps": [],
        "positioning_angle": "Payments depth",
        "questions_to_ask": [],
    }


def _base_state(**overrides: object) -> OutreachState:
    state: OutreachState = {
        "recipient_type": "cto",
        "channel": "email",
        "language": "en",
        "company_brief": _brief(),
        "role_fit_strategy": _strategy(),
        "verified_evidence_ids": [str(_EVIDENCE)],
    }
    state.update(overrides)  # type: ignore[arg-type]
    return state


def _catalog(workspace_id: uuid.UUID) -> EvidenceCatalog:
    return EvidenceCatalog.from_records(
        [
            EvidenceRecord(
                id=_EVIDENCE,
                workspace_id=workspace_id,
                status="verified",
                title="Payments APIs",
                organization="Acme",
                summary="Verified payment API delivery for similar systems.",
            )
        ],
        workspace_id=workspace_id,
    )


def _context(
    *,
    model: ScriptedOutreachModel,
    port: RecordingOutreachToolPort,
) -> ResearchRunContext:
    workspace_id = uuid.uuid4()
    base = ResearchRunContext(
        workspace_id=workspace_id,
        user_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
    )
    return replace(
        base,
        outreach_model=model,
        outreach_tool_port=port,
        policy_state=make_policy_state(),
        evidence_catalog=_catalog(workspace_id),
    )


async def test_banned_phrase_revised_before_save() -> None:
    port = RecordingOutreachToolPort()
    model = ScriptedOutreachModel(
        evidence_id=_EVIDENCE,
        company_url=_COMPANY_URL,
        include_banned_on_first_draft=True,
        follow_up_bodies={
            0: "PLACEHOLDER",
            4: "Quick bump — still curious about your payments platform roadmap.",
            9: "Last note — I can share a short case study on API uptime if helpful.",
        },
    )
    graph = build_outreach_graph()
    await graph.ainvoke(_base_state(), context=_context(model=model, port=port))
    assert len(port.calls) == len(FOLLOW_UP_DAYS)
    assert "writing to express" not in port.calls[0]["body"].lower()


async def test_unverified_claim_blocks_draft_and_names_evidence() -> None:
    port = RecordingOutreachToolPort()
    model = ScriptedOutreachModel(
        evidence_id=_EVIDENCE,
        company_url=_COMPANY_URL,
        bad_claim_evidence=_FAKE,
        follow_up_bodies={
            0: "Saw your payments APIs. I shipped similar systems. Open to chat?",
            4: "Quick bump — curious how you scale ingestion.",
            9: "Last note — happy to share a short uptime case study.",
        },
    )
    graph = build_outreach_graph()
    result = await graph.ainvoke(_base_state(), context=_context(model=model, port=port))
    failure = result.get("failure") or {}
    assert failure.get("code") == "lint_failed"
    assert str(_FAKE) in str(failure.get("message"))
    assert port.calls == []


async def test_follow_up_drafts_are_distinct_and_saved() -> None:
    port = RecordingOutreachToolPort()
    model = ScriptedOutreachModel(
        evidence_id=_EVIDENCE,
        company_url=_COMPANY_URL,
        follow_up_bodies={
            0: "Saw your payments APIs. I shipped similar systems. Open to chat?",
            4: "Quick bump — still curious how you scale ingestion workers.",
            9: "Last note: happy to share a short architecture write-up if useful.",
        },
    )
    graph = build_outreach_graph()
    result = await graph.ainvoke(_base_state(), context=_context(model=model, port=port))
    assert len(result.get("saved_draft_ids") or []) == 3
    bodies = [call["body"] for call in port.calls]
    assert len(bodies) == 3
    assert len(set(bodies)) == 3
    assert [call["follow_up_day"] for call in port.calls] == list(FOLLOW_UP_DAYS)


async def test_save_outreach_draft_rejects_non_outreach_agent() -> None:
    ctx = ToolContext(
        workspace_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        agent="intake_research",
        allowed_tools=frozenset({TOOL_SAVE_OUTREACH_DRAFT}),
    )
    with pytest.raises(Exception) as exc:
        await services.save_outreach_draft(
            ctx,
            channel="email",
            recipient_type="recruiter",
            language="en",
            body="Hello",
            claims=[{"text": "x", "company_source_url": _COMPANY_URL}],
            rationale="test",
        )
    assert McpErrorCode.TOOL_NOT_ALLOWED in str(exc.value)
    _ = AGENT_OUTREACH
