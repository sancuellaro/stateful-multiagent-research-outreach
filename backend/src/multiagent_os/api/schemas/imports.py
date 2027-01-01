"""HTTP schemas for document import and evidence review."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class DocumentImportResponse(BaseModel):
    id: str
    filename: str
    media_type: str
    status: str
    byte_size: int
    page_count: int | None = None
    result_json: dict[str, object] | None = None
    error_message: str | None = None


class EvidenceResponse(BaseModel):
    id: str
    document_import_id: str | None
    title: str
    organization: str
    status: str
    source_quote: str | None
    page: int | None
    start_date: date | None
    end_date: date | None
    summary: str | None
    validation_flags: list[str] | None


class EvidenceReviewRequest(BaseModel):
    action: Literal["accept", "edit", "discard", "verify", "archive"]
    title: str | None = Field(default=None, max_length=512)
    organization: str | None = Field(default=None, max_length=255)
    source_quote: str | None = None
    page: int | None = Field(default=None, ge=1)
    start_date: date | None = None
    end_date: date | None = None
    summary: str | None = Field(default=None, max_length=2000)
