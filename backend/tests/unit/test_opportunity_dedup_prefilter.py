"""Dedup and prefilter unit tests."""

from __future__ import annotations

import uuid

import pytest

from multiagent_os.db.models import Job
from multiagent_os.opportunities.canonical import canonicalize_apply_url
from multiagent_os.opportunities.constants import TEXT_SIMILARITY_THRESHOLD
from multiagent_os.opportunities.dedup import normalize_fingerprint, text_similarity
from multiagent_os.opportunities.prefilter import prefilter_job
from multiagent_os.opportunities.schemas import RankingPreferences


@pytest.mark.parametrize(
    ("raw", "expected_query_absent"),
    [
        (
            "https://jobs.example.com/role?utm_source=linkedin&utm_medium=ad&id=1",
            "utm_source",
        ),
        ("https://boards.example.com/apply?gh_src=foo&token=abc", "gh_src"),
    ],
)
def test_opportunity_dedup_canonical_url_strips_tracking(
    raw: str, expected_query_absent: str
) -> None:
    canonical = canonicalize_apply_url(raw)
    assert canonical is not None
    assert expected_query_absent not in canonical
    assert "token=abc" in canonical or "id=1" in canonical


@pytest.mark.parametrize(
    ("company", "title", "location", "expected_tail"),
    [
        (" Acme ", "Backend Engineer", "Remote", "acme|backend engineer|remote"),
        ("Acme", "Backend Engineer", None, "acme|backend engineer|"),
    ],
)
def test_opportunity_dedup_fingerprint(
    company: str, title: str, location: str | None, expected_tail: str
) -> None:
    assert normalize_fingerprint(company, title, location) == expected_tail


def test_opportunity_similarity_threshold_documented() -> None:
    a = "We build payment APIs for global merchants with strong uptime."
    b = "We build payment APIs for global merchants with strong uptime SLAs."
    assert text_similarity(a, b) >= TEXT_SIMILARITY_THRESHOLD


def _job(**overrides) -> Job:
    base = dict(
        id=uuid.uuid4(),
        workspace_id=uuid.uuid4(),
        title="Senior Backend Engineer",
        company_name="Acme",
        location="Remote - Americas",
        description_text="Python, Postgres, distributed systems.",
        is_remote=True,
        salary_min=None,
        closed_at=None,
        duplicate_of_job_id=None,
    )
    base.update(overrides)
    return Job(**base)


def test_opportunity_prefilter_role_keyword_reason() -> None:
    job = _job()
    prefs = RankingPreferences(role_keywords=["python"], excluded_terms=["intern"])
    first = prefilter_job(job, prefs)
    second = prefilter_job(job, prefs)
    assert first.score == second.score
    assert any(r.code == "role_keyword_match" for r in first.reasons)


def test_opportunity_prefilter_salary_floor_only_when_stated() -> None:
    prefs = RankingPreferences(salary_floor_usd=100_000)
    unstated = prefilter_job(_job(salary_min=None), prefs)
    assert not any(r.code == "salary_below_floor" for r in unstated.reasons)
    below = prefilter_job(_job(salary_min=80_000), prefs)
    assert any(r.code == "salary_below_floor" and not r.passed for r in below.reasons)


def test_opportunity_prefilter_keeps_filtered_with_reason() -> None:
    job = _job(description_text="We need a marketing intern for campaigns.")
    prefs = RankingPreferences(excluded_terms=["intern"])
    result = prefilter_job(job, prefs)
    assert any(not r.passed for r in result.reasons)
    assert result.score >= 0
