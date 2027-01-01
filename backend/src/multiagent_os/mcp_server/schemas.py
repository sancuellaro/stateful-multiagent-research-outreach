"""Typed MCP tool inputs and outputs."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SearchMyKnowledgeInput(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    k: int = Field(default=10, ge=1, le=50)


class KnowledgeHitOut(BaseModel):
    chunk_id: str
    doc_id: str
    evidence_id: str | None
    snippet: str
    rrf_score: float | None = None


class SearchMyKnowledgeOutput(BaseModel):
    hits: list[KnowledgeHitOut]


class GetVerifiedEvidenceInput(BaseModel):
    evidence_id: str | None = Field(
        default=None,
        description="Optional evidence UUID; when omitted, returns a bounded list.",
    )
    limit: int = Field(default=20, ge=1, le=50)


class VerifiedEvidenceOut(BaseModel):
    id: str
    title: str
    organization: str
    status: str
    summary: str | None = None


class GetVerifiedEvidenceOutput(BaseModel):
    evidences: list[VerifiedEvidenceOut]


class FetchPublicPageInput(BaseModel):
    url: str = Field(min_length=1, max_length=4096)


class FetchPublicPageOutput(BaseModel):
    final_url: str
    content_type: str
    wrapped_content: str
    injection_flags: list[str] = Field(
        default_factory=list,
        description="Heuristic UI hints only; not used for authorization.",
    )


class DiscoverJobsOutput(BaseModel):
    scheduled: int = 0
    seen: int = 0
    closed: int = 0


class IngestJobOutput(BaseModel):
    job_id: str
    title: str
    apply_url: str | None = None
    is_remote: bool | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None


class SaveOutreachDraftOutput(BaseModel):
    draft_id: str


class SourcedClaimOut(BaseModel):
    text: str
    source_url: str | None = None
    source_quote: str | None = None
    inferred: bool = False


class ResearchCompanyOutput(BaseModel):
    company_name: str
    product: SourcedClaimOut | None = None
    customers: list[SourcedClaimOut] = Field(default_factory=list)
    tech_stack_signals: list[SourcedClaimOut] = Field(default_factory=list)
    stage: SourcedClaimOut | None = None
    hiring_signals: list[SourcedClaimOut] = Field(default_factory=list)
    likely_pain_points: list[SourcedClaimOut] = Field(default_factory=list)
    talking_points: list[SourcedClaimOut] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)
    fetched_at: str
    cache_hit: bool = False


class AddUrlToKnowledgeOutput(BaseModel):
    doc_id: str
    title: str
    source_type: str
