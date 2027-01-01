"""Application API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ContactEntry(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: str | None = Field(default=None, max_length=320)
    title: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=4000)


class FollowUpEntry(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    action: str = Field(min_length=1, max_length=512)
    due_at: datetime
    completed_at: datetime | None = None


class ApplicationResponse(BaseModel):
    id: str
    job_id: str
    company_id: str
    status: str
    version: int
    user_notes: list[dict[str, Any]]
    contacts: list[dict[str, Any]]
    next_action: str | None
    due_at: datetime | None
    follow_ups: list[dict[str, Any]]
    approved_cv_version_id: str | None = None
    created_at: datetime
    updated_at: datetime


class CreateApplicationRequest(BaseModel):
    job_id: str


class MoveApplicationRequest(BaseModel):
    to_status: str = Field(min_length=1, max_length=32)
    note: str | None = Field(default=None, max_length=4000)
    expected_version: int = Field(ge=1)


class AddApplicationNoteRequest(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    expected_version: int = Field(ge=1)


class UpdateApplicationMetadataRequest(BaseModel):
    contacts: list[ContactEntry] | None = None
    next_action: str | None = Field(default=None, max_length=512)
    due_at: datetime | None = None
    follow_ups: list[FollowUpEntry] | None = None
    expected_version: int = Field(ge=1)


class ApplicationEventResponse(BaseModel):
    id: str
    event_type: str
    actor_type: str
    actor_user_id: str | None
    from_status: str | None
    to_status: str | None
    note: str | None
    created_at: datetime


class ApplicationStatsResponse(BaseModel):
    by_column: dict[str, int]
    follow_ups_due: list[dict[str, Any]]
    follow_ups_overdue: list[dict[str, Any]]


class ApplicationKanbanCardResponse(ApplicationResponse):
    job_title: str
    company_name: str


class ApplicationKanbanBoardResponse(BaseModel):
    columns: dict[str, list[ApplicationKanbanCardResponse]]
