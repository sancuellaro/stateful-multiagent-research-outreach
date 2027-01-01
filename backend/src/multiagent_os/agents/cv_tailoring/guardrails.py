"""Deprecated: use multiagent_os.cv.verifier for claim checks."""

from __future__ import annotations

import uuid

from multiagent_os.cv.schema import Claim, CVDocument, EvidenceCatalog
from multiagent_os.cv.verifier import (
    CvVerifierJudge,
    VerificationReport,
    layer1_verify_claim_text,
    verify_cv_document,
)


def verify_claim_text(
    text: str,
    *,
    claim: Claim,
    catalog: EvidenceCatalog,
    jd_keywords: list[str],
    workspace_id: uuid.UUID | None = None,
) -> list[str]:
    wid = workspace_id or catalog._workspace_id  # noqa: SLF001
    if wid is None and claim.evidence_ids:
        row = catalog.get(claim.evidence_ids[0])
        wid = row.workspace_id if row else uuid.UUID(int=0)
    return layer1_verify_claim_text(
        text,
        claim=claim,
        catalog=catalog,
        workspace_id=wid or uuid.UUID(int=0),
        jd_keywords=jd_keywords,
    )


async def verify_document_async(
    doc: CVDocument,
    *,
    catalog: EvidenceCatalog,
    workspace_id: uuid.UUID,
    jd_keywords: list[str],
    judge: CvVerifierJudge | None = None,
) -> tuple[list[str], VerificationReport]:
    report = await verify_cv_document(
        doc,
        catalog=catalog,
        workspace_id=workspace_id,
        judge=judge,
        jd_keywords=jd_keywords,
    )
    issues: list[str] = []
    for row in report.claim_results:
        if row.status == "blocked":
            issues.extend(row.layer1_issues)
            if row.layer2 is not None:
                issues.append(f"entailment:{row.layer2.verdict}:{row.layer2.reason}")
    return issues, report


def verify_document(
    doc: CVDocument,
    *,
    catalog: EvidenceCatalog,
    jd_keywords: list[str],
    workspace_id: uuid.UUID | None = None,
) -> list[str]:
    """Layer-1-only sync helper (no judge)."""
    wid = workspace_id or catalog._workspace_id  # noqa: SLF001
    if wid is None:
        wid = uuid.UUID(int=0)
    issues: list[str] = []
    from multiagent_os.cv.verifier import iter_document_claims

    for claim, text in iter_document_claims(doc):
        issues.extend(
            layer1_verify_claim_text(
                text,
                claim=claim,
                catalog=catalog,
                workspace_id=wid,
                jd_keywords=jd_keywords,
            ),
        )
    return issues
