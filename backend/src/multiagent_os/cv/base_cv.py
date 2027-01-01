"""Assemble a CV from verified evidence only (no LLM)."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from datetime import date
from typing import Any

from multiagent_os.cv.context import CvBuildContext
from multiagent_os.cv.schema import (
    Claim,
    CVDocument,
    EducationEntry,
    EvidenceCatalog,
    EvidenceRef,
    ExperienceEntry,
    SkillsGroup,
)


def _sort_key(
    record_end: date | None,
    record_start: date | None,
    title: str,
    eid: uuid.UUID,
) -> tuple[date, str, str]:
    primary = record_end or record_start or date.min
    return (primary, title.lower(), str(eid))


def _claim_id(workspace_id: uuid.UUID, text: str, evidence_ids: Iterable[uuid.UUID]) -> str:
    parts = [text.strip().lower(), *[str(e) for e in evidence_ids]]
    return uuid.uuid5(workspace_id, "|".join(parts)).hex[:16]


def _sentences_from_summary(summary: str | None) -> list[str]:
    if not summary or not summary.strip():
        return []
    chunks = re.split(r"(?<=[.!?])\s+", summary.strip())
    return [part.strip() for part in chunks if part.strip()]


def _bullets_for_record(
    ctx: CvBuildContext,
    record_id: uuid.UUID,
    summary: str | None,
) -> list[Claim]:
    sentences = _sentences_from_summary(summary)
    if not sentences and summary and summary.strip():
        sentences = [summary.strip()]
    return [
        Claim(
            id=_claim_id(ctx.workspace_id, sentence, [record_id]),
            text=sentence,
            evidence_ids=[record_id],
        )
        for sentence in sentences
    ]


def _verified_rows(ctx: CvBuildContext) -> list[Any]:
    return sorted(
        [r for r in ctx.verified_evidence if r.is_verified],
        key=lambda r: _sort_key(r.end_date, r.start_date, r.title, r.id),
        reverse=True,
    )


def _experience_entries(ctx: CvBuildContext) -> list[ExperienceEntry]:
    entries: list[ExperienceEntry] = []
    for record in _verified_rows(ctx):
        if record.has_flag("education"):
            continue
        ref = EvidenceRef(evidence_id=record.id)
        entries.append(
            ExperienceEntry(
                role_title=ref,
                organization=ref,
                start_date=ref,
                end_date=ref if record.end_date else None,
                bullets=_bullets_for_record(ctx, record.id, record.summary),
            ),
        )
    return entries


def _education_entries(ctx: CvBuildContext) -> list[EducationEntry]:
    if not ctx.education_visible:
        return []
    rows = [r for r in _verified_rows(ctx) if r.has_flag("education")]
    entries: list[EducationEntry] = []
    for record in rows:
        ref = EvidenceRef(evidence_id=record.id)
        entries.append(
            EducationEntry(
                institution=ref,
                credential=ref,
                start_date=ref if record.start_date else None,
                end_date=ref if record.end_date else None,
                bullets=_bullets_for_record(ctx, record.id, record.summary),
            ),
        )
    return entries


def _skills_groups(ctx: CvBuildContext) -> list[SkillsGroup]:
    verified = {r.id for r in ctx.verified_evidence if r.is_verified}
    skill_to_evidence: dict[str, list[uuid.UUID]] = {}
    for eid, skills in sorted(ctx.skills_by_evidence.items(), key=lambda item: str(item[0])):
        if eid not in verified:
            continue
        for skill in skills:
            key = skill.strip().lower()
            if not key:
                continue
            skill_to_evidence.setdefault(key, []).append(eid)
    items: list[Claim] = []
    for skill_name in sorted(skill_to_evidence.keys()):
        evidence_ids = list(dict.fromkeys(skill_to_evidence[skill_name]))
        items.append(
            Claim(
                id=_claim_id(ctx.workspace_id, skill_name, evidence_ids),
                text=skill_name,
                evidence_ids=evidence_ids,
            ),
        )
    if not items:
        return []
    return [SkillsGroup(name="Skills", items=items)]


def _summary_sentences(ctx: CvBuildContext) -> list[Claim]:
    sentences: list[Claim] = []
    for record in _verified_rows(ctx):
        for sentence in _sentences_from_summary(record.summary):
            sentences.append(
                Claim(
                    id=_claim_id(ctx.workspace_id, sentence, [record.id]),
                    text=sentence,
                    evidence_ids=[record.id],
                ),
            )
    # deterministic dedupe by id
    by_id = {claim.id: claim for claim in sentences}
    return [by_id[k] for k in sorted(by_id.keys())]


def _headline(ctx: CvBuildContext) -> Claim | None:
    rows = _verified_rows(ctx)
    if not rows:
        return None
    record = rows[0]
    text = record.title.strip()
    return Claim(
        id=_claim_id(ctx.workspace_id, f"headline:{text}", [record.id]),
        text=text,
        evidence_ids=[record.id],
    )


def build_base_cv(ctx: CvBuildContext) -> CVDocument:
    """Build a CV from verified evidence; output is validated and deterministic."""
    catalog = EvidenceCatalog.from_records(
        list(ctx.verified_evidence),
        workspace_id=ctx.workspace_id,
    )
    doc = CVDocument(
        header=ctx.header,
        headline=_headline(ctx),
        summary_sentences=_summary_sentences(ctx),
        skills_groups=_skills_groups(ctx),
        experience=_experience_entries(ctx),
        projects=[],
        education=_education_entries(ctx),
        languages=[],
        language=ctx.language,
        target_job_id=ctx.target_job_id,
        locked_sections=sorted(ctx.locked_sections),
        education_visible=ctx.education_visible,
    )
    return CVDocument.model_validate(
        doc.model_dump(mode="python"),
        context={"evidence_catalog": catalog},
    )
