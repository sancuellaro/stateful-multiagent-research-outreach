"""Dedupe and quality checks (deterministic, no LLM)."""

from __future__ import annotations

import re
import uuid

from multiagent_os.agents.interview_prep.schemas import (
    DEFAULT_DISCLAIMER,
    InterviewQuestion,
    InterviewQuestionDraft,
    StarOutline,
)


def _normalize(text: str) -> str:
    lowered = text.lower().strip()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", lowered))


def dedupe_questions(drafts: list[InterviewQuestionDraft]) -> list[InterviewQuestionDraft]:
    seen: set[str] = set()
    out: list[InterviewQuestionDraft] = []
    for row in drafts:
        key = _normalize(row.prompt)
        if not key or key in seen:
            continue
        if any(key in other or other in key for other in seen):
            continue
        seen.add(key)
        out.append(row)
    return out


def _assign_ids(rows: list[InterviewQuestionDraft]) -> list[InterviewQuestion]:
    numbered: list[InterviewQuestion] = []
    for idx, row in enumerate(rows, start=1):
        numbered.append(
            InterviewQuestion(
                question_id=f"q{idx}",
                **row.model_dump(),
            ),
        )
    return numbered


async def quality_check_questions(
    drafts: list[InterviewQuestionDraft],
    *,
    verified_evidence: set[uuid.UUID],
) -> list[InterviewQuestion]:
    cleaned: list[InterviewQuestionDraft] = []
    for row in dedupe_questions(drafts):
        evidence = [eid for eid in row.evidence_ids if eid in verified_evidence]
        star: StarOutline | None = row.star_outline
        if star is not None:
            star_ids = [eid for eid in star.evidence_ids if eid in verified_evidence]
            star = None if not star_ids else star.model_copy(update={"evidence_ids": star_ids})
        if row.category == "project_deep_dive" and not evidence and star is None:
            continue
        cleaned.append(
            row.model_copy(
                update={
                    "evidence_ids": evidence,
                    "star_outline": star,
                    "prompt": row.prompt.strip(),
                },
            ),
        )
    return _assign_ids(cleaned)


def final_disclaimer() -> str:
    return DEFAULT_DISCLAIMER
