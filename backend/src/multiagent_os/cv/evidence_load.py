"""Load workspace evidence rows for CV verifier and export."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from multiagent_os.cv.schema import EvidenceCatalog, EvidenceRecord
from multiagent_os.db.models import Evidence


def evidence_to_record(row: Evidence) -> EvidenceRecord:
    flags = tuple(row.validation_flags or ())
    return EvidenceRecord(
        id=row.id,
        workspace_id=row.workspace_id,
        status=row.status,
        title=row.title,
        organization=row.organization or "",
        start_date=row.start_date,
        end_date=row.end_date,
        summary=row.summary,
        validation_flags=flags,
    )


async def load_verified_evidence_catalog(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
) -> EvidenceCatalog:
    rows = (
        await session.scalars(
            select(Evidence).where(
                Evidence.workspace_id == workspace_id,
                Evidence.status == "verified",
            ),
        )
    ).all()
    records = [evidence_to_record(row) for row in rows]
    return EvidenceCatalog.from_records(records, workspace_id=workspace_id)


async def load_evidence_rows_for_ids(
    session: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    evidence_ids: set[uuid.UUID],
) -> list[Evidence]:
    if not evidence_ids:
        return []
    rows = (
        await session.scalars(
            select(Evidence).where(
                Evidence.workspace_id == workspace_id,
                Evidence.id.in_(evidence_ids),
            ),
        )
    ).all()
    return list(rows)
