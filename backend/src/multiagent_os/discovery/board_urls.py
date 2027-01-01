"""Parse public Greenhouse, Lever, and Ashby board URLs into watchlist tokens."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)

_GREENHOUSE_HOSTS = frozenset(
    {
        "boards.greenhouse.io",
        "job-boards.greenhouse.io",
        "boards-api.greenhouse.io",
    },
)
_LEVER_HOSTS = frozenset({"jobs.lever.co", "jobs.eu.lever.co"})
_ASHBY_HOSTS = frozenset({"jobs.ashbyhq.com"})


@dataclass(frozen=True)
class BoardRef:
    provider: str
    board_token: str
    lever_region: str = "us"
    source_url: str = ""


def _token_ok(token: str) -> bool:
    return bool(_TOKEN_RE.fullmatch(token))


def parse_board_url(url: str) -> BoardRef | None:
    raw = url.strip().rstrip(").,];")
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return None
    host = parsed.hostname.lower()
    parts = [p for p in parsed.path.split("/") if p]
    if host in _GREENHOUSE_HOSTS:
        token = ""
        if host == "boards-api.greenhouse.io" and len(parts) >= 3 and parts[0] == "v1":
            token = parts[2] if parts[1] == "boards" else ""
        elif parts:
            token = parts[0]
        if _token_ok(token):
            return BoardRef("greenhouse", token, source_url=raw)
        return None
    if host in _LEVER_HOSTS and parts and _token_ok(parts[0]):
        region = "eu" if host == "jobs.eu.lever.co" else "us"
        return BoardRef("lever", parts[0], lever_region=region, source_url=raw)
    if host in _ASHBY_HOSTS and parts and _token_ok(parts[0]):
        return BoardRef("ashby", parts[0], source_url=raw)
    return None


def extract_board_refs(text: str) -> list[BoardRef]:
    found: list[BoardRef] = []
    seen: set[tuple[str, str]] = set()
    for match in _URL_RE.findall(text):
        ref = parse_board_url(match)
        if ref is None:
            continue
        key = (ref.provider, ref.board_token)
        if key in seen:
            continue
        seen.add(key)
        found.append(ref)
    return found
