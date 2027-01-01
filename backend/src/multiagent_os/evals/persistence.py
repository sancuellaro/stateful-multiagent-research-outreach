"""Persist eval runs (memory store for tests; optional DB)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from multiagent_os.evals.types import EvalRunSummary


@dataclass
class InMemoryEvalStore:
    runs: list[EvalRunSummary] = field(default_factory=list)

    def save(self, summary: EvalRunSummary) -> None:
        self.runs.append(summary)


def summary_to_row(summary: EvalRunSummary) -> dict[str, Any]:
    return {
        "id": str(summary.run_id),
        "workspace_id": str(summary.workspace_id),
        "mode": summary.mode,
        "measurement_kind": summary.measurement_kind,
        "dataset_hash": summary.dataset_hash,
        "suite_filter": summary.suite_filter,
        "rubric_version": summary.rubric_version,
        "judge_model": summary.judge_model,
        "model_id": summary.model_id,
        "prompt_versions": summary.prompt_versions,
        "total_cost_usd": summary.total_cost_usd,
        "total_tokens": summary.total_tokens,
        "latency_p50_ms": summary.latency_p50_ms,
        "latency_p95_ms": summary.latency_p95_ms,
        "gates_passed": summary.gates_passed,
        "gate_failures": summary.gate_failures,
        "calibration_mae": summary.calibration_mae,
        "calibration_agreement": summary.calibration_agreement,
        "cases": [
            {
                "case_id": c.case_id,
                "suite": c.suite,
                "passed": c.passed,
                "blockers": c.blockers,
                "cost_usd": c.cost_usd,
                "tokens": c.input_tokens + c.output_tokens,
                "latency_ms": c.latency_ms,
                "human_label": c.human_label,
                "judge_score": c.judge_score,
                "graders": [
                    {"name": g.name, "passed": g.passed, "blocker": g.blocker, "details": g.details}
                    for g in c.graders
                ],
            }
            for c in summary.case_results
        ],
    }


async def persist_eval_run_db(summary: EvalRunSummary, session: Any) -> uuid.UUID:
    """Optional async persistence when SQLAlchemy session is available."""
    from multiagent_os.db.models import EvalResult, EvalRun

    row = EvalRun(
        id=summary.run_id,
        workspace_id=summary.workspace_id,
        suite_name=summary.suite_filter or "all",
        mode=summary.mode,
        dataset_hash=summary.dataset_hash,
        measurement_kind=summary.measurement_kind,
        rubric_version=summary.rubric_version,
        judge_model=summary.judge_model,
        model_id=summary.model_id,
        metrics_json=summary_to_row(summary),
        passed=summary.gates_passed,
    )
    session.add(row)
    for case in summary.case_results:
        session.add(
            EvalResult(
                workspace_id=summary.workspace_id,
                eval_run_id=summary.run_id,
                case_name=case.case_id,
                passed=case.passed,
                details_json={
                    "suite": case.suite,
                    "graders": [g.details for g in case.graders],
                    "blockers": case.blockers,
                    "cost_usd": case.cost_usd,
                    "latency_ms": case.latency_ms,
                },
            ),
        )
    await session.flush()
    return summary.run_id
