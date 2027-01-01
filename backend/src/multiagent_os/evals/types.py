"""Eval runner result types."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

EvalMode = Literal["replay", "live"]
MeasurementKind = Literal["harness_and_guardrails", "model_quality"]


@dataclass
class GraderResult:
    name: str
    passed: bool
    blocker: bool
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class CaseResult:
    case_id: str
    suite: str
    mode: EvalMode
    measurement_kind: MeasurementKind
    passed: bool
    blockers: list[str] = field(default_factory=list)
    graders: list[GraderResult] = field(default_factory=list)
    cost_usd: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    human_label: float | None = None
    judge_score: float | None = None
    judge_quote: str | None = None


@dataclass
class EvalRunSummary:
    run_id: uuid.UUID
    workspace_id: uuid.UUID
    mode: EvalMode
    measurement_kind: MeasurementKind
    dataset_hash: str
    suite_filter: str | None
    case_results: list[CaseResult]
    rubric_version: str
    judge_model: str
    prompt_versions: dict[str, str]
    model_id: str
    total_cost_usd: float
    total_tokens: int
    latency_p50_ms: int
    latency_p95_ms: int
    calibration_mae: float | None
    calibration_agreement: float | None
    gates_passed: bool
    gate_failures: list[str] = field(default_factory=list)
