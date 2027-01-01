"""Opportunity matching aggregation."""

from __future__ import annotations

from multiagent_os.opportunities.insights import aggregate_gaps, aggregate_skill_coverage


def test_aggregate_skill_coverage_averages_status() -> None:
    matrices = [
        [
            {"requirement": "Python", "status": "met", "category": "required_skill"},
            {"requirement": "K8s", "status": "gap", "category": "required_skill"},
        ],
        [
            {"requirement": "Python", "status": "partial", "category": "required_skill"},
        ],
    ]
    skills, n = aggregate_skill_coverage(matrices)
    assert n == 2
    python = next(s for s in skills if s["requirement"] == "Python")
    assert python["opportunity_count"] == 2
    assert python["coverage_percent"] == 75.0


def test_aggregate_gaps_ranks_by_frequency_and_weight() -> None:
    matrices = [
        [{"requirement": "Rust", "status": "gap", "category": "required_skill"}],
        [{"requirement": "Rust", "status": "gap", "category": "required_skill"}],
        [{"requirement": "YAML", "status": "partial", "category": "nice_to_have"}],
    ]
    gaps = aggregate_gaps(matrices)
    assert gaps[0]["requirement"] == "Rust"
    assert gaps[0]["gap_count"] == 2
