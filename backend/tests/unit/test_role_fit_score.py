"""Unit tests for deterministic role-fit scoring."""

from __future__ import annotations

import uuid

from multiagent_os.knowledge.role_adaptation import compute_role_fit_score
from multiagent_os.knowledge.role_adaptation_schemas import RoleFitMatrixRow


def test_score_weights_must_have_heavily() -> None:
    matrix = [
        RoleFitMatrixRow(
            requirement="Python",
            category="must_have",
            status="met",
            evidence_ids=[uuid.uuid4()],
            rationale="ok",
        ),
        RoleFitMatrixRow(
            requirement="K8s",
            category="nice_to_have",
            status="gap",
            evidence_ids=[],
            rationale="ok",
        ),
        RoleFitMatrixRow(
            requirement="Design APIs",
            category="responsibility",
            status="met",
            evidence_ids=[uuid.uuid4()],
            rationale="ok",
        ),
    ]
    score = compute_role_fit_score(matrix)
    assert 70.0 < score < 90.0


def test_score_all_gaps_is_zero() -> None:
    matrix = [
        RoleFitMatrixRow(
            requirement="Rust",
            category="must_have",
            status="gap",
            evidence_ids=[],
            rationale="ok",
        ),
    ]
    assert compute_role_fit_score(matrix) == 0.0


def test_score_empty_matrix() -> None:
    assert compute_role_fit_score([]) == 0.0
