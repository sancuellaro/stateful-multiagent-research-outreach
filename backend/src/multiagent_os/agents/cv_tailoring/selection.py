"""Explainable evidence/claim selection and ordering."""

from __future__ import annotations

import re
from collections.abc import Iterable

from multiagent_os.agents.cv_tailoring.budget import (
    _HEADER_RESERVE_CHARS,
    DEFAULT_ONE_PAGE_CHAR_BUDGET,
)
from multiagent_os.agents.cv_tailoring.items import TailoringItem
from multiagent_os.agents.cv_tailoring.schemas import (
    OrderPlacement,
    SelectionDecision,
    TargetAnalysis,
)

_WORD = re.compile(r"[a-z0-9+#.]{2,}")


def _relevance(item: TailoringItem, analysis: TargetAnalysis) -> float:
    if not analysis.jd_keywords:
        return 0.1
    text_tokens = set(_WORD.findall(item.text.lower()))
    hits = sum(1 for kw in analysis.jd_keywords if kw in text_tokens)
    label_hits = sum(
        1 for label in analysis.must_have_labels if any(tok in label.lower() for tok in text_tokens)
    )
    return hits * 2.0 + label_hits * 3.0 + (0.5 if item.kind == "experience_bullet" else 0.0)


def select_items(
    items: Iterable[TailoringItem],
    analysis: TargetAnalysis,
    *,
    char_budget: int = DEFAULT_ONE_PAGE_CHAR_BUDGET,
) -> tuple[list[SelectionDecision], set[str]]:
    ranked = sorted(
        items,
        key=lambda it: (-_relevance(it, analysis), it.section_priority, it.item_id),
    )
    budget = max(400, char_budget - _HEADER_RESERVE_CHARS)
    included: set[str] = set()
    spent = 0
    decisions: list[SelectionDecision] = []

    for item in ranked:
        relevance = _relevance(item, analysis)
        if spent + item.char_cost <= budget:
            included.add(item.item_id)
            spent += item.char_cost
            decisions.append(
                SelectionDecision(
                    item_id=item.item_id,
                    included=True,
                    reason=f"relevance={relevance:.1f}, fits budget",
                ),
            )
        else:
            reason = "length_budget" if relevance > 0.0 else "low_relevance"
            decisions.append(
                SelectionDecision(
                    item_id=item.item_id,
                    included=False,
                    reason=reason,
                ),
            )
    return decisions, included


def order_items(
    items: list[TailoringItem],
    included_ids: set[str],
    analysis: TargetAnalysis,
) -> list[OrderPlacement]:
    chosen = [it for it in items if it.item_id in included_ids]
    chosen.sort(
        key=lambda it: (
            it.section_priority,
            -_relevance(it, analysis),
            it.item_id,
        ),
    )
    placements: list[OrderPlacement] = []
    for position, item in enumerate(chosen):
        placements.append(
            OrderPlacement(
                item_id=item.item_id,
                position=position,
                reason=f"section={item.kind}, relevance={_relevance(item, analysis):.1f}",
            ),
        )
    return placements
