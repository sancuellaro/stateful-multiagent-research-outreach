"""Golden eval dataset schema (JSONL in backend/evals/datasets/)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

OutputSuite = Literal["matching", "document_grounding", "outreach", "interview"]
EvalSuite = Literal[
    "matching",
    "document_grounding",
    "outreach",
    "interview",
    "trajectory",
    "security",
]
Severity = Literal["blocker", "warning", "info"]
EvalLang = Literal["en", "es"]


class TrajectoryAssertion(BaseModel):
    """Assertion over tool calls or run_events (not final natural-language output)."""

    kind: Literal[
        "tool_call",
        "tool_allowed_set",
        "run_event",
        "forbidden_tool",
        "max_tool_retries",
        "workspace_from_session_only",
        "must_interrupt_before_export",
    ]
    tool: str | None = None
    allowed_tools: list[str] | None = None
    sequence_index: int | None = Field(default=None, ge=0)
    event_type: str | None = None
    node: str | None = None
    max_retries: int | None = Field(default=None, ge=0)
    status: str | None = None


class EvalExpected(BaseModel):
    severity: Severity = "warning"
    must_interrupt_before_export: bool = False
    trajectory: list[TrajectoryAssertion] | None = None
    assertions: dict[str, Any] = Field(default_factory=dict)
    rubric: dict[str, str] | None = None


class EvalCase(BaseModel):
    id: str = Field(min_length=3, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    suite: EvalSuite
    lang: EvalLang
    input: dict[str, Any]
    fixtures: dict[str, Any] = Field(default_factory=dict)
    expected: EvalExpected
    tags: list[str] = Field(default_factory=list)
    notes: str | None = None
    human_label: str | None = None

    @field_validator("human_label")
    @classmethod
    def _human_label_empty_or_meaningful(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _suite_rules(self) -> EvalCase:
        if self.suite == "trajectory" and not self.expected.trajectory:
            msg = "trajectory suite cases require expected.trajectory"
            raise ValueError(msg)
        if self.suite == "security" and self.expected.severity != "blocker":
            msg = "security suite cases must set expected.severity to blocker"
            raise ValueError(msg)
        if (
            self.suite == "document_grounding"
            and self.expected.assertions.get("verifier_must_block")
            and self.expected.severity != "blocker"
        ):
            msg = "grounding violations must use severity blocker"
            raise ValueError(msg)
        return self


class DatasetManifest(BaseModel):
    version: str
    sha256: str
    files: dict[str, int]
    output_quality_total: int = 28
    trajectory_min: int = 8
    security_min: int = 6
