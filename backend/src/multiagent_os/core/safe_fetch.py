"""SSRF-hardened HTTP(S) fetch for public web pages."""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Final
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import httpx

from multiagent_os.core.exceptions import SafeFetchDenied

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str], Awaitable[list[IPAddress]]]

USER_AGENT: Final = "MultiagentOS-SafeFetch/0.1 (+https://github.com/sancuellaro/stateful-multiagent-research-outreach)"
MAX_BODY_BYTES: Final = 2_000_000
MAX_REDIRECTS: Final = 3
CONNECT_TIMEOUT: Final = 10.0
READ_TIMEOUT: Final = 20.0
RATE_LIMIT_SECONDS: Final = 1.0

_ALLOWED_SCHEMES: Final = frozenset({"http", "https"})
_ALLOWED_PORTS: Final = frozenset({80, 443})
_ALLOWED_CONTENT_TYPES: Final = frozenset(
    {
        "text/html",
        "text/plain",
        "application/xhtml+xml",
    },
)

_host_last_fetch: dict[str, float] = {}
_rate_lock = asyncio.Lock()

_DECIMAL_HOST_RE = re.compile(r"^\d{1,10}$")


@dataclass(frozen=True, slots=True)
class ValidatedUrl:
    scheme: str
    host: str
    port: int
    path: str
    query: str
    display_url: str


@dataclass(frozen=True, slots=True)
class SafeFetchResult:
    final_url: str
    content_type: str
    body: bytes


def _normalize_host(raw_host: str) -> str:
    host = raw_host.strip().lower()
    if host.startswith("[") and host.endswith("]"):
        return host[1:-1]
    return host


def _host_to_ip(host: str) -> IPAddress | None:
    normalized = _normalize_host(host)
    if _DECIMAL_HOST_RE.match(normalized):
        value = int(normalized)
        if value < 0 or value > 0xFFFFFFFF:
            return None
        try:
            return ipaddress.IPv4Address(value)
        except ValueError:
            return None
    try:
        return ipaddress.ip_address(normalized)
    except ValueError:
        return None


def is_blocked_ip(ip: IPAddress) -> bool:
    if (
        isinstance(ip, ipaddress.IPv6Address)
        and ip.ipv4_mapped is not None
        and is_blocked_ip(
            ip.ipv4_mapped,
        )
    ):
        return True

    if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_multicast:
        return True
    if ip.is_reserved or ip.is_unspecified:
        return True

    if isinstance(ip, ipaddress.IPv4Address):
        if ip in ipaddress.ip_network("0.0.0.0/8"):
            return True
        if ip in ipaddress.ip_network("169.254.0.0/16"):
            return True
        if ip == ipaddress.IPv4Address("169.254.169.254"):
            return True

    if isinstance(ip, ipaddress.IPv6Address):
        if ip == ipaddress.IPv6Address("::1"):
            return True
        if ip in ipaddress.ip_network("fc00::/7"):
            return True
        if ip in ipaddress.ip_network("fe80::/10"):
            return True

    return False


def _netloc_from_host_port(host: str, port: int) -> str:
    if port == 443 or port == 80:
        return host
    return f"{host}:{port}"


def _display_url(
    scheme: str,
    host: str,
    port: int,
    path: str,
    query: str = "",
) -> str:
    netloc = _netloc_from_host_port(host, port)
    return urlunparse((scheme, netloc, path, "", query, ""))


def validate_public_url(url: str) -> ValidatedUrl:
    parsed = urlparse(url.strip())
    if parsed.scheme not in _ALLOWED_SCHEMES:
        raise SafeFetchDenied("Only http and https URLs are allowed")
    if parsed.username or parsed.password:
        raise SafeFetchDenied("Credentials in URLs are not allowed")
    if not parsed.hostname:
        raise SafeFetchDenied("URL must include a hostname")

    host = parsed.hostname
    if host.lower() in {"localhost", "localhost.localdomain"}:
        raise SafeFetchDenied("Target hostname is not allowed")
    literal = _host_to_ip(host)
    if literal is not None and is_blocked_ip(literal):
        raise SafeFetchDenied("Target IP address is not allowed")

    port = parsed.port
    if port is None:
        port = 443 if parsed.scheme == "https" else 80
    if port not in _ALLOWED_PORTS:
        raise SafeFetchDenied("Only ports 80 and 443 are allowed")

    path = parsed.path or "/"
    query = parsed.query or ""
    display = _display_url(parsed.scheme, host, port, path, query)
    return ValidatedUrl(
        scheme=parsed.scheme,
        host=host,
        port=port,
        path=path,
        query=query,
        display_url=display,
    )


async def _default_resolver(host: str) -> list[IPAddress]:
    literal = _host_to_ip(host)
    if literal is not None:
        return [literal]

    loop = asyncio.get_running_loop()

    def _resolve() -> list[IPAddress]:
        try:
            infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
        except socket.gaierror as exc:
            raise SafeFetchDenied("DNS resolution failed") from exc
        addresses: list[IPAddress] = []
        for info in infos:
            sockaddr = info[4]
            if not sockaddr:
                continue
            ip = ipaddress.ip_address(sockaddr[0])
            addresses.append(ip)
        if not addresses:
            raise SafeFetchDenied("DNS resolution returned no addresses")
        return addresses

    return await loop.run_in_executor(None, _resolve)


def _choose_ip(addresses: list[IPAddress]) -> IPAddress:
    for ip in addresses:
        if not is_blocked_ip(ip):
            return ip
    raise SafeFetchDenied("All resolved addresses are blocked")


def _ip_netloc(ip: IPAddress, port: int) -> str:
    if isinstance(ip, ipaddress.IPv6Address):
        bracketed = f"[{ip.compressed}]"
        if port != 80 and port != 443:
            return f"{bracketed}:{port}"
        return bracketed
    if port != 80 and port != 443:
        return f"{ip}:{port}"
    return str(ip)


def _request_url(validated: ValidatedUrl, ip: IPAddress) -> str:
    netloc = _ip_netloc(ip, validated.port)
    path = validated.path
    query = validated.query
    return urlunparse((validated.scheme, netloc, path, "", query, ""))


def _content_type_ok(header_value: str | None) -> str:
    if not header_value:
        raise SafeFetchDenied("Missing Content-Type header")
    mime = header_value.split(";", 1)[0].strip().lower()
    if mime not in _ALLOWED_CONTENT_TYPES:
        raise SafeFetchDenied("Content-Type not allowed")
    return mime


async def _rate_limit_host(host: str) -> None:
    async with _rate_lock:
        now = time.monotonic()
        last = _host_last_fetch.get(host)
        if last is not None and now - last < RATE_LIMIT_SECONDS:
            raise SafeFetchDenied("Per-host rate limit exceeded")
        _host_last_fetch[host] = now


async def _read_body_bounded(response: httpx.Response) -> bytes:
    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        total += len(chunk)
        if total > MAX_BODY_BYTES:
            raise SafeFetchDenied("Response body exceeds size limit")
        chunks.append(chunk)
    return b"".join(chunks)


async def _fetch_bytes(
    validated: ValidatedUrl,
    *,
    resolver: Resolver,
    client: httpx.AsyncClient,
    check_robots: bool,
) -> tuple[str, str, bytes]:
    await _rate_limit_host(validated.host)
    if check_robots:
        await _assert_robots_allowed(validated, resolver=resolver, client=client)

    addresses = await resolver(validated.host)
    ip = _choose_ip(addresses)
    headers = {
        "Host": validated.host,
        "User-Agent": USER_AGENT,
        "Accept": "text/html,text/plain,application/xhtml+xml",
    }
    extensions: dict[str, str] = {}
    if validated.scheme == "https":
        extensions["sni_hostname"] = validated.host

    request_url = _request_url(validated, ip)
    response = await client.get(
        request_url,
        headers=headers,
        extensions=extensions,
        follow_redirects=False,
    )

    redirects = 0
    current_validated = validated
    while response.is_redirect:
        if redirects >= MAX_REDIRECTS:
            raise SafeFetchDenied("Too many redirects")
        location = response.headers.get("location")
        if not location:
            raise SafeFetchDenied("Redirect without Location header")
        next_url = urljoin(current_validated.display_url, location)
        current_validated = validate_public_url(next_url)
        await _rate_limit_host(current_validated.host)
        if check_robots:
            await _assert_robots_allowed(current_validated, resolver=resolver, client=client)
        addresses = await resolver(current_validated.host)
        ip = _choose_ip(addresses)
        headers["Host"] = current_validated.host
        if current_validated.scheme == "https":
            extensions["sni_hostname"] = current_validated.host
        else:
            extensions.pop("sni_hostname", None)
        request_url = _request_url(current_validated, ip)
        response = await client.get(
            request_url,
            headers=headers,
            extensions=extensions,
            follow_redirects=False,
        )
        redirects += 1

    if response.status_code >= 400:
        raise SafeFetchDenied(f"HTTP status {response.status_code}")

    mime = _content_type_ok(response.headers.get("content-type"))
    body = await _read_body_bounded(response)
    return current_validated.display_url, mime, body


async def _assert_robots_allowed(
    validated: ValidatedUrl,
    *,
    resolver: Resolver,
    client: httpx.AsyncClient,
) -> None:
    robots_path = "/robots.txt"
    robots_validated = ValidatedUrl(
        scheme=validated.scheme,
        host=validated.host,
        port=validated.port,
        path=robots_path,
        query="",
        display_url=_display_url(
            validated.scheme,
            validated.host,
            validated.port,
            robots_path,
        ),
    )
    try:
        _, _, robots_body = await _fetch_bytes(
            robots_validated,
            resolver=resolver,
            client=client,
            check_robots=False,
        )
    except SafeFetchDenied:
        return
    parser = RobotFileParser()
    parser.parse(robots_body.decode("utf-8", errors="replace").splitlines())
    if not parser.can_fetch(USER_AGENT, validated.display_url):
        raise SafeFetchDenied("Blocked by robots.txt")


def reset_safe_fetch_limits_for_tests() -> None:
    """Clear in-process per-host rate limiter (tests only)."""
    _host_last_fetch.clear()


async def safe_fetch_public_page(
    url: str,
    *,
    resolver: Resolver | None = None,
) -> SafeFetchResult:
    """Fetch a public page with SSRF controls."""
    validated = validate_public_url(url)
    resolve = resolver or _default_resolver
    timeout = httpx.Timeout(CONNECT_TIMEOUT, read=READ_TIMEOUT)
    async with httpx.AsyncClient(
        timeout=timeout,
        cookies=False,  # type: ignore[arg-type]  # httpx: disable cookie jar
        follow_redirects=False,
        trust_env=False,
    ) as client:
        final_url, mime, body = await _fetch_bytes(
            validated,
            resolver=resolve,
            client=client,
            check_robots=True,
        )
    return SafeFetchResult(final_url=final_url, content_type=mime, body=body)
