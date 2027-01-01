"""Evidence invariants for role-fit matrix rows."""

from __future__ import annotations

import uuid

from multiagent_os.knowledge.role_adaptation import apply_evidence_invariants
from multiagent_os.knowledge.role_adaptation_schemas import RoleFitMatrixRow

_VERIFIED = uuid.uuid4()
_OTHER = uuid.uuid4()


def test_met_without_verified_downgrades_to_gap() -> None:
    rows = [
        RoleFitMatrixRow(
            requirement="Python",
            category="must_have",
            status="met",
            evidence_ids=[_OTHER],
            rationale="claimed",
        ),
    ]
    out = apply_evidence_invariants(rows, {_VERIFIED})
    assert out[0].status == "gap"
    assert out[0].evidence_ids == []


def test_partial_keeps_verified_ids_only() -> None:
    rows = [
        RoleFitMatrixRow(
            requirement="Python",
            category="must_have",
            status="partial",
            evidence_ids=[_VERIFIED, _OTHER],
            rationale="mixed",
        ),
    ]
    out = apply_evidence_invariants(rows, {_VERIFIED})
    assert out[0].status == "partial"
    assert out[0].evidence_ids == [_VERIFIED]
