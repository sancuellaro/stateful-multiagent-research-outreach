"""Technology/skill alias dictionary for deterministic claim checks."""

from __future__ import annotations

import re

# canonical token -> lowercase aliases that may appear in claims or evidence
TECH_SKILL_ALIASES: dict[str, frozenset[str]] = {
    "python": frozenset({"python", "py"}),
    "postgresql": frozenset({"postgresql", "postgres", "psql"}),
    "kubernetes": frozenset({"kubernetes", "k8s"}),
    "tensorflow": frozenset({"tensorflow", "tf"}),
    "javascript": frozenset({"javascript", "js"}),
    "typescript": frozenset({"typescript", "ts"}),
    "golang": frozenset({"golang", "go"}),
    "rust": frozenset({"rust"}),
    "react": frozenset({"react", "reactjs"}),
    "aws": frozenset({"aws", "amazon web services"}),
    "docker": frozenset({"docker", "containers"}),
    "redis": frozenset({"redis"}),
    "kafka": frozenset({"kafka"}),
    "fastapi": frozenset({"fastapi"}),
    "django": frozenset({"django"}),
}


def canonicalize_skill_term(token: str) -> str | None:
    lowered = token.strip().lower()
    for canonical, aliases in TECH_SKILL_ALIASES.items():
        if lowered in aliases or lowered == canonical:
            return canonical
    return None


def find_skill_terms_in_text(text: str) -> list[str]:
    """Return canonical skill ids mentioned in text (longest-match via aliases)."""
    hay = text.lower()
    found: list[str] = []
    for canonical, aliases in sorted(
        TECH_SKILL_ALIASES.items(),
        key=lambda item: -max(len(a) for a in item[1]),
    ):
        for alias in sorted(aliases, key=len, reverse=True):
            if len(alias) < 2:
                continue
            if alias.isalnum():
                if re.search(rf"\b{re.escape(alias)}\b", hay):
                    if canonical not in found:
                        found.append(canonical)
                    break
            elif alias in hay:
                if canonical not in found:
                    found.append(canonical)
                break
    return found


__all__ = ["TECH_SKILL_ALIASES", "canonicalize_skill_term", "find_skill_terms_in_text"]
