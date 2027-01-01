"""Document Studio server helpers."""

from __future__ import annotations

import uuid

from multiagent_os.cv.schema import Claim, CVDocument, CvHeader, EvidenceRef, ExperienceEntry
from multiagent_os.cv.studio import build_studio_payload
from multiagent_os.cv.versions.document_edit import apply_claim_text_edit
from multiagent_os.cv.versions.hash import cv_document_sha256
from multiagent_os.db.models import Evidence

_E1 = uuid.uuid4()
_JOB = uuid.uuid4()


def _doc() -> CVDocument:
    ref = EvidenceRef(evidence_id=_E1)
    return CVDocument(
        header=CvHeader(full_name="Alex", email="a@example.com"),
        experience=[
            ExperienceEntry(
                role_title=ref,
                organization=ref,
                start_date=ref,
                bullets=[Claim(id="b1", text="Built APIs.", evidence_ids=[_E1])],
            ),
        ],
    )


def test_apply_claim_text_edit() -> None:
    edited = apply_claim_text_edit(_doc(), claim_id="b1", new_text="Built Python APIs.")
    assert edited.experience[0].bullets[0].text == "Built Python APIs."


def test_build_studio_claim_status_from_verifier_report() -> None:
    doc = _doc()
    version = type(
        "CvVersion",
        (),
        {
            "id": uuid.uuid4(),
            "parent_version_id": None,
            "job_id": _JOB,
            "status": "draft",
            "change_reason": None,
            "document_json": doc.model_dump(mode="json"),
            "verifier_report_json": {
                "claim_results": [{"claim_id": "b1", "status": "blocked"}],
                "artifact_verified": False,
            },
            "approval_id": None,
            "agent_run_id": None,
        },
    )()
    evidence = Evidence(
        id=_E1,
        workspace_id=uuid.uuid4(),
        title="API work",
        organization="Co",
        status="verified",
        summary="Built billing APIs in Python.",
    )
    payload = build_studio_payload(
        version,
        application_id=None,
        agent_run_id=None,
        evidence_rows=[evidence],
    )
    assert payload.claims[0].status == "blocked"
    assert "billing APIs" in payload.claims[0].evidence_summaries[0]


def test_cv_document_sha256_stable() -> None:
    doc = _doc().model_dump(mode="json")
    vid = str(uuid.uuid4())
    a = cv_document_sha256(version_id=vid, document=doc)
    b = cv_document_sha256(version_id=vid, document=doc)
    assert a == b
    assert len(a) == 64
