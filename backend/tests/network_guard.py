"""Block accidental outbound network access from tests."""

from __future__ import annotations

import socket
from collections.abc import Generator

import pytest

_ALLOWED_HOSTS = frozenset(
    {
        "127.0.0.1",
        "localhost",
        "::1",
        "0.0.0.0",
        "db",
        "postgres",
        "api",
        "testserver",
        "testserver.local",
    }
)


def _host_allowed(host: str) -> bool:
    normalized = host.strip().lower()
    if normalized in _ALLOWED_HOSTS:
        return True
    return normalized.endswith(".local")


@pytest.fixture(autouse=True)
def _block_outbound_network(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    original_connect = socket.socket.connect

    def guarded_connect(self: socket.socket, address: object) -> None:
        if isinstance(address, tuple) and len(address) >= 1:
            host = str(address[0])
            if not _host_allowed(host):
                msg = f"Outbound network to {host!r} is blocked in tests"
                raise RuntimeError(msg)
        original_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    yield
