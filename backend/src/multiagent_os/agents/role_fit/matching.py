"""Lexical evidence-support check (mirrors knowledge.role_adaptation)."""

from __future__ import annotations

import uuid

from multiagent_os.knowledge.role_adaptation_schemas import MatchStatus


def classify_match(
    query: str,
    *,
    verified_hits: list[uuid.UUID],
    top_snippet: str | None,
) -> tuple[MatchStatus, str]:
    if not verified_hits:
        return "gap", "No verified evidence supports this requirement."
    tokens = [t.lower() for t in query.split() if len(t) > 2]
    overlap = 0
    if top_snippet:
        hay = top_snippet.lower()
        overlap = sum(1 for token in tokens if token in hay)
    if overlap >= 2:
        return "met", "Verified evidence closely matches the requirement wording."
    if overlap >= 1:
        return "partial", "Verified evidence is related but not a full match."
    return "partial", "Verified evidence exists but lexical overlap is weak."


def snippet_supports_status(
    requirement: str,
    status: MatchStatus,
    *,
    snippet: str | None,
) -> bool:
    if status == "gap":
        return True
    if not snippet:
        return False
    tokens = [t.lower() for t in requirement.split() if len(t) > 2]
    if not tokens:
        return status == "partial"
    hay = snippet.lower()
    overlap = sum(1 for token in tokens if token in hay)
    if status == "met":
        return overlap >= 2
    return overlap >= 1
