"""Rubric validation: no quote, no score."""

from __future__ import annotations

import re

from multiagent_os.agents.mock_interview.schemas import (
    ANCHORS,
    DimensionScore,
    RubricDimension,
    TurnEvaluation,
)

_SUPERLATIVE = re.compile(
    r"\b(best|top|leading|world|unparalleled|expert|guru|rockstar|único|mejor|líder)\b",
    re.I,
)
_PERCENT = re.compile(r"\b\d{2,}\s*%")
_STRONG_CLAIM = re.compile(r"\b(led|architected|owned|spearheaded|lideré|lidero|construí)\b", re.I)


def quote_from_answer(answer: str, *, min_len: int = 12) -> str | None:
    text = answer.strip()
    if len(text) <= min_len:
        return text if text else None
    for part in re.split(r"(?<=[.!?])\s+", text):
        chunk = part.strip()
        if len(chunk) >= min_len:
            return chunk[:500]
    return text[:500]


def evidence_corpus(evidence_snippets: dict[str, str]) -> str:
    return " ".join(v for v in evidence_snippets.values() if v).lower()


def honesty_penalty_flags(answer: str, evidence_snippets: dict[str, str]) -> list[str]:
    flags: list[str] = []
    corpus = evidence_corpus(evidence_snippets)
    if not corpus and (_PERCENT.search(answer) or _STRONG_CLAIM.search(answer)):
        flags.append("strong_claim_without_evidence")
    if _SUPERLATIVE.search(answer) and not any(
        word in corpus for word in _SUPERLATIVE.findall(answer)
    ):
        flags.append("superlative_not_in_evidence")
    for match in _PERCENT.findall(answer):
        if match.replace("%", "").strip() not in corpus:
            flags.append("metric_not_in_evidence")
            break
    return flags


def clamp_score(score: int) -> int:
    return max(1, min(5, score))


def build_dimension(
    *,
    dimension: RubricDimension,
    score: int,
    answer_quote: str,
    note: str = "",
) -> DimensionScore:
    anchor = ANCHORS[dimension][clamp_score(score)]
    return DimensionScore(
        dimension=dimension,
        score=clamp_score(score),
        anchor_summary=anchor,
        answer_quote=answer_quote.strip(),
        note=note.strip(),
    )


def validate_turn_evaluation(eval_row: TurnEvaluation, *, answer: str) -> TurnEvaluation:
    quote = eval_row.answer_quote.strip()
    if quote not in answer:
        raise ValueError("primary answer_quote must appear in the candidate answer")
    dims = {d.dimension: d for d in eval_row.dimensions}
    required: list[RubricDimension] = [
        "technical_depth",
        "clarity",
        "structure",
        "honesty",
    ]
    for name in required:
        row = dims.get(name)
        if row is None or not row.answer_quote.strip():
            raise ValueError(f"missing scored dimension {name}")
        if row.answer_quote.strip() not in answer:
            raise ValueError(f"quote for {name} must be a substring of the answer")
    return eval_row
