"""Scriptable interview question generation (tests inject; default is deterministic)."""

from __future__ import annotations

from typing import Protocol

from multiagent_os.agents.interview_prep.schemas import (
    CategoryPlanItem,
    GatherBundle,
    InterviewCategory,
    InterviewQuestionDraft,
    QuestionSource,
    StarOutline,
    StudyChunkLink,
)


class InterviewPrepModel(Protocol):
    def generate_for_category(
        self,
        *,
        bundle: GatherBundle,
        plan: CategoryPlanItem,
        study_links: dict[str, list[StudyChunkLink]],
    ) -> list[InterviewQuestionDraft]: ...


def _links_for_topics(
    topics: list[str],
    study_links: dict[str, list[StudyChunkLink]],
) -> list[StudyChunkLink]:
    merged: list[StudyChunkLink] = []
    for topic in topics:
        for link in study_links.get(topic, []):
            if link not in merged:
                merged.append(link)
    return merged[:5]


class DefaultInterviewPrepModel:
    """Template practice questions — never styled as employer-sourced."""

    def generate_for_category(
        self,
        *,
        bundle: GatherBundle,
        plan: CategoryPlanItem,
        study_links: dict[str, list[StudyChunkLink]],
    ) -> list[InterviewQuestionDraft]:
        generators = {
            "technical": self._technical,
            "system_design": self._system_design,
            "behavioral": self._behavioral,
            "project_deep_dive": self._project_deep_dive,
        }
        fn = generators.get(plan.category)
        if fn is None:
            return []
        return fn(bundle, plan, study_links)

    def _technical(
        self,
        bundle: GatherBundle,
        plan: CategoryPlanItem,
        study_links: dict[str, list[StudyChunkLink]],
    ) -> list[InterviewQuestionDraft]:
        rows: list[InterviewQuestionDraft] = []
        topics = plan.focus_topics or bundle.requirement_topics[:2] or ["this role"]
        for topic in topics[: plan.target_count]:
            source: QuestionSource = "fit_gap" if topic in bundle.fit_gaps else "job_requirement"
            rows.append(
                InterviewQuestionDraft(
                    category="technical",
                    prompt=(
                        f"Practice: explain how you have used {topic} in production, "
                        f"including tradeoffs relevant to {bundle.opportunity_title}."
                    ),
                    likely_reason=f"The opportunity highlights {topic}.",
                    source=source,
                    rubric_points=[
                        "Define the concept in plain language",
                        "Name constraints you operated under",
                        "Compare at least one alternative you rejected",
                        "Tie claims only to verified evidence",
                    ],
                    study_links=_links_for_topics([topic], study_links),
                ),
            )
        return rows

    def _system_design(
        self,
        bundle: GatherBundle,
        plan: CategoryPlanItem,
        study_links: dict[str, list[StudyChunkLink]],
    ) -> list[InterviewQuestionDraft]:
        rows: list[InterviewQuestionDraft] = []
        topics = plan.focus_topics or bundle.responsibility_topics[:2] or ["platform scaling"]
        for topic in topics[: plan.target_count]:
            rows.append(
                InterviewQuestionDraft(
                    category="system_design",
                    prompt=(
                        f"Practice: design a system to support “{topic}” for a team like "
                        f"{bundle.company_summary or bundle.opportunity_title}."
                    ),
                    likely_reason=f"Responsibilities mention {topic}.",
                    source="job_requirement",
                    rubric_points=[
                        "Clarify functional and non-functional requirements",
                        "Sketch components and data flows",
                        "Discuss failure modes and observability",
                        "State what you would validate in a real interview",
                    ],
                    study_links=_links_for_topics([topic], study_links),
                ),
            )
        return rows

    def _behavioral(
        self,
        bundle: GatherBundle,
        plan: CategoryPlanItem,
        study_links: dict[str, list[StudyChunkLink]],
    ) -> list[InterviewQuestionDraft]:
        rows: list[InterviewQuestionDraft] = []
        topics = plan.focus_topics or bundle.weak_spots[:2] or bundle.fit_gaps[:2] or ["feedback"]
        for topic in topics[: plan.target_count]:
            source: QuestionSource = "weak_spot" if topic in bundle.weak_spots else "fit_gap"
            rows.append(
                InterviewQuestionDraft(
                    category="behavioral",
                    prompt=(
                        f"Practice: describe a time you navigated “{topic}” with stakeholders. "
                        "Use only experiences backed by your verified evidence."
                    ),
                    likely_reason=f"Prior weak spot or gap area: {topic}.",
                    source=source,
                    rubric_points=[
                        "Situation and stakeholders",
                        "Your specific actions",
                        "Measurable outcome or lesson learned",
                        "No claims beyond verified material",
                    ],
                    study_links=_links_for_topics([topic], study_links),
                ),
            )
        return rows

    def _project_deep_dive(
        self,
        bundle: GatherBundle,
        plan: CategoryPlanItem,
        study_links: dict[str, list[StudyChunkLink]],
    ) -> list[InterviewQuestionDraft]:
        rows: list[InterviewQuestionDraft] = []
        evidence_ids = list(bundle.strength_evidence_ids)
        topics = plan.focus_topics or bundle.gap_row_topics[:2] or ["recent project"]
        for idx, topic in enumerate(topics[: plan.target_count]):
            eids = [evidence_ids[idx % len(evidence_ids)]] if evidence_ids else []
            star = None
            if eids:
                star = StarOutline(
                    evidence_ids=eids,
                    situation="Context from your verified evidence for this project.",
                    task="Goal you owned, as documented in verified material.",
                    action="Steps you took that evidence supports.",
                    result="Outcome metrics or impact stated in verified evidence only.",
                )
            rows.append(
                InterviewQuestionDraft(
                    category="project_deep_dive",
                    prompt=(
                        f"Practice: walk through a project involving “{topic}”. "
                        "Do not introduce tools or outcomes absent from verified evidence."
                    ),
                    likely_reason="Deep dive on experience the role cares about.",
                    source="evidence_depth" if eids else "fit_gap",
                    rubric_points=[
                        "Scope and your role",
                        "Key technical decisions",
                        "What you would do differently",
                    ],
                    evidence_ids=eids,
                    star_outline=star,
                    study_links=_links_for_topics([topic], study_links),
                ),
            )
        return rows


class ScriptedInterviewPrepModel:
    def __init__(
        self,
        *,
        by_category: dict[InterviewCategory, list[InterviewQuestionDraft]] | None = None,
    ) -> None:
        self._by_category = by_category or {}

    def generate_for_category(
        self,
        *,
        bundle: GatherBundle,
        plan: CategoryPlanItem,
        study_links: dict[str, list[StudyChunkLink]],
    ) -> list[InterviewQuestionDraft]:
        _ = bundle, study_links
        return list(self._by_category.get(plan.category, []))[: plan.target_count]
