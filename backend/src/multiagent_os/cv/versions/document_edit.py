"""Apply human inline edits to immutable CV documents (new version only)."""

from __future__ import annotations

from multiagent_os.core.exceptions import ConflictError
from multiagent_os.cv.schema import CVDocument


def apply_claim_text_edit(doc: CVDocument, *, claim_id: str, new_text: str) -> CVDocument:
    text = new_text.strip()
    if not text:
        raise ConflictError("claim text cannot be empty")
    copy = doc.model_copy(deep=True)
    if not _update_claim_text(copy, claim_id, text):
        raise ConflictError(f"claim {claim_id!r} not found in document")
    return copy


def _update_claim_text(doc: CVDocument, claim_id: str, text: str) -> bool:
    if doc.headline and doc.headline.id == claim_id:
        doc.headline.text = text
        return True
    for claim in doc.summary_sentences:
        if claim.id == claim_id:
            claim.text = text
            return True
    for group in doc.skills_groups:
        for claim in group.items:
            if claim.id == claim_id:
                claim.text = text
                return True
    for experience in doc.experience:
        for claim in experience.bullets:
            if claim.id == claim_id:
                claim.text = text
                return True
    for project in doc.projects:
        for claim in project.bullets:
            if claim.id == claim_id:
                claim.text = text
                return True
    for education in doc.education:
        for claim in education.bullets:
            if claim.id == claim_id:
                claim.text = text
                return True
    for language in doc.languages:
        if language.label.id == claim_id:
            language.label.text = text
            return True
    return False
