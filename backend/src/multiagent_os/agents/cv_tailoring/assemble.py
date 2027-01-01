"""Build tailored CVDocument from selection and rephrased claims."""

from __future__ import annotations

from multiagent_os.cv.schema import Claim, CVDocument, EvidenceCatalog, SkillsGroup


def _apply_text(claim: Claim, rephrased: dict[str, str]) -> Claim:
    new_text = rephrased.get(claim.id)
    if not new_text:
        return claim
    return claim.model_copy(update={"text": new_text})


def _included_claim(prefix: str, claim_id: str, included: set[str]) -> bool:
    return f"{prefix}:{claim_id}" in included


def assemble_document(
    base: CVDocument,
    *,
    included_item_ids: set[str],
    rephrased_claims: dict[str, str],
    catalog: EvidenceCatalog,
) -> CVDocument:
    headline = None
    if base.headline and _included_claim(
        "headline",
        base.headline.id,
        included_item_ids,
    ):
        headline = _apply_text(base.headline, rephrased_claims)

    summary: list[Claim] = []
    for claim in base.summary_sentences:
        if _included_claim("summary", claim.id, included_item_ids):
            summary.append(_apply_text(claim, rephrased_claims))

    skills: list[SkillsGroup] = []
    skill_items: list[Claim] = []
    for group in base.skills_groups:
        for claim in group.items:
            if _included_claim("skill", claim.id, included_item_ids):
                skill_items.append(_apply_text(claim, rephrased_claims))
    if skill_items:
        skills = [SkillsGroup(name="Skills", items=skill_items)]

    experience = []
    for exp in base.experience:
        bullets = []
        for claim in exp.bullets:
            if _included_claim("exp", claim.id, included_item_ids):
                bullets.append(_apply_text(claim, rephrased_claims))
        if bullets:
            experience.append(exp.model_copy(update={"bullets": bullets}))

    doc = base.model_copy(
        update={
            "headline": headline,
            "summary_sentences": summary,
            "skills_groups": skills,
            "experience": experience,
            "target_job_id": base.target_job_id,
        },
    )
    return CVDocument.model_validate(
        doc.model_dump(mode="python"),
        context={"evidence_catalog": catalog},
    )
