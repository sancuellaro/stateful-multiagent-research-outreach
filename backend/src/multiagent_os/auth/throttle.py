"""In-memory login throttling (per normalized email)."""

from __future__ import annotations

import time
from collections import defaultdict

_MAX_ATTEMPTS = 10
_WINDOW_SECONDS = 900

_attempts: dict[str, list[float]] = defaultdict(list)


def _key(email: str) -> str:
    return email.strip().lower()


def record_failed_login(email: str) -> None:
    now = time.monotonic()
    key = _key(email)
    bucket = [t for t in _attempts[key] if now - t < _WINDOW_SECONDS]
    bucket.append(now)
    _attempts[key] = bucket


def is_login_throttled(email: str) -> bool:
    now = time.monotonic()
    key = _key(email)
    bucket = [t for t in _attempts.get(key, []) if now - t < _WINDOW_SECONDS]
    _attempts[key] = bucket
    return len(bucket) >= _MAX_ATTEMPTS


def reset_login_attempts(email: str) -> None:
    _attempts.pop(_key(email), None)


def clear_throttle_state() -> None:
    _attempts.clear()
