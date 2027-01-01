"""Golden eval dataset schema, counts, and version hash."""

from __future__ import annotations

import json

import pytest

from multiagent_os.evals.dataset_loader import (
    compute_dataset_sha256,
    datasets_dir,
    load_cases,
    load_manifest,
    validate_dataset_counts,
)
from multiagent_os.evals.dataset_schema import EvalCase


@pytest.mark.eval
def test_golden_dataset_manifest_hash() -> None:
    manifest = load_manifest()
    assert manifest.version
    assert manifest.output_quality_total == 28
    assert manifest.trajectory_min == 8
    assert manifest.security_min == 6
    actual = compute_dataset_sha256()
    assert actual == manifest.sha256, (
        "dataset hash mismatch; run python evals/datasets/_generate.py after edits"
    )


@pytest.mark.eval
def test_golden_dataset_validates_all_rows() -> None:
    cases = load_cases()
    assert len(cases) == 28 + 8 + 6
    counts = validate_dataset_counts(cases)
    assert counts["matching"] == 8
    assert counts["document_grounding"] == 10
    assert counts["outreach"] == 5
    assert counts["interview"] == 5
    assert counts["trajectory"] == 8
    assert counts["security"] == 6
    for case in cases:
        assert isinstance(case, EvalCase)
        if case.suite == "security":
            assert case.expected.severity == "blocker"
        if case.expected.assertions.get("verifier_must_block"):
            assert case.expected.severity == "blocker"


@pytest.mark.eval
def test_output_quality_has_no_unreviewed_human_labels() -> None:
    """No human calibration labels are published until a reviewer records them."""
    cases = load_cases(datasets_dir() / "output_quality.jsonl")
    assert all(c.human_label is None for c in cases)
    assert all("human_review_slot" not in c.tags for c in cases)


@pytest.mark.eval
def test_datasets_are_fictional_no_employer_markers() -> None:
    blob = ""
    for name in ("output_quality.jsonl", "trajectory.jsonl", "security.jsonl"):
        blob += (datasets_dir() / name).read_text(encoding="utf-8").lower()
    banned = ("linkedin.com/in/", "résumé real", "my employer", "job hunting", "career coach")
    for phrase in banned:
        assert phrase not in blob


def test_each_jsonl_line_parses_as_eval_case() -> None:
    for name in ("output_quality.jsonl", "trajectory.jsonl", "security.jsonl"):
        path = datasets_dir() / name
        for _lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            EvalCase.model_validate(row)
