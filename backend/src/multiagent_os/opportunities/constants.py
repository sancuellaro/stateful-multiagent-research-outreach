"""Opportunity ranking constants (documented thresholds)."""

from __future__ import annotations

# Near-duplicate descriptions: SequenceMatcher ratio >= this links to canonical job (not deleted).
TEXT_SIMILARITY_THRESHOLD: float = 0.92

SCORER_VERSION: str = "opportunity-rank/v1"
