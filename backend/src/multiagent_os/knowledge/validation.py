"""Deterministic checks on LLM extraction candidates (no model trust)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from multiagent_os.knowledge.schemas import EvidenceCandidate

_WHITESPACE = re.compile(r"\s+")


def _normalize(text: str) -> str:
    return _WHITESPACE.sub(" ", text.strip())


def quote_found_in_document(quote: str, document_text: str) -> bool:
    if not quote.strip():
        return False
    if quote in document_text:
        return True
    normalized_quote = _normalize(quote)
    normalized_doc = _normalize(document_text)
    return normalized_quote in normalized_doc


_NUMBER_PATTERN = re.compile(
    r"\d+(?:\.\d+)?(?:%|k|K|m|M)?|\b\d{4}\b",
)


def numbers_in_fields(candidate: EvidenceCandidate) -> list[str]:
    parts: list[str] = []
    if candidate.start_date is not None:
        parts.append(str(candidate.start_date.year))
    if candidate.end_date is not None:
        parts.append(str(candidate.end_date.year))
    if candidate.summary:
        parts.extend(_NUMBER_PATTERN.findall(candidate.summary))
    seen: set[str] = set()
    ordered: list[str] = []
    for token in parts:
        if token not in seen:
            seen.add(token)
            ordered.append(token)
    return ordered


def numbers_present_in_quote(candidate: EvidenceCandidate) -> bool:
    quote = candidate.source_quote
    return all(token in quote for token in numbers_in_fields(candidate))


@dataclass(frozen=True)
class ValidationOutcome:
    accepted: EvidenceCandidate | None
    flags: tuple[str, ...]
    dropped: bool


def validate_candidate(
    candidate: EvidenceCandidate,
    document_text: str,
) -> ValidationOutcome:
    if not quote_found_in_document(candidate.source_quote, document_text):
        return ValidationOutcome(accepted=None, flags=("quote_not_found",), dropped=True)
    flags: list[str] = []
    if not numbers_present_in_quote(candidate):
        flags.append("number_not_in_quote")
    return ValidationOutcome(accepted=candidate, flags=tuple(flags), dropped=False)
