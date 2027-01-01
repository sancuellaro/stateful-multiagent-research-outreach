"""Derive JD keywords from structured requirements (no LLM)."""

from __future__ import annotations

import re
from typing import Any

from multiagent_os.agents.cv_tailoring.schemas import TargetAnalysis

_TOKEN = re.compile(r"[a-z0-9+#.]{2,}")


def _labels_from_requirements(job_requirements: dict[str, Any]) -> list[str]:
    labels: list[str] = []
    for key in ("must_have", "nice_to_have", "responsibilities"):
        for item in job_requirements.get(key) or []:
            if isinstance(item, dict):
                label = str(item.get("label") or "").strip()
            else:
                label = str(item).strip()
            if label:
                labels.append(label)
    title = str(job_requirements.get("title") or "").strip()
    if title:
        labels.insert(0, title)
    return labels


def analyze_target(job_requirements: dict[str, Any]) -> TargetAnalysis:
    must_have_labels = _labels_from_requirements(job_requirements)
    keywords: set[str] = set()
    for label in must_have_labels:
        for match in _TOKEN.findall(label.lower()):
            keywords.add(match)
    return TargetAnalysis(
        job_title=str(job_requirements.get("title") or ""),
        jd_keywords=sorted(keywords),
        must_have_labels=must_have_labels,
    )
