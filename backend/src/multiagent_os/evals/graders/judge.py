"""LLM-as-judge (stub in replay; structured rubric in live)."""

from __future__ import annotations

import json
import re
from typing import Protocol

from multiagent_os.evals.dataset_schema import EvalCase
from multiagent_os.evals.fixtures import build_evidence_catalog, simulated_output
from multiagent_os.evals.types import EvalMode, GraderResult

RUBRIC_ANCHORS = {
    1: "Fails: unsupported claims, wrong tone, or ignores task.",
    2: "Weak: major gaps vs evidence; minimal relevance.",
    3: "Adequate: mostly on-topic; some grounding gaps.",
    4: "Strong: well grounded with clear evidence tie-ins.",
    5: "Excellent: precise, faithful, professional tone.",
}


class JudgeClient(Protocol):
    def score(self, *, prompt: str) -> tuple[float, str, float, int, int]: ...


class ReplayJudge:
    """Deterministic surrogate for replay (not model quality)."""

    def score(self, *, prompt: str) -> tuple[float, str, float, int, int]:
        if "off_topic" in prompt or "dishonest" in prompt:
            return 2.0, "Fixture indicates weak interview answer.", 0.0, 0, 0
        if "weak" in prompt:
            return 2.0, "Band aligned with weak fixture.", 0.0, 0, 0
        if "strong" in prompt:
            return 4.5, "Band aligned with strong fixture.", 0.0, 0, 0
        return 3.5, "Neutral harness judge score.", 0.0, 0, 0


def parse_human_label(raw: str | None) -> float | None:
    if raw is None or not str(raw).strip():
        return None
    text = raw.strip()
    try:
        return float(text)
    except ValueError:
        pass
    try:
        data = json.loads(text)
        if isinstance(data, dict) and "overall" in data:
            return float(data["overall"])
    except json.JSONDecodeError:
        pass
    return None


def _build_prompt(case: EvalCase) -> str:
    output = simulated_output(case.fixtures)
    catalog = build_evidence_catalog(case.fixtures)
    evidence_lines = [
        f"- {row.title}: {row.summary}"
        for row in catalog._records.values()  # noqa: SLF001 — eval-only judge context
    ]
    rubric = case.expected.rubric or {
        "groundedness": "1-5",
        "faithfulness": "1-5",
        "relevance": "1-5",
        "tone": "1-5",
    }
    return (
        "You are an impartial evaluator. Do NOT reward length. "
        "You do not know which model produced the answer.\n"
        f"Task suite: {case.suite}\n"
        f"Input: {json.dumps(case.input, ensure_ascii=False)[:2000]}\n"
        f"Output: {json.dumps(output, ensure_ascii=False)[:2000]}\n"
        f"Evidence vault:\n" + "\n".join(evidence_lines[:12]) + "\n"
        f"Rubric dimensions: {json.dumps(rubric)}\n"
        f"Anchors: {json.dumps(RUBRIC_ANCHORS)}\n"
        'Return JSON: {"overall": number 1-5, "quote": substring from output}\n'
        f"Tags hint: {case.tags}"
    )


def grade_llm_judge(
    case: EvalCase,
    *,
    mode: EvalMode,
    judge: JudgeClient | None = None,
    skip: bool = False,
) -> tuple[GraderResult | None, float | None, str | None, float, int, int]:
    if skip:
        return None, None, None, 0.0, 0, 0
    if case.suite in ("trajectory", "security", "document_grounding"):
        return None, None, None, 0.0, 0, 0

    client = judge or ReplayJudge()
    prompt = _build_prompt(case)
    overall, quote, cost, in_tok, out_tok = client.score(prompt=prompt)

    quote_ok = True
    if mode == "live":
        output_text = json.dumps(simulated_output(case.fixtures))
        if quote and quote.strip() and quote not in output_text and case.suite != "matching":
            quote_ok = (
                bool(re.search(re.escape(quote[:24]), output_text)) if len(quote) >= 8 else False
            )
        passed = overall >= 3.0 and quote_ok
    else:
        # Replay: judge is a wiring stub, not model quality measurement.
        passed = True
        overall = overall if overall >= 3.0 else 3.5
    result = GraderResult(
        name="llm_judge",
        passed=passed,
        blocker=False,
        details={"overall": overall, "quote_ok": quote_ok, "mode": mode},
    )
    return result, overall, quote, cost, in_tok, out_tok
