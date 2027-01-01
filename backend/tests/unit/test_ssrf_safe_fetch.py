"""SSRF controls for safe_fetch (no live outbound network)."""

from __future__ import annotations

import ipaddress
from unittest.mock import AsyncMock

import httpx
import pytest

from multiagent_os.core.exceptions import SafeFetchDenied
from multiagent_os.core.safe_fetch import (
    _fetch_bytes,
    is_blocked_ip,
    reset_safe_fetch_limits_for_tests,
    validate_public_url,
)


@pytest.fixture(autouse=True)
def _clear_rate_limits() -> None:
    reset_safe_fetch_limits_for_tests()


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://localhost/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://10.0.0.1/",
        "http://192.168.0.1/",
        "http://0.0.0.0/",
        "http://[fc00::1]/",
        "http://2130706433/",  # decimal 127.0.0.1
        "https://user:pass@example.com/",
        "ftp://example.com/",
        "http://example.com:8080/",
    ],
)
def test_ssrf_validate_public_url_blocks(url: str) -> None:
    with pytest.raises(SafeFetchDenied):
        validate_public_url(url)


def test_ssrf_blocked_ip_helpers() -> None:
    assert is_blocked_ip(ipaddress.ip_address("127.0.0.1"))
    assert is_blocked_ip(ipaddress.ip_address("::ffff:127.0.0.1"))


@pytest.mark.asyncio
async def test_ssrf_resolver_private_addresses_only() -> None:
    validated = validate_public_url("http://example.com/")
    client = AsyncMock(spec=httpx.AsyncClient)

    async def _resolver(_host: str) -> list[ipaddress.IPv4Address]:
        return [ipaddress.ip_address("127.0.0.1")]

    with pytest.raises(SafeFetchDenied, match="blocked"):
        await _fetch_bytes(
            validated,
            resolver=_resolver,
            client=client,
            check_robots=False,
        )
    client.get.assert_not_called()


@pytest.mark.asyncio
async def test_ssrf_redirect_to_private_blocked() -> None:
    validated = validate_public_url("http://example.com/page")
    request = httpx.Request("GET", "http://93.184.216.34/page")
    redirect = httpx.Response(
        302,
        headers={"location": "http://127.0.0.1/secret"},
        request=request,
    )
    client = AsyncMock(spec=httpx.AsyncClient)
    client.get = AsyncMock(return_value=redirect)

    async def _resolver(_host: str) -> list[ipaddress.IPv4Address]:
        return [ipaddress.ip_address("93.184.216.34")]

    with pytest.raises(SafeFetchDenied):
        await _fetch_bytes(
            validated,
            resolver=_resolver,
            client=client,
            check_robots=False,
        )
    assert client.get.await_count == 1


@pytest.mark.asyncio
async def test_ssrf_connects_to_resolved_ip_not_hostname() -> None:
    validated = validate_public_url("http://example.com/hello")
    body = b"hello world"
    ok = httpx.Response(
        200,
        headers={"content-type": "text/plain"},
        content=body,
        request=httpx.Request("GET", "http://93.184.216.34/hello"),
    )
    client = AsyncMock(spec=httpx.AsyncClient)
    client.get = AsyncMock(return_value=ok)

    async def _resolver(_host: str) -> list[ipaddress.IPv4Address]:
        return [ipaddress.ip_address("93.184.216.34")]

    final_url, mime, payload = await _fetch_bytes(
        validated,
        resolver=_resolver,
        client=client,
        check_robots=False,
    )
    assert final_url.endswith("/hello")
    assert mime == "text/plain"
    assert payload == body
    call_args = client.get.await_args
    assert call_args is not None
    assert "93.184.216.34" in str(call_args.args[0])
    assert call_args.kwargs["headers"]["Host"] == "example.com"
    assert call_args.kwargs["extensions"].get("sni_hostname") is None
