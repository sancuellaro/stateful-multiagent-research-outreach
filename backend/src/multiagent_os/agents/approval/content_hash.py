"""Canonical sha256 for approval artifact versions."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def content_sha256(*, artifact: dict[str, Any], version: int) -> str:
    canonical = json.dumps(
        {"version": version, **artifact},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
