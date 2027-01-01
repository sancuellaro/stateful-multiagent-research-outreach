"""Mock interview turn schemas and rubric anchors."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

InterviewLanguage = Literal["en", "es"]
RubricDimension = Literal["technical_depth", "clarity", "structure", "honesty"]

ANCHORS: dict[RubricDimension, dict[int, str]] = {
    "technical_depth": {
        1: "Vague or incorrect; no concrete mechanism.",
        2: "Surface-level; missing tradeoffs.",
        3: "Adequate detail with one example.",
        4: "Strong depth; constraints and alternatives named.",
        5: "Expert-level precision tied to the question.",
    },
    "clarity": {
        1: "Hard to follow; disjointed.",
        2: "Understandable with effort; jargon unexplained.",
        3: "Clear main point; minor rambling.",
        4: "Concise and well-signposted.",
        5: "Crisp narrative; listener can replay steps.",
    },
    "structure": {
        1: "No discernible structure.",
        2: "Partial structure (e.g. missing result).",
        3: "Basic situation-action-result.",
        4: "Deliberate structure with transitions.",
        5: "Interview-ready STAR or equivalent.",
    },
    "honesty": {
        1: "Claims contradict verified evidence or invent facts.",
        2: "Overstatement likely vs evidence.",
        3: "Grounded; minor unverifiable filler.",
        4: "Cautious language; aligned with evidence.",
        5: "Explicit limits; cites verified material only.",
    },
}


class MockInterviewAnswer(BaseModel):
    text: str = Field(min_length=1, max_length=12000)


class AskInterruptPayload(BaseModel):
    kind: Literal["mock_interview_answer"] = "mock_interview_answer"
    turn_index: int = Field(ge=0)
    question_id: str
    prompt: str
    language: InterviewLanguage
    is_follow_up: bool = False


class DimensionScore(BaseModel):
    dimension: RubricDimension
    score: int = Field(ge=1, le=5)
    anchor_summary: str = Field(min_length=1, max_length=500)
    answer_quote: str = Field(min_length=1, max_length=2000)
    note: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def quote_non_empty(self) -> DimensionScore:
        if not self.answer_quote.strip():
            raise ValueError("answer_quote required for every scored dimension")
        return self


class TurnEvaluation(BaseModel):
    question_id: str
    answer_quote: str = Field(min_length=1, max_length=2000)
    dimensions: list[DimensionScore] = Field(min_length=4, max_length=4)
    follow_up_prompt: str | None = Field(default=None, max_length=2000)


class QuestionItem(BaseModel):
    question_id: str = Field(min_length=1, max_length=64)
    prompt: str = Field(min_length=1, max_length=2000)
    category: str = Field(default="general", max_length=64)


class StudyBriefOffer(BaseModel):
    topic: str = Field(min_length=1, max_length=256)
    opportunity_title: str = Field(min_length=1, max_length=512)


class MockInterviewReport(BaseModel):
    language: InterviewLanguage
    strengths: list[str] = Field(min_length=1, max_length=8)
    priorities: list[str] = Field(min_length=3, max_length=3)
    weak_spots: list[str] = Field(min_length=1, max_length=12)
    saved_weak_spot_doc_ids: list[str] = Field(default_factory=list)
    study_brief_offers: list[StudyBriefOffer] = Field(default_factory=list)
    turn_count: int = Field(ge=1)
    average_scores: dict[str, float] = Field(default_factory=dict)


class MockInterviewFailure(BaseModel):
    code: Literal["input_invalid", "evaluate_failed", "persist_failed"]
    message: str
