"""Structural CV version diff with word-level reword detection."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from pydantic import BaseModel, Field

from multiagent_os.cv.schema import CVDocument
from multiagent_os.cv.versions.flatten import flatten_cv_document


class EvidenceSide(BaseModel):
    evidence_ids: list[str] = Field(default_factory=list)


class DiffAdded(BaseModel):
    path: str
    claim_id: str
    text: str
    evidence: EvidenceSide


class DiffRemoved(BaseModel):
    path: str
    claim_id: str
    text: str
    evidence: EvidenceSide


class DiffMoved(BaseModel):
    claim_id: str
    from_path: str
    to_path: str
    evidence: EvidenceSide


class WordChange(BaseModel):
    kind: str
    text: str


class DiffReworded(BaseModel):
    path: str
    claim_id: str
    base_text: str
    head_text: str
    word_changes: list[WordChange]
    base_evidence: EvidenceSide
    head_evidence: EvidenceSide


class CvStructuralDiff(BaseModel):
    base_version_id: str
    head_version_id: str
    job_id: str | None
    added: list[DiffAdded] = Field(default_factory=list)
    removed: list[DiffRemoved] = Field(default_factory=list)
    moved: list[DiffMoved] = Field(default_factory=list)
    reworded: list[DiffReworded] = Field(default_factory=list)


def _tokenize(text: str) -> list[str]:
    return [part for part in re.split(r"(\s+)", text) if part and not part.isspace()]


def word_level_changes(base_text: str, head_text: str) -> list[WordChange]:
    base_tokens = _tokenize(base_text)
    head_tokens = _tokenize(head_text)
    matcher = SequenceMatcher(None, base_tokens, head_tokens)
    changes: list[WordChange] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag in {"replace", "delete"}:
            changes.append(WordChange(kind="removed", text="".join(base_tokens[i1:i2])))
        if tag in {"replace", "insert"}:
            changes.append(WordChange(kind="added", text="".join(head_tokens[j1:j2])))
    return [c for c in changes if c.text]


def compute_structural_diff(
    *,
    base_doc: CVDocument,
    head_doc: CVDocument,
    base_version_id: str,
    head_version_id: str,
    job_id: str | None,
) -> CvStructuralDiff:
    base_flat = flatten_cv_document(base_doc)
    head_flat = flatten_cv_document(head_doc)
    base_by_id = {row.claim_id: row for row in base_flat}
    head_by_id = {row.claim_id: row for row in head_flat}
    base_ids = set(base_by_id)
    head_ids = set(head_by_id)

    added: list[DiffAdded] = []
    removed: list[DiffRemoved] = []
    moved: list[DiffMoved] = []
    reworded: list[DiffReworded] = []

    for cid in sorted(head_ids - base_ids):
        row = head_by_id[cid]
        added.append(
            DiffAdded(
                path=row.path,
                claim_id=row.claim_id,
                text=row.text,
                evidence=EvidenceSide(evidence_ids=list(row.evidence_ids)),
            ),
        )

    for cid in sorted(base_ids - head_ids):
        row = base_by_id[cid]
        removed.append(
            DiffRemoved(
                path=row.path,
                claim_id=row.claim_id,
                text=row.text,
                evidence=EvidenceSide(evidence_ids=list(row.evidence_ids)),
            ),
        )

    for cid in sorted(base_ids & head_ids):
        base_row = base_by_id[cid]
        head_row = head_by_id[cid]
        if base_row.path != head_row.path:
            moved.append(
                DiffMoved(
                    claim_id=cid,
                    from_path=base_row.path,
                    to_path=head_row.path,
                    evidence=EvidenceSide(evidence_ids=list(head_row.evidence_ids)),
                ),
            )
        if base_row.text != head_row.text:
            reworded.append(
                DiffReworded(
                    path=head_row.path,
                    claim_id=cid,
                    base_text=base_row.text,
                    head_text=head_row.text,
                    word_changes=word_level_changes(base_row.text, head_row.text),
                    base_evidence=EvidenceSide(evidence_ids=list(base_row.evidence_ids)),
                    head_evidence=EvidenceSide(evidence_ids=list(head_row.evidence_ids)),
                ),
            )

    return CvStructuralDiff(
        base_version_id=base_version_id,
        head_version_id=head_version_id,
        job_id=job_id,
        added=added,
        removed=removed,
        moved=moved,
        reworded=reworded,
    )
