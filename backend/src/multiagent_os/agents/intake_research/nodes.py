"""Intake / research subgraph node implementations."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from langgraph.runtime import Runtime

from multiagent_os.agents.context import ResearchRunContext
from multiagent_os.agents.intake_research.model import DefaultIntakeModel, IntakeModel
from multiagent_os.agents.intake_research.schemas import (
    ALLOWED_INTAKE_TOOLS,
    MAX_RESEARCH_ITERATIONS,
    IntakeFailure,
    ResearchQuestion,
    ToolCallPlan,
)
from multiagent_os.agents.intake_research.state import IntakeResearchState
from multiagent_os.agents.intake_research.tools import ResearchToolPort, default_tool_port
from multiagent_os.agents.intake_research.url_policy import (
    extract_domain_candidates,
    is_url_allowed,
)
from multiagent_os.agents.mcp_client import McpTransportError
from multiagent_os.knowledge.jd_validation import (
    InvalidJobDescriptionError,
    validate_job_requirements,
)
from multiagent_os.knowledge.role_adaptation_schemas import JobRequirements
from multiagent_os.research.schemas import CompanyBrief, CompanyBriefDraft
from multiagent_os.research.validation import validate_company_brief


def _model(runtime: Runtime[ResearchRunContext]) -> IntakeModel:
    ctx = runtime.context
    if ctx.intake_model is not None:
        return ctx.intake_model
    return DefaultIntakeModel()


def _tools(runtime: Runtime[ResearchRunContext]) -> ResearchToolPort:
    return default_tool_port(runtime.context)


def _fail(code: IntakeFailure) -> IntakeResearchState:
    return {"failure": code.model_dump(mode="json")}


async def validate_input(
    state: IntakeResearchState,
    runtime: Runtime[ResearchRunContext],
) -> IntakeResearchState:
    jd = (state.get("job_description_text") or "").strip()
    company = (state.get("company_name") or "").strip()
    if len(jd) < 20:
        return _fail(
            IntakeFailure(code="input_invalid", message="job_description_text is too short")
        )
    if not company:
        return _fail(IntakeFailure(code="input_invalid", message="company_name is required"))
    domains = list(
        state.get("company_domains") or extract_domain_candidates(company, []),
    )
    return {
        "user_urls": list(state.get("user_urls") or []),
        "company_domains": domains,
        "research_iterations": 0,
        "validate_repairs": 0,
        "page_texts": {},
        "tool_trace": [],
        "questions": [],
        "unanswered_questions": [],
    }


async def parse_jd(
    state: IntakeResearchState,
    runtime: Runtime[ResearchRunContext],
) -> IntakeResearchState:
    if state.get("failure"):
        return {}
    jd = state["job_description_text"]
    try:
        draft = _model(runtime).parse_jd(jd)
        requirements = validate_job_requirements(draft, jd)
    except (InvalidJobDescriptionError, ValueError) as exc:
        return _fail(IntakeFailure(code="validation_failed", message=str(exc)))
    return {"job_requirements": requirements.model_dump(mode="json")}


async def plan_research(
    state: IntakeResearchState,
    runtime: Runtime[ResearchRunContext],
) -> IntakeResearchState:
    if state.get("failure"):
        return {}
    title = state.get("job_requirements", {}).get("title", "role")
    questions = _model(runtime).plan_questions(
        company_name=state["company_name"],
        job_title=str(title),
    )
    payload = [q.model_dump(mode="json") for q in questions]
    return {
        "questions": payload,
        "unanswered_questions": [q.text for q in questions],
    }


def _questions(state: IntakeResearchState) -> list[ResearchQuestion]:
    return [ResearchQuestion.model_validate(q) for q in state.get("questions") or []]


def _save_questions(
    questions: list[ResearchQuestion],
) -> tuple[list[dict[str, Any]], list[str]]:
    unanswered = [q.text for q in questions if not q.answered]
    return [q.model_dump(mode="json") for q in questions], unanswered


async def research_loop(
    state: IntakeResearchState,
    runtime: Runtime[ResearchRunContext],
) -> IntakeResearchState:
    if state.get("failure"):
        return {}
    iterations = int(state.get("research_iterations") or 0) + 1
    questions = _questions(state)
    pending = next((q for q in questions if not q.answered), None)
    if pending is None:
        return {"research_iterations": iterations}

    plan = _model(runtime).choose_tool(
        pending,
        company_name=state["company_name"],
        user_urls=list(state.get("user_urls") or []),
    )
    if plan is None or plan.tool not in ALLOWED_INTAKE_TOOLS:
        pending.answered = True
        q_payload, unanswered = _save_questions(questions)
        return {
            "research_iterations": iterations,
            "questions": q_payload,
            "unanswered_questions": unanswered,
            "failure": IntakeFailure(
                code="tool_denied", message="Tool choice outside allowlist"
            ).model_dump(),
        }

    try:
        result = await _execute_tool_plan(state, runtime, plan)
    except McpTransportError:
        raise
    except Exception as exc:
        return _fail(IntakeFailure(code="tool_denied", message=str(exc)[:500]))

    trace = list(state.get("tool_trace") or [])
    trace.append({"tool": plan.tool, "question_id": pending.id, "arguments": plan.arguments})
    pending.answered = True
    q_payload, unanswered = _save_questions(questions)

    update: IntakeResearchState = {
        "research_iterations": iterations,
        "questions": q_payload,
        "unanswered_questions": unanswered,
        "tool_trace": trace,
    }
    if result is not None:
        pages = dict(state.get("page_texts") or {})
        pages.update(result)
        update["page_texts"] = pages
    return update


async def _execute_tool_plan(
    state: IntakeResearchState,
    runtime: Runtime[ResearchRunContext],
    plan: ToolCallPlan,
) -> dict[str, str] | None:
    user_urls = list(state.get("user_urls") or [])
    domains = list(state.get("company_domains") or [])
    args = dict(plan.arguments)
    if plan.tool == "fetch_public_page":
        url = str(args.get("url", ""))
        if not is_url_allowed(url, user_urls=user_urls, company_domains=domains):
            msg = f"URL not allowed by intake policy: {url}"
            raise ValueError(msg)
    port = _tools(runtime)
    from multiagent_os.agents.policies import record_tool_call

    record_tool_call(
        runtime,
        tool=plan.tool,
        arguments=args,
        agent="intake_research",
        node="research_loop",
    )
    try:
        payload = await port.call(plan.tool, args)
    except (ValueError, TypeError, OSError) as exc:
        from multiagent_os.observability.trajectory import record_tool_trajectory

        record_tool_trajectory(
            agent="intake_research",
            node="research_loop",
            tool=plan.tool,
            arguments=args,
            status="error",
        )
        raise exc
    if plan.tool == "fetch_public_page":
        text = str(payload.get("wrapped_content") or "")
        final_url = str(payload.get("final_url") or args.get("url", ""))
        return {final_url: text}
    return None


def route_after_research_loop(state: IntakeResearchState) -> Literal["research_loop", "synthesize"]:
    if state.get("failure"):
        return "synthesize"
    iterations = int(state.get("research_iterations") or 0)
    unanswered = state.get("unanswered_questions") or []
    if iterations >= MAX_RESEARCH_ITERATIONS or not unanswered:
        return "synthesize"
    return "research_loop"


async def synthesize(
    state: IntakeResearchState,
    runtime: Runtime[ResearchRunContext],
) -> IntakeResearchState:
    if state.get("failure") and state["failure"].get("code") == "max_iterations":
        return {
            "unanswered_questions": list(state.get("unanswered_questions") or []),
        }
    if state.get("failure"):
        return {}
    pages = dict(state.get("page_texts") or {})
    source_urls = list(pages.keys()) or list(state.get("user_urls") or [])
    draft = _model(runtime).synthesize_brief(
        company_name=state["company_name"],
        pages=pages,
        source_urls=source_urls,
    )
    fetched_at = datetime.now(UTC)
    try:
        brief = validate_company_brief(
            draft,
            company_name=state["company_name"],
            pages=pages,
            source_urls=source_urls,
            fetched_at=fetched_at,
        )
    except ValueError as exc:
        return _fail(IntakeFailure(code="validation_failed", message=str(exc)))
    return {
        "company_brief": brief.model_dump(mode="json"),
        "synthesis_draft": draft.model_dump(mode="json"),
    }


async def validate_output(
    state: IntakeResearchState,
    runtime: Runtime[ResearchRunContext],
) -> IntakeResearchState:
    if state.get("failure"):
        return {}
    try:
        JobRequirements.model_validate(state.get("job_requirements"))
        CompanyBrief.model_validate(state.get("company_brief"))
    except ValueError as exc:
        repairs = int(state.get("validate_repairs") or 0)
        if repairs >= 1:
            return _fail(IntakeFailure(code="validation_failed", message=str(exc)))
        return {"validate_repairs": repairs + 1, "_validation_error": str(exc)}
    return {}


async def repair_output(
    state: IntakeResearchState,
    runtime: Runtime[ResearchRunContext],
) -> IntakeResearchState:
    error = str(state.get("_validation_error") or "unknown")
    fixed = _model(runtime).repair_validation([error])
    if fixed is None:
        return _fail(IntakeFailure(code="validation_failed", message=error))
    try:
        draft = CompanyBriefDraft.model_validate(fixed)
        pages = dict(state.get("page_texts") or {})
        brief = validate_company_brief(
            draft,
            company_name=state["company_name"],
            pages=pages,
            source_urls=list(pages.keys()),
            fetched_at=datetime.now(UTC),
        )
    except ValueError as exc:
        return _fail(IntakeFailure(code="validation_failed", message=str(exc)))
    return {"company_brief": brief.model_dump(mode="json")}


def route_after_validate(state: IntakeResearchState) -> Literal["repair_output", "__end__"]:
    if state.get("failure"):
        return "__end__"
    if state.get("_validation_error"):
        return "repair_output"
    return "__end__"
