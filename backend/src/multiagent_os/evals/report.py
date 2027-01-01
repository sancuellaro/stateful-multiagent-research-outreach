"""Markdown eval reports."""

from __future__ import annotations

from pathlib import Path

from multiagent_os.evals.types import EvalRunSummary, MeasurementKind


def render_markdown(summary: EvalRunSummary) -> str:
    kind_label = (
        "Harness & guardrail checks (replay — not model quality)"
        if summary.measurement_kind == "harness_and_guardrails"
        else "Model quality (live)"
    )
    lines = [
        f"# Eval run {summary.run_id}",
        "",
        f"- **Mode:** `{summary.mode}`",
        f"- **Measurement:** {kind_label}",
        f"- **Dataset hash:** `{summary.dataset_hash}`",
        f"- **Judge model:** `{summary.judge_model}` (rubric `{summary.rubric_version}`)",
        f"- **Model under test:** `{summary.model_id}`",
        f"- **Gates:** {'PASS' if summary.gates_passed else 'FAIL'}",
        "",
        "## Aggregate",
        "",
        f"- Cases: {len(summary.case_results)}",
        f"- Passed: {sum(1 for c in summary.case_results if c.passed)}",
        f"- Cost USD: {summary.total_cost_usd:.4f}",
        f"- Tokens: {summary.total_tokens}",
        f"- Latency p50/p95 (ms): {summary.latency_p50_ms} / {summary.latency_p95_ms}",
    ]
    if summary.calibration_mae is not None:
        lines.append(f"- Calibration MAE vs human_label: {summary.calibration_mae:.3f}")
    if summary.calibration_agreement is not None:
        lines.append(f"- Calibration agreement (±0.5): {summary.calibration_agreement:.1%}")
    if summary.gate_failures:
        lines.extend(["", "## Gate failures", ""] + [f"- {g}" for g in summary.gate_failures])
    lines.extend(["", "## Cases", ""])
    for row in summary.case_results:
        status = "pass" if row.passed else "FAIL"
        lines.append(f"- `{row.case_id}` ({row.suite}): {status}")
        if row.blockers:
            lines.append(f"  - blockers: {', '.join(row.blockers)}")
    return "\n".join(lines) + "\n"


def write_report(summary: EvalRunSummary, path: Path | None = None) -> Path:
    default = Path(__file__).resolve().parents[3] / "evals" / "reports" / "latest.md"
    target = path or default
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_markdown(summary), encoding="utf-8")
    return target


def measurement_kind_for_mode(mode: str) -> MeasurementKind:
    return "harness_and_guardrails" if mode == "replay" else "model_quality"
