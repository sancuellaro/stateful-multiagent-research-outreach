"""Parser unit tests against trimmed live API fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from multiagent_os.discovery.ashby import parse_ashby_payload
from multiagent_os.discovery.filters import apply_watchlist_filters
from multiagent_os.discovery.greenhouse import parse_greenhouse_payload
from multiagent_os.discovery.lever import parse_lever_payload

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "discovery"


@pytest.mark.parametrize(
    ("name", "parser", "board"),
    [
        ("greenhouse_stripe_sample.json", parse_greenhouse_payload, "stripe"),
        ("lever_leverdemo_sample.json", parse_lever_payload, None),
        ("ashby_notion_sample.json", parse_ashby_payload, None),
    ],
)
def test_discovery_parser_fixtures(name: str, parser, board: str | None) -> None:
    data = json.loads((_FIXTURES / name).read_text(encoding="utf-8"))
    jobs = parser(data, board_token=board) if board else parser(data)
    assert len(jobs) >= 1
    job = jobs[0]
    assert job.title
    assert job.external_id
    assert job.apply_url
    assert job.salary_min is None or isinstance(job.salary_min, float)


def test_discovery_keyword_filter() -> None:
    data = json.loads((_FIXTURES / "greenhouse_stripe_sample.json").read_text(encoding="utf-8"))
    jobs = parse_greenhouse_payload(data, board_token="stripe")
    subset = apply_watchlist_filters(
        jobs, keywords=["zzzznotfound"], remote_only=False, region_filter=None
    )
    assert subset == []
