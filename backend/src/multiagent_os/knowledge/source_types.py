"""Knowledge document source_type values and grounding policy."""

from __future__ import annotations

STUDY_BRIEF_SOURCE_TYPE = "study_brief"
WEAK_SPOT_SOURCE_TYPE = "weak_spot"
EXTERNAL_SOURCE_TYPE = "external"

# Generated artifacts must not feed hybrid retrieval or evidence grounding.
EXCLUDED_FROM_GROUNDING_RETRIEVAL: frozenset[str] = frozenset(
    {STUDY_BRIEF_SOURCE_TYPE, WEAK_SPOT_SOURCE_TYPE},
)


def is_grounding_eligible(source_type: str) -> bool:
    return source_type not in EXCLUDED_FROM_GROUNDING_RETRIEVAL
