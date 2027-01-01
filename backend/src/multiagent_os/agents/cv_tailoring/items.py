"""Flatten a base CV into selectable tailoring items."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

from multiagent_os.cv.schema import Claim, CVDocument

ItemKind = Literal["headline", "summary", "skill", "experience_bullet"]


@dataclass(frozen=True)
class TailoringItem:
    item_id: str
    kind: ItemKind
    claim_id: str
    text: str
    evidence_ids: tuple[uuid.UUID, ...]
    char_cost: int
    section_priority: int


def _claim_items(
    claim: Claim | None,
    *,
    kind: ItemKind,
    section_priority: int,
    prefix: str,
) -> list[TailoringItem]:
    if claim is None:
        return []
    return [
        TailoringItem(
            item_id=f"{prefix}:{claim.id}",
            kind=kind,
            claim_id=claim.id,
            text=claim.text,
            evidence_ids=tuple(claim.evidence_ids),
            char_cost=len(claim.text),
            section_priority=section_priority,
        ),
    ]


def flatten_cv_document(doc: CVDocument) -> list[TailoringItem]:
    items: list[TailoringItem] = []
    items.extend(
        _claim_items(doc.headline, kind="headline", section_priority=0, prefix="headline"),
    )
    for claim in doc.summary_sentences:
        items.extend(
            _claim_items(claim, kind="summary", section_priority=1, prefix="summary"),
        )
    for group in doc.skills_groups:
        for claim in group.items:
            items.extend(
                _claim_items(claim, kind="skill", section_priority=2, prefix="skill"),
            )
    for exp in doc.experience:
        for claim in exp.bullets:
            items.extend(
                _claim_items(
                    claim,
                    kind="experience_bullet",
                    section_priority=3,
                    prefix="exp",
                ),
            )
    return items
