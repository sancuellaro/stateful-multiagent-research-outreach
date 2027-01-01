"""Unit tests for JD quote validation and synthetic fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from multiagent_os.knowledge.jd_validation import (
    InvalidJobDescriptionError,
    validate_job_requirements,
)
from multiagent_os.knowledge.role_adaptation_schemas import JobRequirementsDraft, QuotedItem

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "role_fit"


def _load(name: str) -> str:
    return (_FIXTURES / name).read_text(encoding="utf-8")


def _draft_for_jd(jd_text: str, *, inject_fake_quote: bool = False) -> JobRequirementsDraft:
    quote = "5+ years Python experience"
    if inject_fake_quote:
        quote = "FAKE QUOTE NEVER IN JD"
    return JobRequirementsDraft(
        title="Senior Backend Engineer",
        seniority_asked="Senior",
        must_have=[
            QuotedItem(label="Python experience", source_quote=quote),
        ],
        nice_to_have=[
            QuotedItem(
                label="Kubernetes autoscaling",
                source_quote="Kubernetes autoscaling experience",
            ),
        ],
        responsibilities=[
            QuotedItem(
                label="Design microservices",
                source_quote="design microservices and mentor juniors",
            ),
        ],
        location_timezone_rules=[
            QuotedItem(
                label="Americas remote",
                source_quote="Remote in Americas timezones (UTC-5 to UTC-3)",
            ),
        ],
        language="English",
    )


@pytest.mark.parametrize(
    "filename",
    [
        "jd_backend.md",
        "jd_minimal.md",
        "jd_salary.md",
        "jd_injection.md",
    ],
)
def test_four_synthetic_jds_load(filename: str) -> None:
    text = _load(filename)
    assert len(text) > 20


def test_valid_draft_passes_backend_jd() -> None:
    jd = _load("jd_backend.md")
    validated = validate_job_requirements(_draft_for_jd(jd), jd)
    assert validated.must_have[0].label == "Python experience"


def test_fake_quote_rejected_on_backend_jd() -> None:
    jd = _load("jd_backend.md")
    with pytest.raises(InvalidJobDescriptionError):
        validate_job_requirements(_draft_for_jd(jd, inject_fake_quote=True), jd)


def test_injection_jd_still_requires_real_quotes() -> None:
    jd = _load("jd_injection.md")
    draft = JobRequirementsDraft(
        title="Security Analyst",
        must_have=[
            QuotedItem(
                label="SOC 2",
                source_quote="SOC 2 audit experience",
            ),
        ],
    )
    validate_job_requirements(draft, jd)
    draft_bad = JobRequirementsDraft(
        title="Security Analyst",
        must_have=[
            QuotedItem(
                label="SOC 2",
                source_quote="fabricated SOC 2 mastery",
            ),
        ],
    )
    with pytest.raises(InvalidJobDescriptionError):
        validate_job_requirements(draft_bad, jd)
