"""Outreach subgraph schemas."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ALLOWED_OUTREACH_TOOLS: frozenset[str] = frozenset({"save_outreach_draft"})
MAX_OUTREACH_REVISIONS = 1
FOLLOW_UP_DAYS: tuple[int, ...] = (0, 4, 9)

RecipientType = Literal["founder", "cto", "recruiter"]
OutreachChannel = Literal["linkedin_note", "dm", "email"]
OutreachLanguage = Literal["en", "es"]
SpanishFormality = Literal["tu", "usted"]


class OutreachClaim(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    evidence_id: uuid.UUID | None = None
    company_source_url: str | None = Field(default=None, max_length=2048)

    @model_validator(mode="after")
    def exactly_one_source(self) -> OutreachClaim:
        has_ev = self.evidence_id is not None
        has_url = bool(self.company_source_url and self.company_source_url.strip())
        if has_ev == has_url:
            raise ValueError("claim must have evidence_id xor company_source_url")
        return self


class OutreachDraftPayload(BaseModel):
    subject: str | None = Field(default=None, max_length=512)
    body: str = Field(min_length=1, max_length=8000)
    claims: list[OutreachClaim] = Field(min_length=1)
    rationale: str = Field(min_length=1, max_length=2000)


class OutreachAngle(BaseModel):
    hook: str = Field(min_length=1, max_length=1000)
    proof_evidence_id: uuid.UUID
    company_source_url: str | None = Field(default=None, max_length=2048)
    positioning: str = Field(min_length=1, max_length=1000)


class OutreachFailure(BaseModel):
    code: Literal[
        "input_invalid",
        "lint_failed",
        "save_failed",
        "skip_strategy",
    ]
    message: str
