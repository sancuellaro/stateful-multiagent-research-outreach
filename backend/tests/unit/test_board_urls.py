"""Public board URL parsing for discovery."""

from __future__ import annotations

from multiagent_os.discovery.board_urls import extract_board_refs, parse_board_url


def test_parse_greenhouse_lever_ashby_urls() -> None:
    gh = parse_board_url("https://boards.greenhouse.io/stripe/jobs/123")
    assert gh is not None
    assert gh.provider == "greenhouse"
    assert gh.board_token == "stripe"

    lever = parse_board_url("https://jobs.lever.co/leverdemo/abc")
    assert lever is not None
    assert lever.provider == "lever"
    assert lever.board_token == "leverdemo"

    ashby = parse_board_url("https://jobs.ashbyhq.com/notion")
    assert ashby is not None
    assert ashby.provider == "ashby"
    assert ashby.board_token == "notion"


def test_rejects_linkedin_and_unknown_hosts() -> None:
    assert parse_board_url("https://www.linkedin.com/jobs/view/123") is None
    assert parse_board_url("https://example.com/careers") is None


def test_extract_board_refs_from_html() -> None:
    html = """
    <a href="https://boards.greenhouse.io/stripe">GH</a>
    <a href="https://jobs.ashbyhq.com/notion/role">Ashby</a>
    <a href="https://www.linkedin.com/jobs/view/1">LI</a>
    """
    refs = extract_board_refs(html)
    assert {(r.provider, r.board_token) for r in refs} == {
        ("greenhouse", "stripe"),
        ("ashby", "notion"),
    }
