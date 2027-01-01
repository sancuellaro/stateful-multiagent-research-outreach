"""Build closing mock-interview report (deterministic)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from multiagent_os.agents.mock_interview.schemas import (
    InterviewLanguage,
    MockInterviewReport,
    TurnEvaluation,
)


def build_final_report(
    *,
    language: InterviewLanguage,
    opportunity_title: str,
    evaluations: list[TurnEvaluation],
    weak_spots: list[str],
    saved_doc_ids: list[str],
    study_offers: list[Any],
    question_count: int,
) -> MockInterviewReport:
    dim_totals: dict[str, list[int]] = defaultdict(list)
    strengths: list[str] = []
    for ev in evaluations:
        for dim in ev.dimensions:
            dim_totals[dim.dimension].append(dim.score)
            if dim.score >= 4 and dim.note == "":
                strengths.append(f"Strong {dim.dimension.replace('_', ' ')} on {ev.question_id}")
    averages = {k: round(sum(v) / len(v), 2) for k, v in dim_totals.items() if v}
    if not strengths:
        strengths = ["Completed all turns with usable quotes for scoring."]
    priorities_sorted = sorted(averages.items(), key=lambda item: item[1])
    priorities = [
        f"Improve {name.replace('_', ' ')} (avg {score})" for name, score in priorities_sorted[:3]
    ]
    while len(priorities) < 3:
        priorities.append("Repeat mock interview on weakest rubric dimension.")
    return MockInterviewReport(
        language=language,
        strengths=strengths[:5],
        priorities=priorities[:3],
        weak_spots=weak_spots[:12],
        saved_weak_spot_doc_ids=saved_doc_ids,
        study_brief_offers=study_offers,
        turn_count=question_count,
        average_scores=averages,
    )


def weak_spots_from_evaluations(evaluations: list[TurnEvaluation]) -> list[str]:
    spots: list[str] = []
    for ev in evaluations:
        honesty = next((d for d in ev.dimensions if d.dimension == "honesty"), None)
        if honesty is None:
            continue
        if honesty.score <= 2 or honesty.note:
            label = f"{ev.question_id}: honesty ({honesty.note or 'low score'})"
            spots.append(label)
        low = [d for d in ev.dimensions if d.score <= 2 and d.dimension != "honesty"]
        for dim in low:
            spots.append(f"{ev.question_id}: {dim.dimension}")
    deduped = list(dict.fromkeys(spots))
    return deduped or ["General rubric gaps — revisit verified evidence before claiming outcomes."]
