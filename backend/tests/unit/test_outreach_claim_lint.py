"""Outreach grounding uses the same deterministic claim check as the CV verifier."""

from __future__ import annotations

import uuid

from multiagent_os.agents.outreach.lint import lint_draft
from multiagent_os.agents.outreach.schemas import OutreachClaim, OutreachDraftPayload
from multiagent_os.claims.deterministic import layer1_verify_claim_text
from multiagent_os.cv.schema import Claim, EvidenceCatalog, EvidenceRecord
from multiagent_os.cv.verifier import layer1_verify_claim_text as cv_layer1

_WORKSPACE = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")
_EVIDENCE = uuid.UUID("11111111-1111-4111-8111-111111111101")
_UNKNOWN = uuid.UUID("11111111-1111-4111-8111-111111111199")


def _catalog() -> EvidenceCatalog:
    return EvidenceCatalog.from_records(
        [
            EvidenceRecord(
                id=_EVIDENCE,
                workspace_id=_WORKSPACE,
                status="verified",
                title="Python pipelines",
                organization="Fictional Org",
                summary="Built batch pipelines in Python for reporting dashboards.",
            )
        ],
        workspace_id=_WORKSPACE,
    )


def _payload(claim: OutreachClaim) -> OutreachDraftPayload:
    return OutreachDraftPayload(
        subject="Interest in the fictional role",
        body="Hi — I built Python reporting dashboards.",
        claims=[claim],
        rationale="Evidence-backed outreach draft.",
    )


def test_shared_claim_check_is_the_cv_layer() -> None:
    assert layer1_verify_claim_text is cv_layer1


def test_supported_claim_passes_with_catalog() -> None:
    cleaned, errors = lint_draft(
        _payload(OutreachClaim(text="Built Python reporting dashboards.", evidence_id=_EVIDENCE)),
        channel="email",
        language="en",
        verified_evidence={_EVIDENCE},
        company_urls=set(),
        prior_bodies=[],
        evidence_catalog=_catalog(),
        workspace_id=_WORKSPACE,
    )
    assert errors == []
    assert cleaned is not None


def test_unsupported_number_blocks_and_names_the_reason() -> None:
    cleaned, errors = lint_draft(
        _payload(OutreachClaim(text="Cut reporting latency by 40%.", evidence_id=_EVIDENCE)),
        channel="email",
        language="en",
        verified_evidence={_EVIDENCE},
        company_urls=set(),
        prior_bodies=[],
        evidence_catalog=_catalog(),
        workspace_id=_WORKSPACE,
    )
    assert cleaned is None
    assert any("number_without_evidence:40%" in err for err in errors)


def test_unknown_evidence_blocks_instead_of_dropping_the_claim() -> None:
    cleaned, errors = lint_draft(
        _payload(OutreachClaim(text="Built Python reporting dashboards.", evidence_id=_UNKNOWN)),
        channel="email",
        language="en",
        verified_evidence={_EVIDENCE},
        company_urls=set(),
        prior_bodies=[],
        evidence_catalog=_catalog(),
        workspace_id=_WORKSPACE,
    )
    assert cleaned is None
    assert any(f"evidence_not_verified:{_UNKNOWN}" in err for err in errors)


def test_missing_catalog_blocks_a_cited_claim() -> None:
    cleaned, errors = lint_draft(
        _payload(OutreachClaim(text="Built Python reporting dashboards.", evidence_id=_EVIDENCE)),
        channel="email",
        language="en",
        verified_evidence={_EVIDENCE},
        company_urls=set(),
        prior_bodies=[],
    )
    assert cleaned is None
    assert "evidence catalog required" in errors


def test_cv_and_outreach_report_the_same_unsupported_number() -> None:
    claim = Claim(
        id="outreach-0",
        text="Cut reporting latency by 40%.",
        evidence_ids=[_EVIDENCE],
    )
    issues = layer1_verify_claim_text(
        claim.text,
        claim=claim,
        catalog=_catalog(),
        workspace_id=_WORKSPACE,
    )
    assert "number_without_evidence:40%" in issues
