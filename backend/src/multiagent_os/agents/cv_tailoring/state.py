"""State for CV tailoring subgraph."""

from __future__ import annotations

from typing import Any, TypedDict


class CvTailoringState(TypedDict, total=False):
    job_requirements: dict[str, Any]
    base_document: dict[str, Any]
    evidence_catalog: dict[str, Any]
    char_budget: int
    require_hitl_interrupt: bool

    target_analysis: dict[str, Any]
    all_items: list[dict[str, Any]]
    selection_decisions: list[dict[str, Any]]
    included_item_ids: list[str]
    order_placements: list[dict[str, Any]]

    rephrase_queue: list[str]
    rephrase_index: int
    rephrased_claims: dict[str, str]
    verifier_feedback: str | None

    tailored_document: dict[str, Any]
    verifier_issues: list[str]
    verifier_passed: bool
    verifier_round: int
    verifier_repair_queue: list[str]
    verifier_remediate_attempted: bool
    verification_report: dict[str, Any]
    artifact_verified: bool

    tailoring_complete: bool
    export_unlocked: bool
    failure: dict[str, Any]
