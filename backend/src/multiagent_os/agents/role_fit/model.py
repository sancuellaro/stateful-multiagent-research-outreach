"""Scriptable assess/critic model (tests inject; production uses deterministic mock)."""

from __future__ import annotations

from typing import Protocol

from multiagent_os.agents.role_fit.schemas import AssessRowDraft
from multiagent_os.knowledge.role_adaptation_schemas import RoleFitMatrixRow


class RoleFitModel(Protocol):
    def assess_rows(self, rows: list[RoleFitMatrixRow]) -> list[AssessRowDraft]: ...

    def revise_rows(
        self,
        rows: list[RoleFitMatrixRow],
        *,
        critic_notes: list[str],
    ) -> list[AssessRowDraft]: ...

    def positioning_angle(self, *, recommendation: str, gaps: list[str]) -> str: ...

    def questions_to_ask(self, *, gaps: list[str]) -> list[str]: ...


class ScriptedRoleFitModel:
    def __init__(
        self,
        *,
        assess_overrides: dict[str, AssessRowDraft] | None = None,
        revise_overrides: dict[str, AssessRowDraft] | None = None,
        positioning: str = "Lead with verified strengths; be honest about gaps.",
        questions: list[str] | None = None,
    ) -> None:
        self._assess = assess_overrides or {}
        self._revise = revise_overrides or {}
        self._positioning = positioning
        self._questions = questions or ["What does success in the first 90 days look like?"]

    def assess_rows(self, rows: list[RoleFitMatrixRow]) -> list[AssessRowDraft]:
        drafts: list[AssessRowDraft] = []
        for row in rows:
            key = row.requirement
            if key in self._assess:
                drafts.append(self._assess[key])
                continue
            drafts.append(
                AssessRowDraft(
                    key=key,
                    status=row.status,
                    evidence_ids=list(row.evidence_ids),
                    rationale=row.rationale,
                ),
            )
        return drafts

    def revise_rows(
        self,
        rows: list[RoleFitMatrixRow],
        *,
        critic_notes: list[str],
    ) -> list[AssessRowDraft]:
        _ = critic_notes
        drafts: list[AssessRowDraft] = []
        for row in rows:
            if row.requirement in self._revise:
                drafts.append(self._revise[row.requirement])
            else:
                drafts.append(
                    AssessRowDraft(
                        key=row.requirement,
                        status=row.status,
                        evidence_ids=list(row.evidence_ids),
                        rationale=row.rationale,
                    ),
                )
        return drafts

    def positioning_angle(self, *, recommendation: str, gaps: list[str]) -> str:
        _ = recommendation, gaps
        return self._positioning

    def questions_to_ask(self, *, gaps: list[str]) -> list[str]:
        _ = gaps
        return list(self._questions)


class DefaultRoleFitModel:
    """Keeps retrieval classifications; no fabricated evidence."""

    def assess_rows(self, rows: list[RoleFitMatrixRow]) -> list[AssessRowDraft]:
        return [
            AssessRowDraft(
                key=row.requirement,
                status=row.status,
                evidence_ids=list(row.evidence_ids),
                rationale=row.rationale,
            )
            for row in rows
        ]

    def revise_rows(
        self,
        rows: list[RoleFitMatrixRow],
        *,
        critic_notes: list[str],
    ) -> list[AssessRowDraft]:
        return self.assess_rows(rows)

    def positioning_angle(self, *, recommendation: str, gaps: list[str]) -> str:
        _ = recommendation
        if gaps:
            return "Apply only with a credible gap-closure plan; do not overstate fit."
        return "Strong verified overlap; emphasize demonstrated outcomes tied to the JD."

    def questions_to_ask(self, *, gaps: list[str]) -> list[str]:
        if gaps:
            return ["Which must-have gaps are trainable on the job versus hard requirements?"]
        return ["What are the team's top priorities for this hire in the first quarter?"]
