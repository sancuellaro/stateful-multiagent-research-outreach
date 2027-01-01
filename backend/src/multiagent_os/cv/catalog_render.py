"""Render evidence-backed fields from the catalog (no free-text org/title)."""

from __future__ import annotations

from datetime import date

from multiagent_os.cv.schema import EvidenceCatalog, EvidenceRecord, EvidenceRef


def render_role_title(ref: EvidenceRef, catalog: EvidenceCatalog) -> str:
    row: EvidenceRecord | None = catalog.get(ref.evidence_id)
    if row is None:
        msg = f"evidence {ref.evidence_id} missing from catalog"
        raise KeyError(msg)
    return row.title


def render_organization(ref: EvidenceRef, catalog: EvidenceCatalog) -> str:
    row: EvidenceRecord | None = catalog.get(ref.evidence_id)
    if row is None:
        msg = f"evidence {ref.evidence_id} missing from catalog"
        raise KeyError(msg)
    return row.organization


def render_start_date(ref: EvidenceRef, catalog: EvidenceCatalog) -> date | None:
    row: EvidenceRecord | None = catalog.get(ref.evidence_id)
    return row.start_date if row else None


def render_end_date(ref: EvidenceRef, catalog: EvidenceCatalog) -> date | None:
    row: EvidenceRecord | None = catalog.get(ref.evidence_id)
    return row.end_date if row else None
