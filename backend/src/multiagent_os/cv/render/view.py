"""Plain-text view model for CV HTML/LaTeX rendering."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from multiagent_os.cv.catalog_render import (
    render_end_date,
    render_organization,
    render_role_title,
    render_start_date,
)
from multiagent_os.cv.schema import CVDocument, EvidenceCatalog


@dataclass(frozen=True)
class ExperienceView:
    role_title: str
    organization: str
    date_range: str
    bullets: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CvRenderView:
    full_name: str
    contact_line: str
    headline: str | None
    summary_lines: list[str]
    skill_lines: list[str]
    experience: list[ExperienceView]
    education_lines: list[str]
    language_lines: list[str]
    is_draft: bool = True


def _format_date(value: date | None) -> str:
    if value is None:
        return ""
    return value.strftime("%Y-%m")


def _date_range(start: date | None, end: date | None) -> str:
    left = _format_date(start)
    right = _format_date(end) if end else "Present"
    if not left:
        return right
    return f"{left} – {right}"


def build_render_view(
    doc: CVDocument,
    catalog: EvidenceCatalog,
    *,
    is_draft: bool,
) -> CvRenderView:
    contact_bits: list[str] = [doc.header.email]
    if doc.header.phone:
        contact_bits.append(doc.header.phone)
    if doc.header.location:
        contact_bits.append(doc.header.location)
    for link in doc.header.links:
        contact_bits.append(link)

    summary = [c.text for c in doc.summary_sentences]
    skill_lines = [c.text for group in doc.skills_groups for c in group.items]

    experience: list[ExperienceView] = []
    for row in doc.experience:
        start = render_start_date(row.start_date, catalog)
        end = render_end_date(row.end_date, catalog) if row.end_date else None
        experience.append(
            ExperienceView(
                role_title=render_role_title(row.role_title, catalog),
                organization=render_organization(row.organization, catalog),
                date_range=_date_range(start, end),
                bullets=[b.text for b in row.bullets],
            ),
        )

    education: list[str] = []
    if doc.education_visible:
        for education_row in doc.education:
            inst = catalog.get(education_row.institution.evidence_id)
            cred = catalog.get(education_row.credential.evidence_id)
            cred_label = cred.title if cred else ""
            inst_label = inst.organization if inst else ""
            label = f"{cred_label} — {inst_label}".strip(" —")
            if label:
                education.append(label)
            education.extend(b.text for b in education_row.bullets)

    languages = [row.label.text for row in doc.languages]

    return CvRenderView(
        full_name=doc.header.full_name,
        contact_line=" · ".join(contact_bits),
        headline=doc.headline.text if doc.headline else None,
        summary_lines=summary,
        skill_lines=skill_lines,
        experience=experience,
        education_lines=education,
        language_lines=languages,
        is_draft=is_draft,
    )
