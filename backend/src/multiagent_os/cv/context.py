"""Inputs for deterministic base CV assembly."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Literal

from multiagent_os.cv.schema import CvHeader, CvSection, EvidenceRecord

CvLanguage = Literal["en", "es"]


@dataclass(frozen=True)
class CvBuildContext:
    workspace_id: uuid.UUID
    header: CvHeader
    language: CvLanguage = "en"
    target_job_id: uuid.UUID | None = None
    locked_sections: frozenset[CvSection] = field(default_factory=frozenset)
    education_visible: bool = False
    verified_evidence: tuple[EvidenceRecord, ...] = ()
    skills_by_evidence: dict[uuid.UUID, tuple[str, ...]] = field(default_factory=dict)
