"""Unit tests for deterministic evidence extraction validation."""

from __future__ import annotations

from multiagent_os.knowledge.schemas import EvidenceCandidate
from multiagent_os.knowledge.validation import (
    quote_found_in_document,
    validate_candidate,
)


def test_quote_must_exist_verbatim_or_normalized() -> None:
    doc = "Line one\nSoftware Engineer at Acme Corp (2020-2023)\n"
    quote = "Software Engineer at Acme Corp (2020-2023)"
    assert quote_found_in_document(quote, doc)


def test_fabricated_quote_is_dropped() -> None:
    doc = "Only real content here"
    candidate = EvidenceCandidate(
        title="Fake",
        organization="Evil",
        source_quote="Software Engineer at Acme Corp (2020-2023)",
        page=1,
    )
    outcome = validate_candidate(candidate, doc)
    assert outcome.dropped
    assert outcome.accepted is None


def test_number_not_in_quote_is_flagged() -> None:
    doc = "Revenue grew 40% year over year"
    candidate = EvidenceCandidate(
        title="Growth",
        organization="Co",
        source_quote="Revenue grew 40% year over year",
        page=1,
        summary="Achieved 40% growth and 2M ARR",
    )
    outcome = validate_candidate(candidate, doc)
    assert not outcome.dropped
    assert outcome.accepted is not None
    assert "number_not_in_quote" in outcome.flags
