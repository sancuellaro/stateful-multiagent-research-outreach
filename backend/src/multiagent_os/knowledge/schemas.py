"""Pydantic schemas for CV import extraction (structured LLM output)."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class EvidenceCandidate(BaseModel):
    """One proposed evidence row; source_quote must be verbatim from the document."""

    title: str = Field(min_length=1, max_length=512)
    organization: str = Field(min_length=1, max_length=255)
    start_date: date | None = None
    end_date: date | None = None
    source_quote: str = Field(min_length=1)
    page: int = Field(ge=1)
    summary: str | None = Field(default=None, max_length=2000)


class ExtractionResult(BaseModel):
    candidates: list[EvidenceCandidate] = Field(default_factory=list)
