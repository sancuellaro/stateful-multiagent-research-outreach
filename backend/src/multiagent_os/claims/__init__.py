"""Deterministic claim checks shared by the CV verifier and outreach."""

from multiagent_os.claims.deterministic import (
    corpus_for_evidence,
    layer1_verify_claim_text,
    layer1_verify_evidence_ids,
)

__all__ = [
    "corpus_for_evidence",
    "layer1_verify_claim_text",
    "layer1_verify_evidence_ids",
]
