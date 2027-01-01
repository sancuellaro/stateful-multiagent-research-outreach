"""Content hash for CV approval binding."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def cv_document_sha256(*, version_id: str, document: dict[str, Any]) -> str:
    canonical = json.dumps(
        {"version_id": version_id, "document": document},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
