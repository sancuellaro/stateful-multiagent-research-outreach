"""Scriptable intake model (production uses deterministic mock; tests inject scripts)."""

from __future__ import annotations

from typing import Any, Protocol

from multiagent_os.agents.intake_research.schemas import ResearchQuestion, ToolCallPlan
from multiagent_os.knowledge.role_adaptation_schemas import JobRequirementsDraft, QuotedItem
from multiagent_os.research.schemas import CompanyBriefDraft, SourcedClaim


class IntakeModel(Protocol):
    def parse_jd(self, jd_text: str) -> JobRequirementsDraft: ...

    def plan_questions(
        self,
        *,
        company_name: str,
        job_title: str,
    ) -> list[ResearchQuestion]: ...

    def choose_tool(
        self,
        question: ResearchQuestion,
        *,
        company_name: str,
        user_urls: list[str],
    ) -> ToolCallPlan | None: ...

    def synthesize_brief(
        self,
        *,
        company_name: str,
        pages: dict[str, str],
        source_urls: list[str],
    ) -> CompanyBriefDraft: ...

    def repair_validation(self, errors: list[str]) -> dict[str, Any] | None: ...


class ScriptedIntakeModel:
    """Deterministic model driven by explicit scripts (unit tests)."""

    def __init__(
        self,
        *,
        jd_title: str = "Engineer",
        tool_plans: dict[str, ToolCallPlan] | None = None,
        synthesize: CompanyBriefDraft | None = None,
        repair_payload: dict[str, Any] | None = None,
    ) -> None:
        self._jd_title = jd_title
        self._tool_plans = tool_plans or {}
        self._synthesize = synthesize
        self._repair_payload = repair_payload

    def parse_jd(self, jd_text: str) -> JobRequirementsDraft:
        title = self._jd_title if self._jd_title in jd_text else "Role"
        return JobRequirementsDraft(
            title=title,
            must_have=[
                QuotedItem(label="Python", source_quote="Python"),
            ],
        )

    def plan_questions(
        self,
        *,
        company_name: str,
        job_title: str,
    ) -> list[ResearchQuestion]:
        _ = company_name
        return [
            ResearchQuestion(id="product", text=f"What does {company_name} build?"),
            ResearchQuestion(id="kb", text=f"Prior knowledge on {job_title}?"),
            ResearchQuestion(id="hiring", text="Recent hiring signals?"),
            ResearchQuestion(id="extra1", text="Unused question 1?"),
            ResearchQuestion(id="extra2", text="Unused question 2?"),
            ResearchQuestion(id="extra3", text="Unused question 3?"),
            ResearchQuestion(id="extra4", text="Unused question 4?"),
        ]

    def choose_tool(
        self,
        question: ResearchQuestion,
        *,
        company_name: str,
        user_urls: list[str],
    ) -> ToolCallPlan | None:
        _ = company_name
        if question.id in self._tool_plans:
            return self._tool_plans[question.id]
        if question.id == "product" and user_urls:
            return ToolCallPlan(tool="fetch_public_page", arguments={"url": user_urls[0]})
        if question.id == "kb":
            return ToolCallPlan(
                tool="search_my_knowledge",
                arguments={"query": "payments platform", "k": 3},
            )
        if question.id == "hiring":
            return ToolCallPlan(
                tool="research_company",
                arguments={"company_name": company_name, "urls": user_urls, "use_search": False},
            )
        return ToolCallPlan(tool="search_my_knowledge", arguments={"query": question.text, "k": 2})

    def synthesize_brief(
        self,
        *,
        company_name: str,
        pages: dict[str, str],
        source_urls: list[str],
    ) -> CompanyBriefDraft:
        _ = pages, source_urls
        if self._synthesize is not None:
            return self._synthesize
        quote = next(iter(pages.values()), "We build collaboration software.")
        url = source_urls[0] if source_urls else None
        return CompanyBriefDraft(
            product=SourcedClaim(
                text=f"{company_name} product",
                source_url=url,
                source_quote=quote[:200],
                inferred=False,
            ),
        )

    def repair_validation(self, errors: list[str]) -> dict[str, Any] | None:
        _ = errors
        return self._repair_payload


class DefaultIntakeModel:
    """Minimal deterministic parser when LLM_PROVIDER=mock in worker tests."""

    def parse_jd(self, jd_text: str) -> JobRequirementsDraft:
        first_line = jd_text.strip().splitlines()[0] if jd_text.strip() else "Role"
        return JobRequirementsDraft(title=first_line[:80], must_have=[])

    def plan_questions(
        self,
        *,
        company_name: str,
        job_title: str,
    ) -> list[ResearchQuestion]:
        return [
            ResearchQuestion(id="product", text=f"What does {company_name} build?"),
            ResearchQuestion(id="fit", text=f"Requirements for {job_title}?"),
        ]

    def choose_tool(
        self,
        question: ResearchQuestion,
        *,
        company_name: str,
        user_urls: list[str],
    ) -> ToolCallPlan | None:
        if question.id == "product" and user_urls:
            return ToolCallPlan(tool="fetch_public_page", arguments={"url": user_urls[0]})
        return ToolCallPlan(
            tool="research_company",
            arguments={"company_name": company_name, "urls": user_urls or []},
        )

    def synthesize_brief(
        self,
        *,
        company_name: str,
        pages: dict[str, str],
        source_urls: list[str],
    ) -> CompanyBriefDraft:
        body = next(iter(pages.values()), company_name)
        return CompanyBriefDraft(
            product=SourcedClaim(text=company_name, source_quote=body[:120], inferred=True),
        )

    def repair_validation(self, errors: list[str]) -> dict[str, Any] | None:
        _ = errors
        return None
