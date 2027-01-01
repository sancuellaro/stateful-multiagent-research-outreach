"""Role-fit subgraph nodes."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from langgraph.runtime import Runtime
from langgraph.types import Send

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.role_fit.evidence_port import (
    EmptyEvidenceSearchPort,
    EvidenceSearchPort,
    retrieve_matrix_row,
)
from multiagent_os.agents.role_fit.matching import snippet_supports_status
from multiagent_os.agents.role_fit.model import DefaultRoleFitModel, RoleFitModel
from multiagent_os.agents.role_fit.schemas import (
    MAX_CRITIC_REVISIONS,
    MAX_RETRIEVE_CONCURRENCY,
    AssessRowDraft,
    FitStrategy,
    RequirementWorkItem,
    RoleFitFailure,
)
from multiagent_os.agents.role_fit.state import RetrieveOneInput, RoleFitState
from multiagent_os.knowledge.role_adaptation import (
    apply_evidence_invariants,
    compute_role_fit_score,
)
from multiagent_os.knowledge.role_adaptation_schemas import (
    JobRequirements,
    RequirementCategory,
    RoleFitMatrixRow,
)

RouteAfterCritic = Literal["revise_assess", "score"]


def _fail(payload: RoleFitFailure) -> RoleFitState:
    return {"failure": payload.model_dump(mode="json")}


def _model(runtime: Runtime[ResearchRunContext]) -> RoleFitModel:
    ctx = runtime.context
    custom = getattr(ctx, "role_fit_model", None)
    return custom if custom is not None else DefaultRoleFitModel()


def _evidence_port(runtime: Runtime[ResearchRunContext]) -> EvidenceSearchPort:
    ctx = runtime.context
    port = getattr(ctx, "evidence_port", None)
    return port if port is not None else EmptyEvidenceSearchPort()


def _requirements(state: RoleFitState) -> JobRequirements:
    raw = state.get("job_requirements") or {}
    return JobRequirements.model_validate(raw)


def _work_items_from_requirements(req: JobRequirements) -> list[RequirementWorkItem]:
    items: list[RequirementWorkItem] = []
    for item in req.must_have:
        items.append(
            RequirementWorkItem(
                key=item.label,
                label=item.label,
                category="must_have",
                source_quote=item.source_quote,
            ),
        )
    for item in req.nice_to_have:
        items.append(
            RequirementWorkItem(
                key=item.label,
                label=item.label,
                category="nice_to_have",
                source_quote=item.source_quote,
            ),
        )
    for item in req.responsibilities:
        items.append(
            RequirementWorkItem(
                key=item.label,
                label=item.label,
                category="responsibility",
                source_quote=item.source_quote,
            ),
        )
    if req.work_authorization:
        wa = req.work_authorization
        items.append(
            RequirementWorkItem(
                key=wa.label,
                label=wa.label,
                category="work_authorization",
                source_quote=wa.source_quote,
            ),
        )
    if req.onsite_requirement:
        on = req.onsite_requirement
        items.append(
            RequirementWorkItem(
                key=on.label,
                label=on.label,
                category="onsite",
                source_quote=on.source_quote,
            ),
        )
    return items


async def validate_input(
    state: RoleFitState,
    runtime: Runtime[ResearchRunContext],
) -> RoleFitState:
    _ = runtime
    if not state.get("job_requirements"):
        return _fail(RoleFitFailure(code="input_invalid", message="job_requirements is required"))
    try:
        req = _requirements(state)
    except ValueError as exc:
        return _fail(RoleFitFailure(code="input_invalid", message=str(exc)))
    items = _work_items_from_requirements(req)
    if not items:
        return _fail(RoleFitFailure(code="input_invalid", message="no requirements to assess"))
    return {
        "work_items": [item.model_dump(mode="json") for item in items],
        "critic_revision_count": 0,
        "needs_critic_revision": False,
        "critic_notes": [],
    }


def route_retrieval(
    state: RoleFitState,
) -> list[Send] | Literal["assess"]:
    work_items = state.get("work_items") or []
    completed = set(state.get("completed_keys") or [])
    remaining = [w for w in work_items if w["key"] not in completed]
    if not remaining:
        return "assess"
    batch = remaining[:MAX_RETRIEVE_CONCURRENCY]
    sends: list[Send] = []
    for item in batch:
        work = RequirementWorkItem.model_validate(item)
        category: RequirementCategory = work.category
        sends.append(
            Send(
                "retrieve_one",
                RetrieveOneInput(
                    key=work.key,
                    label=work.label,
                    category=category,
                    source_quote=work.source_quote,
                ),
            )
        )
    return sends


async def retrieval_wave(
    state: RoleFitState,
    runtime: Runtime[ResearchRunContext],
) -> RoleFitState:
    _ = state, runtime
    return {}


async def retrieve_one(
    state: RetrieveOneInput,
    runtime: Runtime[ResearchRunContext],
) -> RoleFitState:
    port = _evidence_port(runtime)
    try:
        row = await retrieve_matrix_row(
            port,
            key=state["key"],
            label=state["label"],
            category=state["category"],
            source_quote=state.get("source_quote") or "",
        )
    except (ValueError, TypeError) as exc:
        return {
            "failure": RoleFitFailure(code="retrieval_failed", message=str(exc)).model_dump(),
            "completed_keys": [state["key"]],
        }
    return {
        "matrix_rows": [row.model_dump(mode="json")],
        "completed_keys": [state["key"]],
    }


def _matrix_from_state(state: RoleFitState) -> list[RoleFitMatrixRow]:
    if state.get("assess_rows"):
        return [RoleFitMatrixRow.model_validate(r) for r in state["assess_rows"]]
    return [RoleFitMatrixRow.model_validate(r) for r in state.get("matrix_rows") or []]


async def assess(
    state: RoleFitState,
    runtime: Runtime[ResearchRunContext],
) -> RoleFitState:
    if state.get("failure"):
        return {}
    base = _matrix_from_state(state)
    drafts = _model(runtime).assess_rows(base)
    return {"assess_rows": _drafts_to_matrix(drafts, base)}


def _drafts_to_matrix(
    drafts: list[AssessRowDraft],
    base: list[RoleFitMatrixRow],
) -> list[dict[str, Any]]:
    by_req = {row.requirement: row for row in base}
    rows: list[dict[str, Any]] = []
    for draft in drafts:
        template = by_req.get(draft.key)
        category = template.category if template else "must_have"
        rows.append(
            RoleFitMatrixRow(
                requirement=draft.key,
                category=category,
                status=draft.status,
                evidence_ids=list(draft.evidence_ids),
                rationale=draft.rationale,
            ).model_dump(mode="json"),
        )
    return rows


async def critic(
    state: RoleFitState,
    runtime: Runtime[ResearchRunContext],
) -> RoleFitState:
    if state.get("failure"):
        return {}
    port = _evidence_port(runtime)
    rows = [RoleFitMatrixRow.model_validate(r) for r in state.get("assess_rows") or []]
    notes: list[str] = list(state.get("critic_notes") or [])
    changed = False
    adjusted: list[RoleFitMatrixRow] = []
    for row in rows:
        new_row = row
        if row.status in {"met", "partial"}:
            verified = await port.filter_verified(list(row.evidence_ids))
            linked = [eid for eid in row.evidence_ids if eid in verified]
            if not linked:
                changed = True
                note = f"Critic: downgraded '{row.requirement}' — cited evidence not verified."
                notes.append(note)
                new_row = row.model_copy(
                    update={
                        "status": "gap",
                        "evidence_ids": [],
                        "rationale": note,
                    },
                )
            else:
                unsupported: list[uuid.UUID] = []
                for eid in linked:
                    snippet = await port.snippet_for(eid)
                    if not snippet_supports_status(
                        row.requirement,
                        row.status,
                        snippet=snippet,
                    ):
                        unsupported.append(eid)
                if unsupported:
                    changed = True
                    note = (
                        f"Critic: downgraded '{row.requirement}' — snippet does not support "
                        f"{row.status}."
                    )
                    notes.append(note)
                    new_row = row.model_copy(
                        update={
                            "status": "gap" if row.status == "met" else "partial",
                            "evidence_ids": [eid for eid in linked if eid not in unsupported],
                            "rationale": note,
                        },
                    )
                    if new_row.status == "partial" and not new_row.evidence_ids:
                        new_row = new_row.model_copy(update={"status": "gap"})
        adjusted.append(new_row)
    return {
        "assess_rows": [r.model_dump(mode="json") for r in adjusted],
        "critic_notes": notes,
        "needs_critic_revision": changed,
    }


async def revise_assess(
    state: RoleFitState,
    runtime: Runtime[ResearchRunContext],
) -> RoleFitState:
    if state.get("failure"):
        return {}
    rows = [RoleFitMatrixRow.model_validate(r) for r in state.get("assess_rows") or []]
    drafts = _model(runtime).revise_rows(rows, critic_notes=list(state.get("critic_notes") or []))
    return {
        "assess_rows": _drafts_to_matrix(drafts, rows),
        "critic_revision_count": int(state.get("critic_revision_count") or 0) + 1,
        "needs_critic_revision": False,
    }


def route_after_critic(state: RoleFitState) -> RouteAfterCritic:
    revisions = int(state.get("critic_revision_count") or 0)
    if state.get("needs_critic_revision") and revisions < MAX_CRITIC_REVISIONS:
        return "revise_assess"
    return "score"


async def score(
    state: RoleFitState,
    runtime: Runtime[ResearchRunContext],
) -> RoleFitState:
    _ = runtime
    if state.get("failure"):
        return {}
    rows = [RoleFitMatrixRow.model_validate(r) for r in state.get("assess_rows") or []]
    all_ids = [eid for row in rows for eid in row.evidence_ids]
    port = _evidence_port(runtime)
    verified = await port.filter_verified(all_ids)
    guarded = apply_evidence_invariants(rows, verified)
    value = compute_role_fit_score(guarded)
    return {
        "assess_rows": [r.model_dump(mode="json") for r in guarded],
        "fit_score": value,
        "verified_evidence_ids": [str(eid) for eid in verified],
    }


def _hard_blocker_active(req: JobRequirements, matrix: list[RoleFitMatrixRow]) -> bool:
    blocker_labels: list[str] = []
    if req.work_authorization:
        blocker_labels.append(req.work_authorization.label)
    if req.onsite_requirement:
        blocker_labels.append(req.onsite_requirement.label)
    for label in blocker_labels:
        for row in matrix:
            if row.requirement == label and row.status == "gap":
                return True
    return False


def _recommendation(
    req: JobRequirements,
    matrix: list[RoleFitMatrixRow],
    fit_score: float,
) -> Literal["apply", "apply_with_gap_plan", "skip"]:
    if _hard_blocker_active(req, matrix):
        return "skip"
    must_gaps = [r for r in matrix if r.category == "must_have" and r.status == "gap"]
    if must_gaps:
        if fit_score < 40.0:
            return "skip"
        return "apply_with_gap_plan"
    if fit_score < 55.0 and any(r.status == "gap" for r in matrix):
        return "apply_with_gap_plan"
    return "apply"


async def strategy(
    state: RoleFitState,
    runtime: Runtime[ResearchRunContext],
) -> RoleFitState:
    if state.get("failure"):
        return {}
    req = _requirements(state)
    matrix = [RoleFitMatrixRow.model_validate(r) for r in state.get("assess_rows") or []]
    fit_score = float(state.get("fit_score") or 0.0)
    recommendation = _recommendation(req, matrix, fit_score)
    gaps = [r.requirement for r in matrix if r.status == "gap"]
    strength_ids: list[uuid.UUID] = []
    for row in matrix:
        if row.status == "met":
            strength_ids.extend(row.evidence_ids)
    strength_ids = list(dict.fromkeys(strength_ids))[:5]
    model = _model(runtime)
    payload = FitStrategy(
        recommendation=recommendation,
        fit_score=fit_score,
        top_strengths=strength_ids,
        gaps=gaps,
        positioning_angle=model.positioning_angle(recommendation=recommendation, gaps=gaps),
        questions_to_ask=model.questions_to_ask(gaps=gaps),
    )
    return {"strategy": payload.model_dump(mode="json")}
