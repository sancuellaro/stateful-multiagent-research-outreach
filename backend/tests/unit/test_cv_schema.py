"""CV schema validation and deterministic base CV assembly."""

from __future__ import annotations

import uuid
from datetime import date

import pytest
from pydantic import ValidationError

from multiagent_os.cv.base_cv import build_base_cv
from multiagent_os.cv.context import CvBuildContext
from multiagent_os.cv.schema import (
    Claim,
    CVDocument,
    CvHeader,
    EvidenceCatalog,
    EvidenceRecord,
    EvidenceRef,
    ExperienceEntry,
)

_WS = uuid.uuid4()
_OTHER_WS = uuid.uuid4()
_VERIFIED = uuid.uuid4()
_DRAFT = uuid.uuid4()
_FOREIGN = uuid.uuid4()


def _record(
    eid: uuid.UUID,
    *,
    workspace_id: uuid.UUID = _WS,
    status: str = "verified",
    title: str = "Senior Engineer",
    organization: str = "Acme",
    start_date: date | None = date(2022, 1, 1),
    end_date: date | None = date(2024, 6, 1),
    summary: str | None = "Built payments APIs. Led team of four.",
    flags: tuple[str, ...] = (),
) -> EvidenceRecord:
    return EvidenceRecord(
        id=eid,
        workspace_id=workspace_id,
        status=status,
        title=title,
        organization=organization,
        start_date=start_date,
        end_date=end_date,
        summary=summary,
        validation_flags=flags,
    )


def _catalog() -> EvidenceCatalog:
    return EvidenceCatalog.from_records(
        [
            _record(_VERIFIED),
            _record(_DRAFT, status="draft"),
        ],
        workspace_id=_WS,
    )


def _header() -> CvHeader:
    return CvHeader(full_name="Alex Example", email="alex@example.com", location="Remote")


def test_claim_without_evidence_fails_validation() -> None:
    with pytest.raises(ValidationError):
        Claim(id="c1", text="orphan claim", evidence_ids=[])


def test_unverified_evidence_fails_catalog_validation() -> None:
    doc = CVDocument(
        header=_header(),
        summary_sentences=[
            Claim(id="s1", text="Draft only", evidence_ids=[_DRAFT]),
        ],
    )
    with pytest.raises(ValidationError, match="not verified"):
        CVDocument.model_validate(doc.model_dump(), context={"evidence_catalog": _catalog()})


def test_foreign_workspace_evidence_fails_catalog_validation() -> None:
    doc = CVDocument(
        header=_header(),
        experience=[
            ExperienceEntry(
                role_title=EvidenceRef(evidence_id=_FOREIGN),
                organization=EvidenceRef(evidence_id=_FOREIGN),
                start_date=EvidenceRef(evidence_id=_FOREIGN),
                bullets=[],
            ),
        ],
    )
    with pytest.raises(ValidationError, match="not in workspace catalog"):
        CVDocument.model_validate(doc.model_dump(), context={"evidence_catalog": _catalog()})


def test_build_base_cv_is_deterministic() -> None:
    ctx = CvBuildContext(
        workspace_id=_WS,
        header=_header(),
        language="en",
        target_job_id=uuid.uuid4(),
        locked_sections=frozenset({"experience"}),
        education_visible=False,
        verified_evidence=(
            _record(_VERIFIED, title="Backend Engineer", organization="Acme"),
            _record(
                uuid.uuid5(_WS, "second"),
                title="Consultant",
                organization="Beta",
                start_date=date(2020, 1, 1),
                end_date=date(2021, 1, 1),
            ),
        ),
        skills_by_evidence={
            _VERIFIED: ("Python", "PostgreSQL"),
            uuid.uuid5(_WS, "second"): ("Python",),
        },
    )
    first = build_base_cv(ctx).model_dump(mode="json")
    second = build_base_cv(ctx).model_dump(mode="json")
    assert first == second
    assert first["experience"]
    assert first["skills_groups"]
    assert first["education"] == []
    assert first["header"]["email"] == "alex@example.com"
