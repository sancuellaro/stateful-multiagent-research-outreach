"""Normalized job postings from external boards."""

from __future__ import annotations

from pydantic import BaseModel, Field


class NormalizedJob(BaseModel):
    external_id: str = Field(min_length=1, max_length=256)
    title: str = Field(min_length=1, max_length=512)
    company_name: str | None = None
    location: str | None = None
    apply_url: str = Field(min_length=1, max_length=2048)
    description_text: str | None = None
    is_remote: bool | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    provider: str = Field(min_length=1, max_length=32)
    raw_payload: dict[str, object] = Field(default_factory=dict)
