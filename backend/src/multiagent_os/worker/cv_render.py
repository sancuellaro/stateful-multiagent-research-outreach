"""Render tailored CV artifacts inside the research worker."""

from __future__ import annotations

import logging
from typing import Any

from multiagent_os.cv.render import build_render_view, render_cv_in_worker
from multiagent_os.cv.schema import CVDocument, EvidenceCatalog, EvidenceRecord

logger = logging.getLogger(__name__)


def maybe_render_tailored_cv(state: dict[str, Any]) -> dict[str, object] | None:
    """When the graph produced a tailored CV, render PDF + LaTeX (timeout-bounded)."""
    if not state.get("tailoring_complete"):
        return None
    raw_doc = state.get("tailored_document")
    if not isinstance(raw_doc, dict):
        return None
    catalog_rows = state.get("evidence_catalog") or []
    records = [EvidenceRecord.model_validate(row) for row in catalog_rows]
    if not records:
        return None
    workspace_id = records[0].workspace_id
    catalog = EvidenceCatalog.from_records(records, workspace_id=workspace_id)
    doc = CVDocument.model_validate(raw_doc)
    is_draft = not bool(state.get("artifact_verified"))
    view = build_render_view(doc, catalog, is_draft=is_draft)
    try:
        artifacts = render_cv_in_worker(view)
    except TimeoutError:
        logger.warning("cv render timed out for tailored document")
        return None
    return {
        "pdf": artifacts.pdf_bytes,
        "latex": artifacts.latex_source,
        "is_draft": "true" if is_draft else "false",
    }
