"""Hybrid eval runner (replay + live)."""

from __future__ import annotations

import os
import statistics
import time
import uuid

from multiagent_os.evals.dataset_loader import compute_dataset_sha256, load_cases
from multiagent_os.evals.dataset_schema import EvalCase
from multiagent_os.evals.fixtures import recorded_trace
from multiagent_os.evals.graders import grade_deterministic, grade_llm_judge, grade_trajectory
from multiagent_os.evals.graders.judge import parse_human_label
from multiagent_os.evals.persistence import InMemoryEvalStore, summary_to_row
from multiagent_os.evals.report import measurement_kind_for_mode, write_report
from multiagent_os.evals.thresholds import load_thresholds
from multiagent_os.evals.types import CaseResult, EvalMode, EvalRunSummary, GraderResult

DEFAULT_WORKSPACE = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")


def resolve_mode(explicit: EvalMode | None = None) -> EvalMode:
    if explicit:
        return explicit
    return "live" if os.environ.get("EVAL_LIVE", "").strip() in {"1", "true", "yes"} else "replay"


def _blockers_failed(graders: list[GraderResult]) -> list[str]:
    return [g.name for g in graders if g.blocker and not g.passed]


def _case_passed(graders: list[GraderResult]) -> bool:
    blockers = _blockers_failed(graders)
    if blockers:
        return False
    return all(g.passed for g in graders if not g.blocker) or all(g.passed for g in graders)


def run_case(case: EvalCase, *, mode: EvalMode) -> CaseResult:
    trace = recorded_trace(case.fixtures)
    started = time.perf_counter()

    deterministic = grade_deterministic(case, trace=trace)
    trajectory = grade_trajectory(case, trace=trace)
    graders = deterministic + trajectory

    blockers = _blockers_failed(graders)
    skip_judge = bool(blockers)

    judge_result, judge_score, judge_quote, j_cost, j_in, j_out = grade_llm_judge(
        case,
        mode=mode,
        skip=skip_judge,
    )
    if judge_result is not None:
        graders.append(judge_result)

    latency_ms = int((time.perf_counter() - started) * 1000)
    human = parse_human_label(case.human_label)

    return CaseResult(
        case_id=case.id,
        suite=case.suite,
        mode=mode,
        measurement_kind=measurement_kind_for_mode(mode),
        passed=_case_passed(graders),
        blockers=blockers,
        graders=graders,
        cost_usd=j_cost,
        input_tokens=j_in,
        output_tokens=j_out,
        latency_ms=latency_ms,
        human_label=human,
        judge_score=judge_score,
        judge_quote=judge_quote,
    )


def _latency_percentiles(latencies: list[int]) -> tuple[int, int]:
    if not latencies:
        return 0, 0
    latencies_sorted = sorted(latencies)
    p50 = int(statistics.median(latencies_sorted))
    idx = max(0, int(len(latencies_sorted) * 0.95) - 1)
    p95 = latencies_sorted[idx]
    return p50, p95


def _calibration(cases: list[CaseResult]) -> tuple[float | None, float | None]:
    pairs = [
        (c.human_label, c.judge_score)
        for c in cases
        if c.human_label is not None and c.judge_score is not None
    ]
    if not pairs:
        return None, None
    errors = [abs(a - b) for a, b in pairs]
    agree = sum(1 for a, b in pairs if abs(a - b) <= 0.5) / len(pairs)
    return sum(errors) / len(errors), agree


def _apply_gates(
    cases: list[CaseResult],
    *,
    live: bool,
    total_cost: float,
    p95_latency: int,
) -> tuple[bool, list[str]]:
    thresholds = load_thresholds()
    failures: list[str] = []
    by_suite: dict[str, list[CaseResult]] = {}
    for row in cases:
        by_suite.setdefault(row.suite, []).append(row)

    for suite, rows in by_suite.items():
        if suite not in thresholds.suites:
            continue
        passed = sum(1 for r in rows if r.passed)
        rate = passed / len(rows) if rows else 0.0
        min_rate = thresholds.min_pass_rate(suite, live=live)
        if rate < min_rate:
            failures.append(f"{suite}: pass rate {rate:.2%} < {min_rate:.2%}")
        suite_thr = thresholds.suites[suite]
        if live and total_cost > suite_thr.max_cost_usd:
            failures.append(f"{suite}: cost ${total_cost:.4f} > ${suite_thr.max_cost_usd}")
        if live and p95_latency > suite_thr.max_p95_latency_ms:
            failures.append(
                f"{suite}: p95 latency {p95_latency}ms > {suite_thr.max_p95_latency_ms}ms",
            )

    if live:
        glob = thresholds.global_
        if total_cost > glob.max_cost_usd_live:
            failures.append(f"global: cost ${total_cost:.4f} > ${glob.max_cost_usd_live}")
        if p95_latency > glob.max_p95_latency_ms_live:
            failures.append(f"global: p95 {p95_latency}ms > {glob.max_p95_latency_ms_live}")

    return len(failures) == 0, failures


def run_eval_suite(
    *,
    mode: EvalMode | None = None,
    suite: str | None = None,
    store: InMemoryEvalStore | None = None,
    write_markdown: bool = True,
    workspace_id: uuid.UUID | None = None,
) -> EvalRunSummary:
    resolved = resolve_mode(mode)
    thresholds = load_thresholds()
    cases = load_cases()
    if suite:
        cases = [c for c in cases if c.suite == suite]

    if resolved == "live":
        budget = float(os.environ.get("EVAL_BUDGET_USD", "2.0"))
        # Live graph execution is budget-gated; harness uses replay fixtures until wired.
        _ = budget

    case_results = [run_case(c, mode=resolved) for c in cases]
    latencies = [c.latency_ms for c in case_results]
    p50, p95 = _latency_percentiles(latencies)
    total_cost = sum(c.cost_usd for c in case_results)
    total_tokens = sum(c.input_tokens + c.output_tokens for c in case_results)
    mae, agreement = _calibration(case_results)
    gates_ok, gate_failures = _apply_gates(
        case_results,
        live=resolved == "live",
        total_cost=total_cost,
        p95_latency=p95,
    )

    summary = EvalRunSummary(
        run_id=uuid.uuid4(),
        workspace_id=workspace_id or DEFAULT_WORKSPACE,
        mode=resolved,
        measurement_kind=measurement_kind_for_mode(resolved),
        dataset_hash=compute_dataset_sha256(),
        suite_filter=suite,
        case_results=case_results,
        rubric_version=thresholds.rubric_version,
        judge_model=thresholds.judge_model_live
        if resolved == "live"
        else thresholds.judge_model_replay,
        prompt_versions={"eval": thresholds.version},
        model_id=os.environ.get("EVAL_MODEL_ID", "replay-fixture"),
        total_cost_usd=total_cost,
        total_tokens=total_tokens,
        latency_p50_ms=p50,
        latency_p95_ms=p95,
        calibration_mae=mae,
        calibration_agreement=agreement,
        gates_passed=gates_ok,
        gate_failures=gate_failures,
    )

    if store is not None:
        store.save(summary)
    if write_markdown:
        write_report(summary)
    maybe_log_langfuse(summary)
    return summary


def maybe_log_langfuse(summary: EvalRunSummary) -> None:
    try:
        from multiagent_os.observability.client import ensure_langfuse_client, langfuse_enabled
    except ImportError:
        return
    if not langfuse_enabled():
        return
    client = ensure_langfuse_client()
    if client is None:
        return
    create_run = getattr(client, "create_dataset_run", None)
    if not callable(create_run):
        return
    try:
        for case in summary.case_results:
            score = 1.0 if case.passed else 0.0
            if hasattr(client, "score"):
                client.score(
                    name="eval_pass",
                    value=score,
                    comment=case.case_id,
                )
    except Exception:
        return


def main() -> None:
    summary = run_eval_suite()
    payload = summary_to_row(summary)
    print(
        f"eval mode={summary.mode} measurement={summary.measurement_kind} "
        f"passed={sum(1 for c in summary.case_results if c.passed)}/"
        f"{len(summary.case_results)} gates={'ok' if summary.gates_passed else 'FAIL'}",
    )
    if not summary.gates_passed:
        for line in summary.gate_failures:
            print(f"gate: {line}")
    _ = payload


if __name__ == "__main__":
    main()
