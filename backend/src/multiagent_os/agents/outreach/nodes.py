"""Outreach subgraph nodes."""

from __future__ import annotations

import uuid
from typing import Literal, cast

from langgraph.runtime import Runtime

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.mcp_client import McpTransportError
from multiagent_os.agents.outreach.lint import find_banned_phrases, lint_draft
from multiagent_os.agents.outreach.model import DefaultOutreachModel, OutreachModel
from multiagent_os.agents.outreach.schemas import (
    FOLLOW_UP_DAYS,
    MAX_OUTREACH_REVISIONS,
    OutreachDraftPayload,
    OutreachFailure,
)
from multiagent_os.agents.outreach.state import OutreachState
from multiagent_os.agents.outreach.tools import default_outreach_tool_port
from multiagent_os.cv.schema import EvidenceCatalog
from multiagent_os.prompts.registry import get as get_prompt
from multiagent_os.research.schemas import CompanyBrief

RouteAfterCritique = Literal["revise", "ground_check"]
RouteAfterGround = Literal["save_draft", "revise", "__fail__"]
RouteAfterSave = Literal["choose_angle", "__end__"]


def _fail(payload: OutreachFailure) -> OutreachState:
    return {"failure": payload.model_dump(mode="json")}


def _model(runtime: Runtime[ResearchRunContext]) -> OutreachModel:
    custom = runtime.context.outreach_model
    return custom if custom is not None else DefaultOutreachModel()


def _verified_ids(state: OutreachState) -> set[uuid.UUID]:
    raw = state.get("verified_evidence_ids") or []
    return {uuid.UUID(str(item)) for item in raw}


def _company_urls(brief: CompanyBrief) -> set[str]:
    urls = set(brief.source_urls)
    for claim in [
        brief.product,
        brief.stage,
        *(brief.customers or []),
        *(brief.talking_points or []),
        *(brief.hiring_signals or []),
    ]:
        if claim and claim.source_url:
            urls.add(claim.source_url)
    return urls


def _follow_up_day(state: OutreachState) -> int:
    idx = int(state.get("follow_up_index") or 0)
    if idx >= len(FOLLOW_UP_DAYS):
        return FOLLOW_UP_DAYS[-1]
    return FOLLOW_UP_DAYS[idx]


async def validate_input(
    state: OutreachState,
    runtime: Runtime[ResearchRunContext],
) -> OutreachState:
    _ = runtime
    if not state.get("company_brief"):
        return _fail(OutreachFailure(code="input_invalid", message="company_brief required"))
    strategy = state.get("role_fit_strategy") or {}
    if strategy.get("recommendation") == "skip":
        return _fail(OutreachFailure(code="skip_strategy", message="fit strategy is skip"))
    for key in ("recipient_type", "channel", "language"):
        if not state.get(key):
            return _fail(OutreachFailure(code="input_invalid", message=f"{key} required"))
    if state.get("language") == "es" and state.get("spanish_formality") not in {"tu", "usted"}:
        return _fail(
            OutreachFailure(
                code="input_invalid",
                message="spanish_formality must be tu or usted for es",
            ),
        )
    verified = state.get("verified_evidence_ids") or []
    strategy_strengths = strategy.get("top_strengths") or []
    if not verified and not strategy_strengths:
        return _fail(
            OutreachFailure(code="input_invalid", message="verified_evidence_ids required"),
        )
    merged = list(dict.fromkeys([*verified, *strategy_strengths]))
    _ = get_prompt("outreach_writer")
    return {
        "follow_up_index": int(state.get("follow_up_index") or 0),
        "prior_bodies": list(state.get("prior_bodies") or []),
        "saved_draft_ids": list(state.get("saved_draft_ids") or []),
        "revision_count": 0,
        "verified_evidence_ids": merged,
    }


async def choose_angle(
    state: OutreachState,
    runtime: Runtime[ResearchRunContext],
) -> OutreachState:
    if state.get("failure"):
        return {}
    brief = CompanyBrief.model_validate(state["company_brief"])
    strategy = state.get("role_fit_strategy") or {}
    strengths = strategy.get("top_strengths") or state.get("verified_evidence_ids") or []
    proof = uuid.UUID(str(strengths[0]))
    product_text = brief.product.text if brief.product else brief.company_name
    url = (brief.product.source_url if brief.product and brief.product.source_url else None) or (
        brief.source_urls[0] if brief.source_urls else ""
    )
    angle = _model(runtime).choose_angle(
        recipient_type=state["recipient_type"],
        channel=state["channel"],
        language=state["language"],
        company_product=product_text,
        company_source_url=url,
        proof_evidence_id=proof,
        follow_up_day=_follow_up_day(state),
        prior_bodies=list(state.get("prior_bodies") or []),
    )
    return {
        "angle": angle.model_dump(mode="json"),
        "revision_count": 0,
        "needs_revision": False,
        "critique_issues": [],
        "lint_errors": [],
    }


async def draft(
    state: OutreachState,
    runtime: Runtime[ResearchRunContext],
) -> OutreachState:
    if state.get("failure"):
        return {}
    from multiagent_os.agents.outreach.schemas import OutreachAngle

    angle = OutreachAngle.model_validate(state["angle"])
    banned_retry = int(state.get("revision_count") or 0) > 0
    payload = _model(runtime).draft_message(
        angle=angle,
        channel=state["channel"],
        language=state["language"],
        follow_up_day=_follow_up_day(state),
        banned_retry=banned_retry,
    )
    return {"draft": payload.model_dump(mode="json")}


async def critique(
    state: OutreachState,
    runtime: Runtime[ResearchRunContext],
) -> OutreachState:
    if state.get("failure"):
        return {}
    payload = OutreachDraftPayload.model_validate(state["draft"])
    issues = list(_model(runtime).critique(payload))
    issues.extend(
        find_banned_phrases(
            payload.body,
            language=state["language"],
        ),
    )
    return {"critique_issues": issues, "needs_revision": bool(issues)}


def route_after_critique(state: OutreachState) -> RouteAfterCritique:
    if state.get("failure"):
        return "ground_check"
    revisions = int(state.get("revision_count") or 0)
    if state.get("needs_revision") and revisions < MAX_OUTREACH_REVISIONS:
        return "revise"
    return "ground_check"


async def revise(
    state: OutreachState,
    runtime: Runtime[ResearchRunContext],
) -> OutreachState:
    if state.get("failure"):
        return {}
    _ = runtime
    payload = OutreachDraftPayload.model_validate(state["draft"])
    body = payload.body
    for issue in state.get("critique_issues") or []:
        if "writing to express" in issue:
            body = body.replace("I am writing to express my interest.", "").strip()
    cleaned = payload.model_copy(update={"body": body or payload.body})
    return {
        "draft": cleaned.model_dump(mode="json"),
        "revision_count": int(state.get("revision_count") or 0) + 1,
        "needs_revision": False,
        "critique_issues": [],
    }


async def _verified_catalog(runtime: Runtime[ResearchRunContext]) -> EvidenceCatalog:
    catalog = runtime.context.evidence_catalog
    if catalog is not None:
        return catalog
    from multiagent_os.cv.evidence_load import load_verified_evidence_catalog
    from multiagent_os.db.session import tenant_session

    async with tenant_session(runtime.context.workspace_id) as session:
        return await load_verified_evidence_catalog(
            session,
            workspace_id=runtime.context.workspace_id,
        )


async def ground_check(
    state: OutreachState,
    runtime: Runtime[ResearchRunContext],
) -> OutreachState:
    if state.get("failure"):
        return {}
    payload = OutreachDraftPayload.model_validate(state["draft"])
    brief = CompanyBrief.model_validate(state["company_brief"])
    try:
        catalog = await _verified_catalog(runtime)
    except Exception as exc:
        return _fail(
            OutreachFailure(
                code="lint_failed",
                message=f"evidence catalog unavailable: {exc}",
            ),
        )
    cleaned, errors = lint_draft(
        payload,
        channel=state["channel"],
        language=state["language"],
        verified_evidence=_verified_ids(state),
        company_urls=_company_urls(brief),
        prior_bodies=list(state.get("prior_bodies") or []),
        evidence_catalog=catalog,
        workspace_id=runtime.context.workspace_id,
    )
    if cleaned is None:
        return {"lint_errors": errors, "needs_revision": bool(errors)}
    return {"draft": cleaned.model_dump(mode="json"), "lint_errors": [], "needs_revision": False}


def route_after_ground(state: OutreachState) -> RouteAfterGround:
    if state.get("failure"):
        return "__fail__"
    if state.get("lint_errors"):
        revisions = int(state.get("revision_count") or 0)
        if revisions < MAX_OUTREACH_REVISIONS:
            return "revise"
        return "__fail__"
    return "save_draft"


async def fail_lint(
    state: OutreachState,
    runtime: Runtime[ResearchRunContext],
) -> OutreachState:
    _ = runtime
    errors = state.get("lint_errors") or state.get("critique_issues") or []
    return _fail(OutreachFailure(code="lint_failed", message="; ".join(errors)))


async def save_draft(
    state: OutreachState,
    runtime: Runtime[ResearchRunContext],
) -> OutreachState:
    if state.get("failure"):
        return {}
    payload = OutreachDraftPayload.model_validate(state["draft"])
    from multiagent_os.agents.policies import idempotency_key, merge_idempotent, record_tool_call

    port = default_outreach_tool_port(runtime.context)
    follow_up_day = _follow_up_day(state)
    ctx = runtime.context
    dedupe_key = idempotency_key(ctx.run_id, "outreach", "save_draft", follow_up_day)
    existing = set(state.get("idempotency_keys") or [])
    if dedupe_key in existing:
        return {"follow_up_index": int(state.get("follow_up_index") or 0) + 1}
    args = {
        "channel": state["channel"],
        "recipient_type": state["recipient_type"],
        "language": state["language"],
        "spanish_formality": state.get("spanish_formality"),
        "subject": payload.subject,
        "body": payload.body,
        "claims": [c.model_dump(mode="json") for c in payload.claims],
        "rationale": payload.rationale,
        "follow_up_day": follow_up_day,
    }
    try:
        record_tool_call(
            runtime,
            tool="save_outreach_draft",
            arguments={**args, "body": "<redacted>"},
            agent="outreach",
            node="save_draft",
        )
        result = await port.save_draft(args)
    except McpTransportError:
        raise
    except (ValueError, TypeError) as exc:
        from multiagent_os.observability.trajectory import record_tool_trajectory

        record_tool_trajectory(
            agent="outreach",
            node="save_draft",
            tool="save_outreach_draft",
            arguments={"follow_up_day": follow_up_day},
            status="error",
        )
        return _fail(OutreachFailure(code="save_failed", message=str(exc)))
    draft_id = str(result.get("draft_id", ""))
    ids = list(state.get("saved_draft_ids") or [])
    if draft_id:
        ids.append(draft_id)
    bodies = list(state.get("prior_bodies") or [])
    bodies.append(payload.body)
    patch: dict[str, object] = {
        "saved_draft_ids": ids,
        "prior_bodies": bodies,
        "follow_up_index": int(state.get("follow_up_index") or 0) + 1,
    }
    if follow_up_day == 0:
        patch["primary_approval_artifact"] = {
            "channel": state["channel"],
            "language": state["language"],
            "subject": payload.subject,
            "body": payload.body,
            "recipient_type": state["recipient_type"],
        }
        patch["primary_approval_version"] = 1
    return cast(OutreachState, merge_idempotent(state, key=dedupe_key, patch=patch))


def route_after_save(state: OutreachState) -> RouteAfterSave:
    idx = int(state.get("follow_up_index") or 0)
    if idx >= len(FOLLOW_UP_DAYS):
        return "__end__"
    return "choose_angle"
