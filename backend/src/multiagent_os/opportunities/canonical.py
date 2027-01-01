"""Canonical job URLs (strip tracking parameters)."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

_TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "mc_eid", "ref", "source")
_TRACKING_EXACT = frozenset({"lever-source", "gh_src"})


def canonicalize_apply_url(url: str | None) -> str | None:
    if not url or not url.strip():
        return None
    parsed = urlparse(url.strip())
    if not parsed.scheme or not parsed.netloc:
        return url.strip().lower()
    pairs = []
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        lowered = key.lower()
        if lowered in _TRACKING_EXACT:
            continue
        if any(lowered.startswith(prefix) for prefix in _TRACKING_PREFIXES):
            continue
        pairs.append((key, value))
    clean_query = urlencode(pairs)
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    netloc = parsed.netloc.lower()
    return urlunparse((parsed.scheme.lower(), netloc, path, "", clean_query, ""))
