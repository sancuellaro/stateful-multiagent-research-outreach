"""HTTP schemas for knowledge documents."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class KnowledgeDocCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=512)
    body: str = Field(min_length=1)
    format: Literal["text", "markdown"] = "markdown"


class KnowledgeDocResponse(BaseModel):
    id: str
    title: str
    source_type: str
    source_format: str
    ingestion_status: str


class KnowledgeSearchFilters(BaseModel):
    doc_id: str | None = None
    source_type: str | None = None


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    k: int = Field(default=10, ge=1, le=50)
    filters: KnowledgeSearchFilters | None = None


class KnowledgeSearchHitResponse(BaseModel):
    chunk_id: str
    doc_id: str
    evidence_id: str | None
    snippet: str
    fts_rank: int | None
    vector_rank: int | None
    rrf_score: float


class KnowledgeSearchResponse(BaseModel):
    hits: list[KnowledgeSearchHitResponse]


class GapAnalysisRequest(BaseModel):
    topics: list[str] = Field(min_length=1, max_length=50)


class GapItemResponse(BaseModel):
    topic: str
    status: Literal["covered", "partial", "missing"]
    chunk_ids: list[str]
    evidence_ids: list[str]


class GapAnalysisResponse(BaseModel):
    items: list[GapItemResponse]


class LabeledParagraphResponse(BaseModel):
    source: Literal["my_knowledge", "model_general"]
    text: str
    chunk_ids: list[str]
    verify_badge: bool = False


class StudyBriefCreateRequest(BaseModel):
    opportunity_title: str = Field(min_length=1, max_length=512)
    topics: list[str] = Field(min_length=1, max_length=50)


class StudyBriefResponse(BaseModel):
    doc_id: str
    opportunity_title: str
    gaps: list[GapItemResponse]
    content: dict[str, object]
