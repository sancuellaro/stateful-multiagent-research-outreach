"""Evidence retrieval port for role-fit (injectable in tests and worker)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Protocol

from multiagent_os.agents.role_fit.matching import classify_match
from multiagent_os.knowledge.role_adaptation_schemas import (
    RequirementCategory,
    RoleFitMatrixRow,
)


@dataclass(frozen=True, slots=True)
class EvidenceHit:
    evidence_id: uuid.UUID | None
    snippet: str


class EvidenceSearchPort(Protocol):
    async def search(self, query: str, *, limit: int = 5) -> list[EvidenceHit]: ...

    async def filter_verified(
        self,
        candidate_ids: list[uuid.UUID],
    ) -> set[uuid.UUID]: ...

    async def snippet_for(self, evidence_id: uuid.UUID) -> str | None: ...


class RecordingEvidenceSearchPort:
    """Scripted search + verification for unit tests."""

    def __init__(
        self,
        *,
        hits_by_query: dict[str, list[EvidenceHit]] | None = None,
        verified: set[uuid.UUID] | None = None,
        snippets: dict[uuid.UUID, str] | None = None,
        default_hits: list[EvidenceHit] | None = None,
    ) -> None:
        self._hits = hits_by_query or {}
        self._verified = verified or set()
        self._snippets = snippets or {}
        self._default_hits = default_hits or []
        self.search_calls: list[tuple[str, int]] = []

    async def search(self, query: str, *, limit: int = 5) -> list[EvidenceHit]:
        self.search_calls.append((query, limit))
        hits = self._hits.get(query, self._default_hits)
        return list(hits)[:limit]

    async def filter_verified(
        self,
        candidate_ids: list[uuid.UUID],
    ) -> set[uuid.UUID]:
        return {eid for eid in candidate_ids if eid in self._verified}

    async def snippet_for(self, evidence_id: uuid.UUID) -> str | None:
        return self._snippets.get(evidence_id)


class WorkspaceEvidenceSearchPort:
    """Tenant-scoped verified evidence lookup for live role-fit runs."""

    def __init__(self, workspace_id: uuid.UUID) -> None:
        self._workspace_id = workspace_id

    async def search(self, query: str, *, limit: int = 5) -> list[EvidenceHit]:
        from sqlalchemy import or_, select

        from multiagent_os.db.models import Evidence
        from multiagent_os.db.session import tenant_session

        tokens = [
            part.strip(".") for part in query.replace(",", " ").split() if len(part.strip(".")) >= 3
        ][:16]
        if not tokens:
            tokens = [query.strip()] if query.strip() else []
        if not tokens:
            return []
        clauses = []
        for token in tokens:
            needle = f"%{token}%"
            clauses.append(Evidence.title.ilike(needle))
            clauses.append(Evidence.summary.ilike(needle))
            clauses.append(Evidence.source_quote.ilike(needle))
        async with tenant_session(self._workspace_id) as session:
            rows = (
                await session.scalars(
                    select(Evidence)
                    .where(
                        Evidence.workspace_id == self._workspace_id,
                        Evidence.status == "verified",
                        or_(*clauses),
                    )
                    .limit(limit)
                )
            ).all()
        return [
            EvidenceHit(
                evidence_id=row.id,
                snippet=(row.summary or row.source_quote or row.title)[:500],
            )
            for row in rows
        ]

    async def filter_verified(
        self,
        candidate_ids: list[uuid.UUID],
    ) -> set[uuid.UUID]:
        from sqlalchemy import select

        from multiagent_os.db.models import Evidence
        from multiagent_os.db.session import tenant_session

        if not candidate_ids:
            return set()
        async with tenant_session(self._workspace_id) as session:
            rows = (
                await session.scalars(
                    select(Evidence.id).where(
                        Evidence.workspace_id == self._workspace_id,
                        Evidence.status == "verified",
                        Evidence.id.in_(candidate_ids),
                    )
                )
            ).all()
        return set(rows)

    async def snippet_for(self, evidence_id: uuid.UUID) -> str | None:
        from sqlalchemy import select

        from multiagent_os.db.models import Evidence
        from multiagent_os.db.session import tenant_session

        async with tenant_session(self._workspace_id) as session:
            row = await session.scalar(
                select(Evidence).where(
                    Evidence.workspace_id == self._workspace_id,
                    Evidence.id == evidence_id,
                    Evidence.status == "verified",
                )
            )
        if row is None:
            return None
        return (row.summary or row.source_quote or row.title)[:500]


class EmptyEvidenceSearchPort:
    async def search(self, query: str, *, limit: int = 5) -> list[EvidenceHit]:
        _ = query, limit
        return []

    async def filter_verified(
        self,
        candidate_ids: list[uuid.UUID],
    ) -> set[uuid.UUID]:
        return set()

    async def snippet_for(self, evidence_id: uuid.UUID) -> str | None:
        _ = evidence_id
        return None


async def retrieve_matrix_row(
    port: EvidenceSearchPort,
    *,
    key: str,
    label: str,
    category: RequirementCategory,
    source_quote: str,
) -> RoleFitMatrixRow:
    hits = await port.search(f"{label} {source_quote}", limit=5)
    candidates: list[uuid.UUID] = []
    top_snippet: str | None = hits[0].snippet if hits else None
    for hit in hits:
        if hit.evidence_id is not None:
            candidates.append(hit.evidence_id)
    verified = await port.filter_verified(candidates)
    verified_list = [eid for eid in candidates if eid in verified]
    status, rationale = classify_match(
        label,
        verified_hits=verified_list,
        top_snippet=top_snippet,
    )
    return RoleFitMatrixRow(
        requirement=label,
        category=category,
        status=status,
        evidence_ids=list(dict.fromkeys(verified_list)),
        rationale=rationale if rationale else source_quote[:120],
    )
