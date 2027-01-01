"""CV version structural diff and immutability rules."""

from __future__ import annotations

import uuid

import pytest

from multiagent_os.core.exceptions import ConflictError
from multiagent_os.cv.schema import Claim, CVDocument, CvHeader, EvidenceRef, ExperienceEntry
from multiagent_os.cv.versions.diff import compute_structural_diff
from multiagent_os.cv.versions.service import create_approved_version

_JOB = uuid.uuid4()
_E1 = uuid.uuid4()
_WS = uuid.uuid4()


def _doc(*, bullet: str, claim_id: str = "b1") -> CVDocument:
    ref = EvidenceRef(evidence_id=_E1)
    return CVDocument(
        header=CvHeader(full_name="Alex", email="a@example.com"),
        experience=[
            ExperienceEntry(
                role_title=ref,
                organization=ref,
                start_date=ref,
                bullets=[
                    Claim(id=claim_id, text=bullet, evidence_ids=[_E1]),
                ],
            ),
        ],
    )


def test_diff_added_removed_reworded_and_moved() -> None:
    base = _doc(bullet="Built Python APIs for billing.")
    head = CVDocument(
        header=CvHeader(full_name="Alex", email="a@example.com"),
        summary_sentences=[
            Claim(id="s1", text="New summary line.", evidence_ids=[_E1]),
        ],
        experience=[
            ExperienceEntry(
                role_title=EvidenceRef(evidence_id=_E1),
                organization=EvidenceRef(evidence_id=_E1),
                start_date=EvidenceRef(evidence_id=_E1),
                bullets=[
                    Claim(
                        id="b1",
                        text="Built Python services for billing platform.",
                        evidence_ids=[_E1],
                    ),
                ],
            ),
        ],
    )
    diff = compute_structural_diff(
        base_doc=base,
        head_doc=head,
        base_version_id="base-id",
        head_version_id="head-id",
        job_id=str(_JOB),
    )
    assert len(diff.added) == 1
    assert diff.added[0].claim_id == "s1"
    assert len(diff.reworded) == 1
    assert diff.reworded[0].claim_id == "b1"
    assert diff.reworded[0].word_changes
    assert diff.reworded[0].base_evidence.evidence_ids == [str(_E1)]


@pytest.mark.asyncio
async def test_cannot_create_approved_snapshot_from_approved_parent() -> None:
    parent = type(
        "CvVersion",
        (),
        {
            "status": "approved",
            "job_id": _JOB,
            "document_json": _doc(bullet="x").model_dump(mode="json"),
            "verifier_report_json": None,
            "prompt_versions_json": {},
            "model_versions_json": {},
            "agent_run_id": None,
            "label": "test",
        },
    )()

    class _Session:
        async def scalar(self, *_a, **_k):
            return parent

    with pytest.raises(ConflictError):
        await create_approved_version(
            _Session(),  # type: ignore[arg-type]
            workspace_id=_WS,
            parent_version_id=uuid.uuid4(),
            approval_id=uuid.uuid4(),
            pdf_sha256="a" * 64,
        )
