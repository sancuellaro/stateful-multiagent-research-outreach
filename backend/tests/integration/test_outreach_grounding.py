"""Outreach ground_check loads the verified catalog for the run workspace."""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from tests.factories import create_workspace_user

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.outreach.graph import build_outreach_graph
from multiagent_os.agents.outreach.model import ScriptedOutreachModel
from multiagent_os.agents.outreach.state import OutreachState
from multiagent_os.agents.outreach.tools import RecordingOutreachToolPort
from multiagent_os.agents.policies import make_policy_state
from multiagent_os.db.models import Evidence

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

_COMPANY_URL = "https://acme.example/about"


async def _seed_verified(
    admin_engine: AsyncEngine,
    *,
    workspace_id: uuid.UUID,
    summary: str,
) -> uuid.UUID:
    evidence_id = uuid.uuid4()
    async with AsyncSession(admin_engine) as session, session.begin():
        session.add(
            Evidence(
                id=evidence_id,
                workspace_id=workspace_id,
                title="Payment APIs",
                organization="Acme",
                status="verified",
                summary=summary,
            )
        )
    return evidence_id


def _state(evidence_id: uuid.UUID) -> OutreachState:
    return {
        "recipient_type": "cto",
        "channel": "email",
        "language": "en",
        "company_brief": {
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
        },
        "role_fit_strategy": {
            "recommendation": "apply",
            "fit_score": 72.0,
            "top_strengths": [str(evidence_id)],
            "gaps": [],
            "positioning_angle": "Payments depth",
            "questions_to_ask": [],
        },
        "verified_evidence_ids": [str(evidence_id)],
    }


def _context(workspace_id: uuid.UUID, user_id: uuid.UUID, evidence_id: uuid.UUID):
    model = ScriptedOutreachModel(
        evidence_id=evidence_id,
        company_url=_COMPANY_URL,
        follow_up_bodies={
            0: "Saw your payments APIs. I can share verified project evidence. Open to chat?",
            4: "Quick bump — curious how you scale ingestion.",
            9: "Last note — happy to share a short uptime case study.",
        },
    )
    port = RecordingOutreachToolPort()
    context = replace(
        ResearchRunContext(
            workspace_id=workspace_id,
            user_id=user_id,
            run_id=uuid.uuid4(),
        ),
        outreach_model=model,
        outreach_tool_port=port,
        policy_state=make_policy_state(),
    )
    return context, port


async def test_ground_check_loads_verified_catalog_from_the_workspace(
    admin_engine: AsyncEngine,
) -> None:
    tenant = await create_workspace_user(admin_engine, label="ground-ok")
    evidence_id = await _seed_verified(
        admin_engine,
        workspace_id=tenant.workspace_id,
        summary="Verified payment API delivery for similar systems.",
    )
    context, port = _context(tenant.workspace_id, tenant.user_id, evidence_id)
    result = await build_outreach_graph().ainvoke(_state(evidence_id), context=context)
    assert not result.get("failure")
    assert len(port.calls) == 3


async def test_other_workspace_evidence_is_not_loaded_into_the_catalog(
    admin_engine: AsyncEngine,
) -> None:
    tenant = await create_workspace_user(admin_engine, label="ground-tenant")
    other = await create_workspace_user(admin_engine, label="ground-foreign")
    own_id = await _seed_verified(
        admin_engine,
        workspace_id=tenant.workspace_id,
        summary="Verified payment API delivery for similar systems.",
    )
    foreign_id = await _seed_verified(
        admin_engine,
        workspace_id=other.workspace_id,
        summary="Foreign payment work.",
    )
    context, port = _context(tenant.workspace_id, tenant.user_id, own_id)
    context = replace(
        context,
        outreach_model=ScriptedOutreachModel(
            evidence_id=own_id,
            company_url=_COMPANY_URL,
            bad_claim_evidence=foreign_id,
            follow_up_bodies={
                0: "Saw your payments APIs. Open to chat?",
                4: "Quick bump — curious how you scale ingestion.",
                9: "Last note — happy to share a short uptime case study.",
            },
        ),
    )
    state = _state(own_id)
    state["verified_evidence_ids"] = [str(own_id), str(foreign_id)]
    result = await build_outreach_graph().ainvoke(state, context=context)
    failure = result.get("failure") or {}
    assert failure.get("code") == "lint_failed"
    message = str(failure.get("message"))
    assert str(foreign_id) in message
    assert "evidence_missing" in message or "evidence_wrong_workspace" in message
    assert port.calls == []
