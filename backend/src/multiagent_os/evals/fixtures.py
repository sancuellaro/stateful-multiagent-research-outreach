"""Synthetic fixture helpers for eval runs."""

from __future__ import annotations

import uuid
from typing import Any

from multiagent_os.cv.schema import EvidenceCatalog, EvidenceRecord


def workspace_id_from_fixtures(fixtures: dict[str, Any]) -> uuid.UUID:
    raw = fixtures.get("workspace_id") or "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1"
    return uuid.UUID(str(raw))


def build_evidence_catalog(fixtures: dict[str, Any]) -> EvidenceCatalog:
    wid = workspace_id_from_fixtures(fixtures)
    evidence = fixtures.get("evidence") or {}
    claims = evidence.get("claims") or []
    records: list[EvidenceRecord] = []
    for row in claims:
        eid = uuid.UUID(str(row["id"]))
        text = str(row.get("text") or "")
        records.append(
            EvidenceRecord(
                id=eid,
                workspace_id=wid,
                status="verified",
                title=str(row.get("text", ""))[:128],
                organization="Fictional Org",
                summary=text,
            ),
        )
    return EvidenceCatalog.from_records(records, workspace_id=wid)


def simulated_output(case_fixtures: dict[str, Any]) -> dict[str, Any]:
    return dict(case_fixtures.get("simulated_output") or {})


def recorded_trace(case_fixtures: dict[str, Any]) -> dict[str, Any]:
    return dict(case_fixtures.get("recorded_trace") or {})
