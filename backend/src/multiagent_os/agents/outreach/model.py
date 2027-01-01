"""Outreach drafting model (scripted for tests)."""

from __future__ import annotations

import uuid
from typing import Protocol

from multiagent_os.agents.outreach.schemas import (
    OutreachAngle,
    OutreachChannel,
    OutreachClaim,
    OutreachDraftPayload,
    OutreachLanguage,
    RecipientType,
)


class OutreachModel(Protocol):
    def choose_angle(
        self,
        *,
        recipient_type: RecipientType,
        channel: OutreachChannel,
        language: OutreachLanguage,
        company_product: str,
        company_source_url: str,
        proof_evidence_id: uuid.UUID,
        follow_up_day: int,
        prior_bodies: list[str],
    ) -> OutreachAngle: ...

    def draft_message(
        self,
        *,
        angle: OutreachAngle,
        channel: OutreachChannel,
        language: OutreachLanguage,
        follow_up_day: int,
        banned_retry: bool,
    ) -> OutreachDraftPayload: ...

    def critique(self, payload: OutreachDraftPayload) -> list[str]: ...


class ScriptedOutreachModel:
    def __init__(
        self,
        *,
        evidence_id: uuid.UUID,
        company_url: str = "https://acme.com/about",
        company_line: str = "Acme builds payments APIs",
        include_banned_on_first_draft: bool = False,
        bad_claim_evidence: uuid.UUID | None = None,
        follow_up_bodies: dict[int, str] | None = None,
    ) -> None:
        self._evidence_id = evidence_id
        self._company_url = company_url
        self._company_line = company_line
        self._banned = include_banned_on_first_draft
        self._bad_claim = bad_claim_evidence
        self._follow_up_bodies = follow_up_bodies or {}

    def choose_angle(
        self,
        *,
        recipient_type: RecipientType,
        channel: OutreachChannel,
        language: OutreachLanguage,
        company_product: str,
        company_source_url: str,
        proof_evidence_id: uuid.UUID,
        follow_up_day: int,
        prior_bodies: list[str],
    ) -> OutreachAngle:
        _ = recipient_type, channel, language, company_product, prior_bodies
        return OutreachAngle(
            hook=self._company_line,
            proof_evidence_id=proof_evidence_id,
            company_source_url=company_source_url or self._company_url,
            positioning="Verified project evidence is available for review.",
        )

    def draft_message(
        self,
        *,
        angle: OutreachAngle,
        channel: OutreachChannel,
        language: OutreachLanguage,
        follow_up_day: int,
        banned_retry: bool,
    ) -> OutreachDraftPayload:
        if follow_up_day in self._follow_up_bodies:
            body = self._follow_up_bodies[follow_up_day]
            if body == "PLACEHOLDER":
                body = (
                    f"Noticed {angle.hook}. "
                    f"I can share verified project evidence from my workspace. "
                    f"Open to a 15-minute chat?"
                )
        elif language == "es":
            body = (
                f"Vi que {angle.hook}. "
                f"Puedo compartir evidencia verificada de mi trabajo. "
                f"¿Te parece si hablamos 15 minutos?"
            )
        else:
            opener = ""
            if self._banned and not banned_retry:
                opener = "I am writing to express my interest."
            body = (
                f"{opener}Noticed {angle.hook}. "
                f"I can share verified project evidence from my workspace. "
                f"Open to a 15-minute chat?"
            ).strip()
        subject = None if channel == "linkedin_note" else "Quick question about the role"
        claim_eid = self._bad_claim if self._bad_claim else angle.proof_evidence_id
        return OutreachDraftPayload(
            subject=subject,
            body=body,
            claims=[
                OutreachClaim(text=angle.hook, company_source_url=angle.company_source_url),
                OutreachClaim(
                    text="Verified payment API delivery",
                    evidence_id=claim_eid,
                ),
            ],
            rationale="Company observation + verified proof + small ask.",
        )

    def critique(self, payload: OutreachDraftPayload) -> list[str]:
        _ = payload
        return []


class DefaultOutreachModel:
    """Minimal deterministic drafts for parent-graph smoke tests."""

    def choose_angle(
        self,
        *,
        recipient_type: RecipientType,
        channel: OutreachChannel,
        language: OutreachLanguage,
        company_product: str,
        company_source_url: str,
        proof_evidence_id: uuid.UUID,
        follow_up_day: int,
        prior_bodies: list[str],
    ) -> OutreachAngle:
        _ = recipient_type, channel, language, follow_up_day, prior_bodies
        return OutreachAngle(
            hook=company_product or "your product",
            proof_evidence_id=proof_evidence_id,
            company_source_url=company_source_url or None,
            positioning="Relevant backend experience.",
        )

    def draft_message(
        self,
        *,
        angle: OutreachAngle,
        channel: OutreachChannel,
        language: OutreachLanguage,
        follow_up_day: int,
        banned_retry: bool,
    ) -> OutreachDraftPayload:
        _ = banned_retry
        if follow_up_day > 0:
            body = (
                f"Following up on day {follow_up_day} about {angle.hook}. "
                f"I can walk through one verified project from my evidence vault. "
                f"Would a short call next week work?"
            )
        elif language == "es":
            body = f"Vi {angle.hook}. Tengo experiencia comprobable. ¿Hablamos?"
        else:
            body = (
                f"Saw {angle.hook}. I can share verified project evidence "
                f"from a PostgreSQL service I owned. Open to a short chat?"
            )
        subject = f"{angle.hook} outreach draft" if channel == "linkedin_note" else "Quick intro"
        claims = [
            OutreachClaim(
                text="verified project evidence",
                evidence_id=angle.proof_evidence_id,
            ),
        ]
        if angle.company_source_url:
            claims.insert(
                0,
                OutreachClaim(text=angle.hook, company_source_url=angle.company_source_url),
            )
        return OutreachDraftPayload(
            subject=subject,
            body=body,
            claims=claims,
            rationale="Evidence-backed draft held for human review.",
        )

    def critique(self, payload: OutreachDraftPayload) -> list[str]:
        _ = payload
        return []
