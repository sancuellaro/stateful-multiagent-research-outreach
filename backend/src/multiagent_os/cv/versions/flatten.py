"""Flatten CVDocument into ordered claims for structural diff."""

from __future__ import annotations

from dataclasses import dataclass

from multiagent_os.cv.schema import CVDocument


@dataclass(frozen=True)
class FlatClaim:
    path: str
    claim_id: str
    text: str
    evidence_ids: tuple[str, ...]


def _eids(raw: list[object]) -> tuple[str, ...]:
    return tuple(str(v) for v in raw)


def flatten_cv_document(doc: CVDocument) -> list[FlatClaim]:
    out: list[FlatClaim] = []
    if doc.headline:
        out.append(
            FlatClaim(
                path="headline",
                claim_id=doc.headline.id,
                text=doc.headline.text,
                evidence_ids=_eids(list(doc.headline.evidence_ids)),
            ),
        )
    for idx, claim in enumerate(doc.summary_sentences):
        out.append(
            FlatClaim(
                path=f"summary[{idx}]",
                claim_id=claim.id,
                text=claim.text,
                evidence_ids=_eids(list(claim.evidence_ids)),
            ),
        )
    for gidx, group in enumerate(doc.skills_groups):
        for iidx, claim in enumerate(group.items):
            out.append(
                FlatClaim(
                    path=f"skills[{gidx}].items[{iidx}]",
                    claim_id=claim.id,
                    text=claim.text,
                    evidence_ids=_eids(list(claim.evidence_ids)),
                ),
            )
    for eidx, experience in enumerate(doc.experience):
        for bidx, claim in enumerate(experience.bullets):
            out.append(
                FlatClaim(
                    path=f"experience[{eidx}].bullets[{bidx}]",
                    claim_id=claim.id,
                    text=claim.text,
                    evidence_ids=_eids(list(claim.evidence_ids)),
                ),
            )
    for pidx, project in enumerate(doc.projects):
        for bidx, claim in enumerate(project.bullets):
            out.append(
                FlatClaim(
                    path=f"projects[{pidx}].bullets[{bidx}]",
                    claim_id=claim.id,
                    text=claim.text,
                    evidence_ids=_eids(list(claim.evidence_ids)),
                ),
            )
    for edidx, education in enumerate(doc.education):
        for bidx, claim in enumerate(education.bullets):
            out.append(
                FlatClaim(
                    path=f"education[{edidx}].bullets[{bidx}]",
                    claim_id=claim.id,
                    text=claim.text,
                    evidence_ids=_eids(list(claim.evidence_ids)),
                ),
            )
    for lidx, language in enumerate(doc.languages):
        out.append(
            FlatClaim(
                path=f"languages[{lidx}]",
                claim_id=language.label.id,
                text=language.label.text,
                evidence_ids=_eids(list(language.label.evidence_ids)),
            ),
        )
    return out
