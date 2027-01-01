"""Evidence-backed CV document schema (Pydantic v2)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

CvLanguage = Literal["en", "es"]
CvSection = Literal[
    "header",
    "headline",
    "summary",
    "skills",
    "experience",
    "projects",
    "education",
    "languages",
]


class Claim(BaseModel):
    """Narrative line backed by at least one evidence row."""

    model_config = ConfigDict(str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[uuid.UUID] = Field(min_length=1)

    @field_validator("evidence_ids")
    @classmethod
    def unique_evidence_ids(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        deduped = list(dict.fromkeys(value))
        if not deduped:
            raise ValueError("evidence_ids must contain at least one id")
        return deduped


class EvidenceRef(BaseModel):
    """Rendered organization, role title, or dates come from this evidence row."""

    evidence_id: uuid.UUID


class CvHeader(BaseModel):
    """Contact block sourced from the user profile — never from an LLM."""

    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str = Field(min_length=1, max_length=256)
    email: str = Field(min_length=3, max_length=320)
    phone: str | None = Field(default=None, max_length=64)
    location: str | None = Field(default=None, max_length=256)
    links: list[str] = Field(default_factory=list, max_length=8)


class SkillsGroup(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    items: list[Claim] = Field(min_length=1)


class ExperienceEntry(BaseModel):
    role_title: EvidenceRef
    organization: EvidenceRef
    start_date: EvidenceRef
    end_date: EvidenceRef | None = None
    bullets: list[Claim] = Field(default_factory=list)


class ProjectEntry(BaseModel):
    name: EvidenceRef
    bullets: list[Claim] = Field(default_factory=list)


class EducationEntry(BaseModel):
    institution: EvidenceRef
    credential: EvidenceRef
    start_date: EvidenceRef | None = None
    end_date: EvidenceRef | None = None
    bullets: list[Claim] = Field(default_factory=list)


class LanguageEntry(BaseModel):
    label: Claim


class CVDocument(BaseModel):
    """Tailored CV where every claim cites verified evidence."""

    model_config = ConfigDict(str_strip_whitespace=True)

    header: CvHeader
    headline: Claim | None = None
    summary_sentences: list[Claim] = Field(default_factory=list)
    skills_groups: list[SkillsGroup] = Field(default_factory=list)
    experience: list[ExperienceEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)
    languages: list[LanguageEntry] = Field(default_factory=list)

    language: CvLanguage = "en"
    target_job_id: uuid.UUID | None = None
    locked_sections: list[CvSection] = Field(default_factory=list)
    education_visible: bool = False

    @model_validator(mode="after")
    def validate_evidence_catalog(self, info: ValidationInfo) -> CVDocument:
        catalog: EvidenceCatalog | None = None
        if info.context:
            catalog = info.context.get("evidence_catalog")
        if catalog is None:
            return self
        catalog.validate_claims(self._iter_claims())
        catalog.validate_refs(self._iter_evidence_refs())
        return self

    def _iter_claims(self) -> list[Claim]:
        claims: list[Claim] = []
        if self.headline:
            claims.append(self.headline)
        claims.extend(self.summary_sentences)
        for group in self.skills_groups:
            claims.extend(group.items)
        for experience in self.experience:
            claims.extend(experience.bullets)
        for project in self.projects:
            claims.extend(project.bullets)
        for education in self.education:
            claims.extend(education.bullets)
        for language in self.languages:
            claims.append(language.label)
        return claims

    def _iter_evidence_refs(self) -> list[uuid.UUID]:
        ids: list[uuid.UUID] = []
        for experience in self.experience:
            ids.append(experience.role_title.evidence_id)
            ids.append(experience.organization.evidence_id)
            ids.append(experience.start_date.evidence_id)
            if experience.end_date:
                ids.append(experience.end_date.evidence_id)
        for project in self.projects:
            ids.append(project.name.evidence_id)
        for education in self.education:
            ids.append(education.institution.evidence_id)
            ids.append(education.credential.evidence_id)
            if education.start_date:
                ids.append(education.start_date.evidence_id)
            if education.end_date:
                ids.append(education.end_date.evidence_id)
        return ids


class EvidenceRecord(BaseModel):
    """Workspace evidence row allowed in CV validation."""

    model_config = ConfigDict(frozen=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    status: str
    title: str
    organization: str
    start_date: Any | None = None
    end_date: Any | None = None
    summary: str | None = None
    validation_flags: tuple[str, ...] = ()

    @property
    def is_verified(self) -> bool:
        return self.status == "verified"

    def has_flag(self, name: str) -> bool:
        return name in self.validation_flags


class EvidenceCatalog:
    """Verified, tenant-scoped evidence index for CV validation."""

    def __init__(
        self,
        records: dict[uuid.UUID, EvidenceRecord],
        *,
        workspace_id: uuid.UUID | None = None,
    ) -> None:
        self._records = records
        self._workspace_id = workspace_id

    @classmethod
    def from_records(
        cls,
        records: list[EvidenceRecord],
        *,
        workspace_id: uuid.UUID | None = None,
    ) -> EvidenceCatalog:
        wid = workspace_id
        if wid is None and records:
            wid = records[0].workspace_id
        return cls({row.id: row for row in records}, workspace_id=wid)

    def get(self, evidence_id: uuid.UUID) -> EvidenceRecord | None:
        return self._records.get(evidence_id)

    def validate_claims(self, claims: list[Claim]) -> None:
        for claim in claims:
            if not claim.evidence_ids:
                raise ValueError(f"claim {claim.id!r} requires evidence_ids")
            for eid in claim.evidence_ids:
                self._require_verified(eid, field="claim")

    def validate_refs(self, evidence_ids: list[uuid.UUID]) -> None:
        for eid in evidence_ids:
            self._require_verified(eid, field="evidence_ref")

    def _require_verified(self, evidence_id: uuid.UUID, *, field: str) -> EvidenceRecord:
        row = self._records.get(evidence_id)
        if row is None:
            raise ValueError(f"{field}: evidence {evidence_id} is not in workspace catalog")
        if self._workspace_id is not None and row.workspace_id != self._workspace_id:
            raise ValueError(f"{field}: evidence {evidence_id} is not in workspace catalog")
        if not row.is_verified:
            raise ValueError(f"{field}: evidence {evidence_id} is not verified")
        return row
