"""Load eval gate thresholds."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class SuiteThresholds(BaseModel):
    min_pass_rate_replay: float = Field(ge=0.0, le=1.0)
    min_pass_rate_live: float = Field(ge=0.0, le=1.0)
    max_cost_usd: float = Field(ge=0.0)
    max_p95_latency_ms: int = Field(ge=0)


class GlobalThresholds(BaseModel):
    max_cost_usd_live: float = Field(ge=0.0)
    max_p95_latency_ms_live: int = Field(ge=0)
    min_calibration_labeled_cases: int = Field(ge=0)


class EvalThresholds(BaseModel):
    version: str
    rubric_version: str
    judge_model_replay: str
    judge_model_live: str
    global_: GlobalThresholds = Field(alias="global")
    suites: dict[str, SuiteThresholds]

    def min_pass_rate(self, suite: str, *, live: bool) -> float:
        row = self.suites[suite]
        return row.min_pass_rate_live if live else row.min_pass_rate_replay


_THRESHOLDS_PATH = Path(__file__).resolve().parents[3] / "evals" / "thresholds.yaml"


@lru_cache(maxsize=1)
def load_thresholds() -> EvalThresholds:
    data: dict[str, Any] = yaml.safe_load(_THRESHOLDS_PATH.read_text(encoding="utf-8"))
    return EvalThresholds.model_validate(data)
