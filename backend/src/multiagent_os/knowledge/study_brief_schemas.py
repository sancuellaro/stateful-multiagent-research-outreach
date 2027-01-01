"""Structured study brief output (write task) with source labeling."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class LabeledParagraph(BaseModel):
    source: Literal["my_knowledge", "model_general"]
    text: str = Field(min_length=1)
    chunk_ids: list[uuid.UUID] = Field(default_factory=list)


class StudyBriefContent(BaseModel):
    opportunity_title: str = Field(min_length=1, max_length=512)
    key_concepts: list[LabeledParagraph] = Field(min_length=1)
    from_your_material: list[LabeledParagraph] = Field(min_length=1)
    interview_questions: list[LabeledParagraph] = Field(min_length=1)
    practice_exercise: LabeledParagraph
    open_questions: list[LabeledParagraph] = Field(min_length=1)

    @model_validator(mode="after")
    def from_your_material_is_cited(self) -> StudyBriefContent:
        for paragraph in self.from_your_material:
            if paragraph.source != "my_knowledge":
                msg = "from_your_material paragraphs must use source=my_knowledge"
                raise ValueError(msg)
        return self

    def all_paragraphs(self) -> list[LabeledParagraph]:
        items: list[LabeledParagraph] = []
        items.extend(self.key_concepts)
        items.extend(self.from_your_material)
        items.extend(self.interview_questions)
        items.append(self.practice_exercise)
        items.extend(self.open_questions)
        return items


class GapItemResult(BaseModel):
    topic: str
    status: Literal["covered", "partial", "missing"]
    chunk_ids: list[uuid.UUID] = Field(default_factory=list)
    evidence_ids: list[uuid.UUID] = Field(default_factory=list)
