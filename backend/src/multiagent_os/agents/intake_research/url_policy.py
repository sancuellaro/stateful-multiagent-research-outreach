"""URL allowlist for intake research (user + company domain only)."""

from __future__ import annotations

from urllib.parse import urlparse


def _hostname(url: str) -> str | None:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        return None
    host = parsed.hostname
    return host.lower() if host else None


def normalize_allowed_urls(
    user_urls: list[str], company_domains: list[str]
) -> tuple[list[str], list[str]]:
    clean_urls = [u.strip() for u in user_urls if u.strip()]
    domains = [d.strip().lower().lstrip(".") for d in company_domains if d.strip()]
    return clean_urls, domains


def is_url_allowed(
    url: str,
    *,
    user_urls: list[str],
    company_domains: list[str],
) -> bool:
    target_host = _hostname(url)
    if target_host is None:
        return False
    user_urls, domains = normalize_allowed_urls(user_urls, company_domains)
    for allowed in user_urls:
        if url.strip().rstrip("/") == allowed.rstrip("/"):
            return True
        host = _hostname(allowed)
        if host and host == target_host:
            return True
    return any(target_host == domain or target_host.endswith(f".{domain}") for domain in domains)


def extract_domain_candidates(company_name: str, extra_domains: list[str]) -> list[str]:
    tokens = [t.lower() for t in company_name.replace(",", " ").split() if len(t) > 2]
    guessed = [f"{tokens[0]}.com"] if tokens else []
    return list(dict.fromkeys([*extra_domains, *guessed]))
