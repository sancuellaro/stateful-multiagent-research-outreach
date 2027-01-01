"""CV tailoring graph nodes."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.cv_tailoring.assemble import assemble_document
from multiagent_os.agents.cv_tailoring.budget import DEFAULT_ONE_PAGE_CHAR_BUDGET
from multiagent_os.agents.cv_tailoring.items import TailoringItem, flatten_cv_document
from multiagent_os.agents.cv_tailoring.model import CvTailoringModel, DefaultCvTailoringModel
from multiagent_os.agents.cv_tailoring.schemas import TailoringFailure
from multiagent_os.agents.cv_tailoring.selection import order_items, select_items
from multiagent_os.agents.cv_tailoring.state import CvTailoringState
from multiagent_os.agents.cv_tailoring.target_analysis import analyze_target
from multiagent_os.agents.progress import emit_run_progress
from multiagent_os.cv.schema import Claim, CVDocument, EvidenceCatalog, EvidenceRecord
from multiagent_os.cv.verifier import (
    CvVerifierJudge,
    format_report_for_user,
    remediate_cv_document,
    verify_cv_document,
)

RouteAfterVerifier = Literal["human_approval", "rephrase", "remediate"]


def _fail(code: str, message: str) -> CvTailoringState:
    return {
        "failure": TailoringFailure(code=code, message=message).model_dump(mode="json"),
        "tailoring_complete": True,
    }


def _model(runtime: Runtime[ResearchRunContext]) -> CvTailoringModel:
    ctx = runtime.context
    custom = ctx.cv_tailoring_model
    if custom is not None:
        return custom
    return DefaultCvTailoringModel()


def _judge(runtime: Runtime[ResearchRunContext]) -> CvVerifierJudge | None:
    custom = runtime.context.cv_verifier_judge
    if custom is not None:
        return custom
    return None


def _catalog(state: CvTailoringState, workspace_id: uuid.UUID) -> EvidenceCatalog:
    records = [EvidenceRecord.model_validate(row) for row in (state.get("evidence_catalog") or [])]
    return EvidenceCatalog.from_records(records, workspace_id=workspace_id)


def _items_from_state(state: CvTailoringState) -> list[TailoringItem]:
    raw = state.get("all_items") or []
    items: list[TailoringItem] = []
    for row in raw:
        items.append(
            TailoringItem(
                item_id=row["item_id"],
                kind=row["kind"],
                claim_id=row["claim_id"],
                text=row["text"],
                evidence_ids=tuple(uuid.UUID(v) for v in row["evidence_ids"]),
                char_cost=int(row["char_cost"]),
                section_priority=int(row["section_priority"]),
            ),
        )
    return items


def _item_to_dict(item: TailoringItem) -> dict[str, Any]:
    return {
        "item_id": item.item_id,
        "kind": item.kind,
        "claim_id": item.claim_id,
        "text": item.text,
        "evidence_ids": [str(v) for v in item.evidence_ids],
        "char_cost": item.char_cost,
        "section_priority": item.section_priority,
    }


def _claim_by_id(state: CvTailoringState, claim_id: str) -> Claim | None:
    base = CVDocument.model_validate(state["base_document"])
    if base.headline and base.headline.id == claim_id:
        return base.headline
    for claim in base.summary_sentences:
        if claim.id == claim_id:
            return claim
    for group in base.skills_groups:
        for claim in group.items:
            if claim.id == claim_id:
                return claim
    for exp in base.experience:
        for claim in exp.bullets:
            if claim.id == claim_id:
                return claim
    return None


def _base_claim_texts(state: CvTailoringState) -> dict[str, str]:
    base = CVDocument.model_validate(state["base_document"])
    out: dict[str, str] = {}
    for claim in base._iter_claims():  # noqa: SLF001
        out[claim.id] = claim.text
    return out


async def analyze_target_node(
    state: CvTailoringState,
    runtime: Runtime[ResearchRunContext],
) -> CvTailoringState:
    emit_run_progress(phase="cv_tailoring", status="analyze_target", node="analyze_target")
    requirements = state.get("job_requirements") or {}
    analysis = analyze_target(requirements)
    base = CVDocument.model_validate(state["base_document"])
    items = flatten_cv_document(base)
    return {
        "target_analysis": analysis.model_dump(mode="json"),
        "all_items": [_item_to_dict(it) for it in items],
        "verifier_remediate_attempted": False,
        "verifier_round": 0,
    }


async def select_evidence_node(
    state: CvTailoringState,
    runtime: Runtime[ResearchRunContext],
) -> CvTailoringState:
    _ = runtime
    emit_run_progress(phase="cv_tailoring", status="select_evidence", node="select_evidence")
    from multiagent_os.agents.cv_tailoring.schemas import TargetAnalysis

    analysis = TargetAnalysis.model_validate(state.get("target_analysis") or {})
    budget = int(state.get("char_budget") or DEFAULT_ONE_PAGE_CHAR_BUDGET)
    items = _items_from_state(state)
    decisions, included = select_items(items, analysis, char_budget=budget)
    return {
        "selection_decisions": [d.model_dump(mode="json") for d in decisions],
        "included_item_ids": sorted(included),
    }


async def order_node(
    state: CvTailoringState,
    runtime: Runtime[ResearchRunContext],
) -> CvTailoringState:
    _ = runtime
    emit_run_progress(phase="cv_tailoring", status="order", node="order")
    from multiagent_os.agents.cv_tailoring.schemas import TargetAnalysis

    analysis = TargetAnalysis.model_validate(state.get("target_analysis") or {})
    items = _items_from_state(state)
    included = set(state.get("included_item_ids") or [])
    placements = order_items(items, included, analysis)
    queue = [p.item_id for p in sorted(placements, key=lambda x: x.position)]
    claim_ids: list[str] = []
    by_id = {it.item_id: it for it in items}
    for item_id in queue:
        item = by_id.get(item_id)
        if item and item.claim_id not in claim_ids:
            claim_ids.append(item.claim_id)
    return {
        "order_placements": [p.model_dump(mode="json") for p in placements],
        "rephrase_queue": claim_ids,
        "rephrase_index": 0,
        "rephrased_claims": {},
    }


async def rephrase_node(
    state: CvTailoringState,
    runtime: Runtime[ResearchRunContext],
) -> CvTailoringState:
    emit_run_progress(phase="cv_tailoring", status="rephrase", node="rephrase")
    queue = list(state.get("rephrase_queue") or [])
    repair_only = set(state.get("verifier_repair_queue") or [])
    index = int(state.get("rephrase_index") or 0)
    if index >= len(queue):
        return {}
    claim_id = queue[index]
    if repair_only and claim_id not in repair_only:
        return {"rephrase_index": index + 1}
    claim = _claim_by_id(state, claim_id)
    if claim is None:
        return {"rephrase_index": index + 1}
    catalog = _catalog(state, runtime.context.workspace_id)
    corpus_parts: list[str] = []
    for eid in claim.evidence_ids:
        row = catalog.get(eid)
        if row:
            corpus_parts.extend([row.title, row.organization, row.summary or ""])
    analysis = state.get("target_analysis") or {}
    allowed = list(analysis.get("jd_keywords") or [])
    model = _model(runtime)
    new_text = model.rephrase_claim(
        claim=claim,
        evidence_excerpt="\n".join(corpus_parts),
        jd_terms_allowed=allowed,
        verifier_feedback=state.get("verifier_feedback"),
    )
    rephrased = dict(state.get("rephrased_claims") or {})
    rephrased[claim_id] = new_text
    return {"rephrased_claims": rephrased, "rephrase_index": index + 1}


def route_after_rephrase(state: CvTailoringState) -> Literal["rephrase", "assemble"]:
    queue = state.get("rephrase_queue") or []
    index = int(state.get("rephrase_index") or 0)
    if index < len(queue):
        return "rephrase"
    return "assemble"


async def assemble_node(
    state: CvTailoringState,
    runtime: Runtime[ResearchRunContext],
) -> CvTailoringState:
    emit_run_progress(phase="cv_tailoring", status="assemble", node="assemble")
    base = CVDocument.model_validate(state["base_document"])
    catalog = _catalog(state, runtime.context.workspace_id)
    included = set(state.get("included_item_ids") or [])
    rephrased = dict(state.get("rephrased_claims") or {})
    tailored = assemble_document(
        base,
        included_item_ids=included,
        rephrased_claims=rephrased,
        catalog=catalog,
    )
    return {"tailored_document": tailored.model_dump(mode="json")}


async def verifier_node(
    state: CvTailoringState,
    runtime: Runtime[ResearchRunContext],
) -> CvTailoringState:
    emit_run_progress(phase="cv_tailoring", status="verify", node="verifier")
    doc = CVDocument.model_validate(state.get("tailored_document") or state["base_document"])
    catalog = _catalog(state, runtime.context.workspace_id)
    jd_keywords = list((state.get("target_analysis") or {}).get("jd_keywords") or [])
    report = await verify_cv_document(
        doc,
        catalog=catalog,
        workspace_id=runtime.context.workspace_id,
        judge=_judge(runtime),
        jd_keywords=jd_keywords,
    )
    issues = [issue for row in report.claim_results for issue in row.layer1_issues]
    for row in report.claim_results:
        if row.layer2 is not None and row.status == "blocked":
            issues.append(f"entailment:{row.layer2.verdict}:{row.layer2.reason}")
    feedback = format_report_for_user(report) if not report.all_pass else None
    verifier_round = int(state.get("verifier_round") or 0) + 1
    patch: CvTailoringState = {
        "verification_report": report.model_dump(mode="json"),
        "verifier_issues": issues,
        "verifier_passed": report.all_pass,
        "verifier_feedback": feedback,
        "artifact_verified": report.artifact_verified,
        "verifier_round": verifier_round,
    }
    if not report.all_pass and verifier_round == 1:
        blocked = report.blocked_claim_ids()
        repair_queue = [cid for cid in blocked if not cid.startswith("experience:")]
        patch["verifier_repair_queue"] = repair_queue
        patch["rephrase_index"] = 0
    return patch


def route_after_verifier(state: CvTailoringState) -> RouteAfterVerifier:
    if state.get("verifier_passed"):
        return "human_approval"
    verifier_round = int(state.get("verifier_round") or 0)
    if verifier_round <= 1:
        return "rephrase"
    if verifier_round == 2 and not state.get("verifier_remediate_attempted"):
        return "remediate"
    return "human_approval"


async def remediate_node(
    state: CvTailoringState,
    runtime: Runtime[ResearchRunContext],
) -> CvTailoringState:
    emit_run_progress(phase="cv_tailoring", status="remediate", node="remediate")
    doc = CVDocument.model_validate(state.get("tailored_document") or state["base_document"])
    catalog = _catalog(state, runtime.context.workspace_id)
    report = state.get("verification_report") or {}
    blocked = {
        row["claim_id"] for row in report.get("claim_results", []) if row.get("status") == "blocked"
    }
    blocked = {cid for cid in blocked if not cid.startswith("experience:")}
    original = _base_claim_texts(state)
    remediated, overrides = remediate_cv_document(
        doc,
        catalog=catalog,
        blocked_claim_ids=blocked,
        original_claim_text=original,
    )
    rephrased = dict(state.get("rephrased_claims") or {})
    for cid, text in overrides.items():
        if text.strip():
            rephrased[cid] = text
        else:
            rephrased.pop(cid, None)
    return {
        "verifier_remediate_attempted": True,
        "tailored_document": remediated.model_dump(mode="json"),
        "rephrased_claims": rephrased,
        "verifier_repair_queue": [],
    }


async def human_approval_node(
    state: CvTailoringState,
    runtime: Runtime[ResearchRunContext],
) -> CvTailoringState:
    emit_run_progress(phase="cv_tailoring", status="human_approval", node="human_approval")
    if not state.get("require_hitl_interrupt"):
        return {
            "tailoring_complete": True,
            "export_unlocked": bool(state.get("artifact_verified")),
        }
    payload = {
        "artifact_type": "tailored_cv",
        "target_job_id": str(CVDocument.model_validate(state["tailored_document"]).target_job_id),
        "verification_report": state.get("verification_report"),
        "artifact_verified": state.get("artifact_verified"),
    }
    _ = interrupt(payload)
    return {
        "tailoring_complete": True,
        "export_unlocked": bool(state.get("artifact_verified")),
    }
