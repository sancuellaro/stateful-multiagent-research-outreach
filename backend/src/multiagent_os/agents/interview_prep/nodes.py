"""Interview prep subgraph nodes."""

from __future__ import annotations

import uuid
from typing import Literal

from langgraph.runtime import Runtime
from langgraph.types import Send

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.interview_prep.gather import build_coverage_plan, build_gather_bundle
from multiagent_os.agents.interview_prep.knowledge_port import (
    EmptyKnowledgeChunkPort,
    KnowledgeChunkPort,
)
from multiagent_os.agents.interview_prep.model import DefaultInterviewPrepModel, InterviewPrepModel
from multiagent_os.agents.interview_prep.quality import final_disclaimer, quality_check_questions
from multiagent_os.agents.interview_prep.schemas import (
    CategoryPlanItem,
    GatherBundle,
    InterviewPrepFailure,
    InterviewQuestionDraft,
    StudyChunkLink,
)
from multiagent_os.agents.interview_prep.state import GenerateCategoryInput, InterviewPrepState
from multiagent_os.agents.role_fit.evidence_port import EmptyEvidenceSearchPort, EvidenceSearchPort


def _fail(payload: InterviewPrepFailure) -> InterviewPrepState:
    return {"failure": payload.model_dump(mode="json"), "interview_prep_complete": True}


def _model(runtime: Runtime[ResearchRunContext]) -> InterviewPrepModel:
    ctx = runtime.context
    custom = getattr(ctx, "interview_prep_model", None)
    return custom if custom is not None else DefaultInterviewPrepModel()


def _evidence_port(runtime: Runtime[ResearchRunContext]) -> EvidenceSearchPort:
    port = getattr(runtime.context, "evidence_port", None)
    return port if port is not None else EmptyEvidenceSearchPort()


def _knowledge_port(runtime: Runtime[ResearchRunContext]) -> KnowledgeChunkPort:
    port = getattr(runtime.context, "knowledge_chunk_port", None)
    return port if port is not None else EmptyKnowledgeChunkPort()


async def gather(
    state: InterviewPrepState,
    runtime: Runtime[ResearchRunContext],
) -> InterviewPrepState:
    try:
        bundle = build_gather_bundle(
            job_requirements=state.get("job_requirements") or {},
            company_brief=state.get("company_brief") or {},
            role_fit_matrix=list(state.get("role_fit_matrix") or []),
            role_fit_strategy=state.get("role_fit_strategy") or {},
            past_weak_spots=list(state.get("past_weak_spots") or []),
        )
    except ValueError as exc:
        return _fail(InterviewPrepFailure(code="input_invalid", message=str(exc)))
    knowledge = _knowledge_port(runtime)
    study_links: dict[str, list[StudyChunkLink]] = {}
    topics = set(
        bundle.requirement_topics
        + bundle.responsibility_topics
        + bundle.fit_gaps
        + bundle.weak_spots
        + bundle.gap_row_topics,
    )
    for topic in list(topics)[:16]:
        hits = await knowledge.search_chunks(topic, limit=3)
        if hits:
            study_links[topic] = hits
    enriched = bundle.model_copy(update={"study_links_by_topic": study_links})
    return {"gather_bundle": enriched.model_dump(mode="json")}


async def plan_coverage(
    state: InterviewPrepState,
    runtime: Runtime[ResearchRunContext],
) -> InterviewPrepState:
    _ = runtime
    if state.get("failure"):
        return {}
    raw = state.get("gather_bundle") or {}
    bundle = GatherBundle.model_validate(raw)
    plan = build_coverage_plan(bundle)
    return {"coverage_plan": plan, "completed_categories": []}


async def generate_wave(
    state: InterviewPrepState,
    runtime: Runtime[ResearchRunContext],
) -> InterviewPrepState:
    _ = state, runtime
    return {}


def route_generate(
    state: InterviewPrepState,
) -> list[Send] | Literal["dedupe"]:
    if state.get("failure"):
        return "dedupe"
    done = set(state.get("completed_categories") or [])
    gather_bundle = state.get("gather_bundle") or {}
    pending = [item for item in state.get("coverage_plan") or [] if item["category"] not in done]
    if not pending:
        return "dedupe"
    return [
        Send(
            "generate_category",
            GenerateCategoryInput(
                category=str(item["category"]),
                plan_item=item,
                gather_bundle=gather_bundle,
            ),
        )
        for item in pending
    ]


async def generate_category(
    state: GenerateCategoryInput,
    runtime: Runtime[ResearchRunContext],
) -> InterviewPrepState:
    bundle = GatherBundle.model_validate(state["gather_bundle"])
    plan = CategoryPlanItem.model_validate(state["plan_item"])
    study_raw = bundle.study_links_by_topic
    study_links = {
        key: [StudyChunkLink.model_validate(link) for link in links]
        for key, links in study_raw.items()
    }
    try:
        drafts = _model(runtime).generate_for_category(
            bundle=bundle,
            plan=plan,
            study_links=study_links,
        )
    except (ValueError, TypeError) as exc:
        return {
            "failure": InterviewPrepFailure(code="generate_failed", message=str(exc)).model_dump(
                mode="json",
            ),
            "completed_categories": [plan.category],
        }
    serialized = [d.model_dump(mode="json") for d in drafts]
    return {
        "generated_questions": serialized,
        "completed_categories": [plan.category],
    }


async def dedupe(
    state: InterviewPrepState,
    runtime: Runtime[ResearchRunContext],
) -> InterviewPrepState:
    _ = runtime
    if state.get("failure") and not state.get("generated_questions"):
        return {}
    drafts = [
        InterviewQuestionDraft.model_validate(row) for row in state.get("generated_questions") or []
    ]
    from multiagent_os.agents.interview_prep.quality import dedupe_questions

    return {"generated_questions": [d.model_dump(mode="json") for d in dedupe_questions(drafts)]}


async def quality_check(
    state: InterviewPrepState,
    runtime: Runtime[ResearchRunContext],
) -> InterviewPrepState:
    if state.get("failure") and not state.get("generated_questions"):
        return {"interview_prep_complete": True}
    port = _evidence_port(runtime)
    drafts = [
        InterviewQuestionDraft.model_validate(row) for row in state.get("generated_questions") or []
    ]
    candidate_ids: list[uuid.UUID] = []
    for row in drafts:
        candidate_ids.extend(row.evidence_ids)
        if row.star_outline:
            candidate_ids.extend(row.star_outline.evidence_ids)
    bundle = GatherBundle.model_validate(state.get("gather_bundle") or {})
    candidate_ids.extend(bundle.strength_evidence_ids)
    verified = await port.filter_verified(candidate_ids)
    questions = await quality_check_questions(drafts, verified_evidence=verified)
    if not questions and drafts:
        return _fail(
            InterviewPrepFailure(
                code="quality_failed",
                message="no questions passed evidence-backed quality checks",
            ),
        )
    return {
        "questions": [q.model_dump(mode="json") for q in questions],
        "disclaimer": final_disclaimer(),
        "interview_prep_complete": True,
    }
